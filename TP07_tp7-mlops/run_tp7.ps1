<#
.SYNOPSIS
    Rejoue l'integralite du TP 7 (workflow Prefect + flux Node-RED) et en verifie chaque resultat.

.DESCRIPTION
    1. verifie les outils (Prefect, DVC, Node.js, Node-RED local), le serveur MLflow et les donnees DVC
    2. etape 1 : serveur Prefect sur 127.0.0.1:4200 (demarre s'il ne tourne pas)
    3. etape 2 : workflow reentrainement-fraude -> Completed, F1 >= seuil
    4. etape 3 : modele degrade (max_depth 2) -> Failed sur la regle de qualite, puis retour a 12 (cache DVC)
    5. etape 4 : pool pool-tp, deploiement hebdomadaire (cron lundi 6 h), worker, executions planifiees creees
    6. etape 5 : execution du deploiement (equivalent du Quick run) suivie jusqu'a Completed
    7. etapes 6-7 : Node-RED sur 127.0.0.1:1880, flux deployes, bouton du flux 1 -> execution Prefect
    8. etape 8 : surveillance du service FLAML (port 8101) : normal, panne, retour ; reports/alertes.log
    9. etape 9 : export des flux en JSON formate (nodered/flows.json)
    Seuls les processus demarres par ce script sont arretes a la fin (sauf -GarderServices).

.EXAMPLE
    .\run_tp7.ps1
    .\run_tp7.ps1 -GarderServices
    .\run_tp7.ps1 -PythonServiceFlaml 'C:\Users\douae\mlops\tp6-mlops\.venv\Scripts\python.exe'
#>
[CmdletBinding()]
param(
    [string] $TrackingUri        = 'http://127.0.0.1:5000',
    [string] $PythonServiceFlaml = '',                  # defaut : tp6-mlops\.venv (lightgbm), calcule plus bas
    [switch] $GarderServices
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
if (-not $PythonServiceFlaml) {                                  # PS 5.1 : $PSScriptRoot est vide dans param()
    $PythonServiceFlaml = Join-Path (Split-Path $PSScriptRoot) 'tp6-mlops\.venv\Scripts\python.exe'
}
$Py      = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$NodeRed = Join-Path $PSScriptRoot 'outils\node_modules\node-red\red.js'
$Prefect = 'http://127.0.0.1:4200/api'
$NR      = 'http://127.0.0.1:1880'
$env:PATH = (Join-Path $PSScriptRoot '.venv\Scripts') + ';' + $env:PATH      # dvc, prefect du .venv
$env:PREFECT_API_URL = $Prefect
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'; $env:PYTHONIOENCODING = 'utf-8'
$global:Etape = 0
$Demarres = @{}                                                  # nom -> processus lance par ce script

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Write-Ok([string] $Texte)  { Write-Host "  OK  $Texte" -ForegroundColor Green }
function Assert-Vrai([bool] $Condition, [string] $Message) { if (-not $Condition) { throw "verification en echec : $Message" } ; Write-Ok $Message }
function Invoke-Native([scriptblock] $Commande, [string] $Garder = '.') {   # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $sortie = & $Commande 2>&1 | ForEach-Object { "$_" }
        $global:DernierCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    $sortie | Where-Object { $_ -match $Garder -and $_ -notmatch '^\s*$|NativeCommandError|^Au caract|^\+ |CategoryInfo' } |
        ForEach-Object { Write-Host "  $_" }
    $sortie
}
function Test-Port([int] $Port) { [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) }
function Stop-Arbre([int] $Id) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$Id" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Arbre $_.ProcessId }
    Stop-Process -Id $Id -Force -ErrorAction SilentlyContinue
}
function Stop-Demarre([string] $Nom, [int] $Port = 0) {
    if (-not $Demarres.ContainsKey($Nom)) { return }
    Stop-Arbre $Demarres[$Nom].Id; $Demarres.Remove($Nom)
    for ($i = 0; $Port -and $i -lt 30 -and (Test-Port $Port); $i++) { Start-Sleep 1 }
    Write-Host "  $Nom arrete"
}
function Wait-Url([string] $Url, [string] $Nom, [int] $Secondes = 180) {
    $fin = (Get-Date).AddSeconds($Secondes)
    while ((Get-Date) -lt $fin) {
        try { if ((Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 3).StatusCode -eq 200) { return } } catch { }
        if ($Demarres.ContainsKey($Nom) -and $Demarres[$Nom].HasExited) { throw "$Nom s'est arrete au demarrage : voir reports\$Nom.log" }
        Start-Sleep 2
    }
    throw "$Nom ne repond pas sur $Url apres $Secondes s"
}
function Start-Fond([string] $Nom, [string] $Exe, [string[]] $Arguments) {
    $Demarres[$Nom] = Start-Process -FilePath $Exe -ArgumentList $Arguments -PassThru -WindowStyle Hidden `
        -WorkingDirectory $PSScriptRoot -RedirectStandardOutput "reports\$Nom.log" -RedirectStandardError "reports\$Nom.err.log"
}
function Set-Profondeur([int] $De, [int] $Vers) {              # garde les fins de ligne LF (empreintes DVC)
    $f = Join-Path $PSScriptRoot 'params.yaml'
    [IO.File]::WriteAllText($f, [IO.File]::ReadAllText($f).Replace("max_depth: $De ", "max_depth: $Vers "))
}
function Wait-FlowRun([string] $Id, [int] $Secondes = 300) {   # attend l'etat final d'une execution Prefect
    $fin = (Get-Date).AddSeconds($Secondes)
    do { $fr = Invoke-RestMethod "$Prefect/flow_runs/$Id"; if ($fr.state.type -in 'COMPLETED', 'FAILED', 'CRASHED', 'CANCELLED') { return $fr }; Start-Sleep 3 }
    while ((Get-Date) -lt $fin)
    throw "execution $Id toujours $($fr.state.name) apres $Secondes s (worker demarre ?)"
}
function Get-Alertes { if (Test-Path reports\alertes.log) { @(Get-Content reports\alertes.log).Count } else { 0 } }
$chrono = [Diagnostics.Stopwatch]::StartNew()

try {
    # -------------------------------------------------------------------------
    Write-Step 'Outils, serveur MLflow et donnees'
    foreach ($p in $Py, $NodeRed, $PythonServiceFlaml) { if (-not (Test-Path $p)) { throw "Introuvable : $p" } }
    $null = Invoke-Native { & $Py -c "import prefect, dvc, mlflow, sqlalchemy; print('prefect', prefect.__version__, '| dvc', dvc.__version__, '| mlflow', mlflow.__version__, '| sqlalchemy', sqlalchemy.__version__)" }
    $sqla = (& $Py -c "import sqlalchemy; print(sqlalchemy.__version__)")
    if ($sqla -notlike '2.0.*') { throw "SQLAlchemy $sqla : le planificateur de Prefect 3.9 echoue avec 2.1 (pip install 'sqlalchemy[asyncio]<2.1')" }
    Write-Host ("  node {0} | node-red {1}" -f (node --version), (node -e "console.log(require('./outils/node_modules/node-red/package.json').version)"))
    try { $null = Invoke-WebRequest -UseBasicParsing "$TrackingUri/health" -TimeoutSec 3 } catch { throw "Serveur MLflow injoignable sur $TrackingUri" }
    if (-not (Test-Path data\transactions.csv)) { $null = Invoke-Native { dvc pull } }
    $seuil = (Select-String params.yaml -Pattern 'seuil_f1:\s*([\d.]+)').Matches[0].Groups[1].Value
    Assert-Vrai ((Select-String params.yaml -Pattern 'max_depth: 12 ' -Quiet)) "parametres de reference (max_depth 12), seuil F1 $seuil"

    # -------------------------------------------------------------------------
    Write-Step 'Etape 1 : serveur Prefect'
    if (Test-Port 4200) { Write-Host '  serveur Prefect deja en marche : reutilise' }
    else { Start-Fond 'prefect-serveur' (Join-Path $PSScriptRoot '.venv\Scripts\prefect.exe') @('server', 'start', '--host', '127.0.0.1', '--port', '4200') }
    Wait-Url "$Prefect/health" 'prefect-serveur'
    Write-Ok "tableau de bord : http://127.0.0.1:4200"

    Write-Step 'Etape 2 : workflow reentrainement-fraude'
    $s = Invoke-Native { & $Py flow_mlops.py } 'Running stage|F1 |NOTIFICATION|Flow run .* Finished'
    Assert-Vrai ($global:DernierCode -eq 0 -and ($s -match 'modele accepte')) 'workflow termine (Completed), modele accepte'

    Write-Step 'Etape 3 : regle de qualite (max_depth 2, puis retour a 12)'
    Set-Profondeur 12 2
    try { $s = Invoke-Native { & $Py flow_mlops.py } 'evaluation :|valider.*Failed|Flow run .* Finished' }
    finally { Set-Profondeur 2 12 }
    Assert-Vrai ($global:DernierCode -ne 0 -and ($s -match 'modele refuse')) 'workflow arrete (Failed) par la regle de qualite'
    $s = Invoke-Native { & $Py flow_mlops.py } 'is cached|F1 |Flow run .* Finished'
    Assert-Vrai ($global:DernierCode -eq 0 -and ($s -match 'is cached')) 'retour a 12 : modele repris du cache DVC, workflow Completed'

    # -------------------------------------------------------------------------
    Write-Step 'Etape 4 : planification (pool, deploiement hebdomadaire, worker)'
    $null = Invoke-Native { prefect work-pool inspect pool-tp } '^$'                    # existe deja ?
    if ($global:DernierCode -ne 0) { $null = Invoke-Native { prefect work-pool create --type process pool-tp } 'Created' }
    $s = Invoke-Native { prefect --no-prompt deploy flow_mlops.py:reentrainement --name hebdomadaire --pool pool-tp --cron '0 6 * * 1' } 'successfully created'
    $dep = (Invoke-RestMethod "$Prefect/deployments/name/reentrainement-fraude/hebdomadaire").id
    Write-Host "  identifiant du deploiement : $dep"
    $workers = Invoke-RestMethod -Method Post "$Prefect/work_pools/pool-tp/workers/filter" -ContentType 'application/json' -Body '{}'
    if (-not ($workers | Where-Object { $_.status -eq 'ONLINE' })) {
        Start-Fond 'prefect-worker' (Join-Path $PSScriptRoot '.venv\Scripts\prefect.exe') @('worker', 'start', '--pool', 'pool-tp')
        Start-Sleep 10
    } else { Write-Host '  worker deja en ligne : reutilise' }
    $corps = @{ deployments = @{ id = @{ any_ = @($dep) } }; flow_runs = @{ state = @{ type = @{ any_ = @('SCHEDULED') } } }; sort = 'EXPECTED_START_TIME_ASC'; limit = 3 } | ConvertTo-Json -Depth 6
    for ($i = 0; $i -lt 20; $i++) {                            # le planificateur tourne toutes les 60 s
        $runs = Invoke-RestMethod -Method Post "$Prefect/flow_runs/filter" -ContentType 'application/json' -Body $corps
        $plan = @($runs | Where-Object { $_.auto_scheduled })
        if ($plan.Count) { break }; Start-Sleep 6
    }
    Assert-Vrai ($plan.Count -gt 0) ("executions planifiees creees : " + (($plan | ForEach-Object { $_.expected_start_time }) -join ', ') + ' (UTC)')

    Write-Step 'Etape 5 : execution du deploiement (equivalent du Quick run)'
    $fr = Invoke-RestMethod -Method Post "$Prefect/deployments/$dep/create_flow_run" -ContentType 'application/json' -Body '{}'
    $fr = Wait-FlowRun $fr.id
    Assert-Vrai ($fr.state.type -eq 'COMPLETED') "execution '$($fr.name)' executee par le worker : $($fr.state.name)"

    # -------------------------------------------------------------------------
    Write-Step 'Etapes 6 et 7 : Node-RED et flux 1 (reentrainer d''un clic)'
    if (Test-Port 1880) { Write-Host '  Node-RED deja en marche : reutilise' }
    else { Start-Fond 'node-red' 'node' @("`"$NodeRed`"", '--userDir', '.node-red') }
    Wait-Url "$NR/" 'node-red'
    $null = Invoke-Native { & $Py nodered/construire_flux.py $dep } 'flux deployes'
    Start-Sleep 5                                               # le redeploiement redemarre les flux
    $dernier = $null
    for ($essai = 1; $essai -le 3 -and -not $dernier; $essai++) {
        $t0 = (Get-Date).ToUniversalTime().AddSeconds(-2).ToString('o')
        $null = Invoke-RestMethod -Method Post "$NR/inject/f1_inject"                # le petit bouton du noeud inject
        Start-Sleep 4
        $filtre = @{ deployments = @{ id = @{ any_ = @($dep) } }; flow_runs = @{ expected_start_time = @{ after_ = $t0 } }; sort = 'EXPECTED_START_TIME_ASC'; limit = 5 }
        $runs = Invoke-RestMethod -Method Post "$Prefect/flow_runs/filter" -ContentType 'application/json' -Body ($filtre | ConvertTo-Json -Depth 6)
        $dernier = $runs | Where-Object { -not $_.auto_scheduled } | Select-Object -First 1   # PS 5.1 : deroule le tableau JSON ; lundis exclus
    }
    if (-not $dernier) { throw 'aucune execution creee par le bouton Node-RED' }
    $fr = Wait-FlowRun $dernier.id
    Assert-Vrai ($fr.state.type -eq 'COMPLETED') "bouton Node-RED -> execution '$($fr.name)' : $($fr.state.name)"

    Write-Step 'Etape 8 : flux 2 (surveillance du service FLAML, port 8101)'
    $env:PATH = (Split-Path $PythonServiceFlaml) + ';' + $env:PATH                  # uvicorn de l'env. du service
    $env:MLFLOW_TRACKING_URI = $TrackingUri
    if (Test-Port 8101) { Write-Host '  service 8101 deja en marche : reutilise (la panne ne sera pas simulee)' }
    else { Start-Fond 'serve-8101' $PythonServiceFlaml @('-m', 'mlflow', 'models', 'serve', '-m', 'models:/fraude-flaml@production', '-p', '8101', '--env-manager', 'local') }
    Wait-Url 'http://127.0.0.1:8101/ping' 'serve-8101'
    $n0 = Get-Alertes; Start-Sleep 25
    Assert-Vrai ((Get-Alertes) -eq $n0) 'service en marche : aucune alerte en 25 s'
    if ($Demarres.ContainsKey('serve-8101')) {
        Stop-Demarre 'serve-8101' 8101; $n1 = Get-Alertes; Start-Sleep 25
        $nouv = (Get-Alertes) - $n1
        Assert-Vrai ($nouv -ge 2) "panne : $nouv alertes horodatees ajoutees a reports\alertes.log"
        Write-Host ('  ' + (Get-Content reports\alertes.log -Tail 1)) -ForegroundColor Yellow
        Start-Fond 'serve-8101' $PythonServiceFlaml @('-m', 'mlflow', 'models', 'serve', '-m', 'models:/fraude-flaml@production', '-p', '8101', '--env-manager', 'local')
        Wait-Url 'http://127.0.0.1:8101/ping' 'serve-8101'; Start-Sleep 5
        $n2 = Get-Alertes; Start-Sleep 25
        Assert-Vrai ((Get-Alertes) -eq $n2) 'service relance : les alertes cessent'
    }

    Write-Step 'Etape 9 : export des flux (nodered/flows.json, JSON formate)'
    $flux = Invoke-WebRequest -UseBasicParsing "$NR/flows" -Headers @{ 'Node-RED-API-Version' = 'v1' }
    $null = Invoke-Native { $flux.Content | & $Py -c "import sys, json; json.dump(json.loads(sys.stdin.buffer.read()), open('nodered/flows.json', 'w', encoding='utf-8'), indent=4, ensure_ascii=False)" }
    $n = (Get-Content nodered\flows.json -Encoding UTF8 | ConvertFrom-Json).Count
    Assert-Vrai ($n -eq 16) "nodered/flows.json : $n objets (2 onglets, 14 noeuds)"
}
finally {
    if ($GarderServices) {
        if ($Demarres.Count) { Write-Host ("`nServices laisses en marche : " + (($Demarres.Keys | Sort-Object) -join ', ')) }
    } else {
        foreach ($n in @($Demarres.Keys)) { Stop-Demarre $n }
    }
}

$chrono.Stop()
Write-Host ''
Write-Host ("TP7 termine en {0:N0} s - Prefect : http://127.0.0.1:4200 | Node-RED : $NR | MLflow : $TrackingUri (experience tp7-automatisation)" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
