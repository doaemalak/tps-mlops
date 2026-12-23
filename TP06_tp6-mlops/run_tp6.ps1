<#
.SYNOPSIS
    Rejoue l'integralite du TP 6 (AutoML H2O-3 et FLAML, deploiement, panne controlee) et envoie
    tout dans MLflow (experience tp6-automl-deploiement, modeles fraude-h2o et fraude-flaml).

.DESCRIPTION
    1. verifie l'environnement, le serveur MLflow et une version de Java acceptee par H2O (8 a 17)
    2. etape 1 : demarre la plateforme H2O sur 127.0.0.1:54321 (si elle ne tourne pas deja)
    3. etape 2 : AutoML H2O (max_models=10, seed=42), meilleur modele -> registre (fraude-h2o)
    4. etape 4 : alias production + point de terminaison H2O (port 8100)
    5. etape 5 : client, trois series de 50 appels
    6. etape 6 : meme chaine avec FLAML (max_iter=25, seed=42), port 8101
    7. etape 7 : panne controlee (H2O arrete, puis redemarre, puis service recharge)
    8. etape 8 : tableau comparatif genere a partir des mesures, journalise dans MLflow
    Seuls les processus demarres par ce script sont arretes a la fin (sauf -GarderServices).

.EXAMPLE
    .\run_tp6.ps1
    .\run_tp6.ps1 -JavaHome 'C:\Program Files\Eclipse Adoptium\jdk-17.0.13.7-hotspot' -GarderServices
    .\run_tp6.ps1 -SansPanne
#>
[CmdletBinding()]
param(
    [string] $JavaHome    = 'C:\Program Files\Java\jdk-11',   # Java 8 a 17 (Java 21 est refuse par H2O 3.46)
    [string] $TrackingUri = 'http://127.0.0.1:5000',
    [int]    $PortH2O     = 8100,                               # point de terminaison du modele H2O
    [int]    $PortFlaml   = 8101,                               # point de terminaison du modele FLAML
    [int]    $Series      = 3,                                  # series de 50 appels par service
    [switch] $SansPanne,                                        # ne pas jouer l'etape 7
    [switch] $GarderServices                                    # laisser H2O et les services tourner a la fin
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Py     = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Mlflow = Join-Path $PSScriptRoot '.venv\Scripts\mlflow.exe'
$Java   = Join-Path $JavaHome 'bin\java.exe'
$UrlH2O = 'http://127.0.0.1:54321'                              # fixe : src/*.py et .h2oconfig
$env:PATH = (Join-Path $PSScriptRoot '.venv\Scripts') + ';' + $env:PATH   # uvicorn du .venv pour 'mlflow models serve'
$env:MLFLOW_TRACKING_URI = $TrackingUri
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'
$Corps = '{"dataframe_records": [{"montant": 8500.0, "anciennete": 3, "freq_24h": 9, "nuit": 1}]}'
$global:Etape = 0
$Demarres = @{}                                                  # nom -> processus lance par ce script

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Invoke-Native([scriptblock] $Commande, [switch] $Tolerer) {   # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $bruit = 'View (run|experiment)|^System\.Management|^\s*$|^H2O_|^Python_version|^-{10}|community edition|H2O-3 Secure|production support|artifact extraction|oss-vs-secure|enterprise@h2o|^\+-{20}|^\|\s+\|$|single-thread|warnings\.warn|cloudpickle format|Waiting up to|progress: \||\(done\) 100%|Closing connection|session _sid'
    if ($Tolerer) { $bruit += '|^\s|^Traceback|^The above exception|^During handling|^TimeoutError|^urllib3\.' }   # trace Python -> derniere ligne seule
    try {
        & $Commande 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch $bruit } |
            ForEach-Object { Write-Host "  $_" }
        $global:DernierCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    if ($global:DernierCode -ne 0 -and -not $Tolerer) { throw "commande en echec (code $global:DernierCode)" }
}
function Test-Port([int] $Port) {
    [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}
function Stop-Arbre([int] $Id) {                           # mlflow.exe -> python -> uvicorn -> python
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$Id" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Arbre $_.ProcessId }
    Stop-Process -Id $Id -Force -ErrorAction SilentlyContinue
}
function Stop-Demarre([string] $Nom, [int] $Port) {
    if (-not $Demarres.ContainsKey($Nom)) { return }
    Stop-Arbre $Demarres[$Nom].Id; $Demarres.Remove($Nom)
    for ($i = 0; $i -lt 30 -and (Test-Port $Port); $i++) { Start-Sleep 1 }
    Write-Host "  $Nom arrete (port $Port libre)"
}
function Wait-Url([string] $Url, [string] $Nom, [int] $Secondes = 180) {
    $fin = (Get-Date).AddSeconds($Secondes)
    while ((Get-Date) -lt $fin) {
        try { if ((Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 3).StatusCode -eq 200) { return } } catch { }
        if ($Demarres.ContainsKey($Nom) -and $Demarres[$Nom].HasExited) { throw "$Nom s'est arrete au demarrage : voir son journal dans reports\" }
        Start-Sleep 2
    }
    throw "$Nom ne repond pas sur $Url apres $Secondes s"
}
function Start-H2O([string] $Log) {
    if (Test-Port 54321) { Write-Host "  H2O tourne deja sur $UrlH2O : il est reutilise"; return }
    $jar = Join-Path $PSScriptRoot '.venv\Lib\site-packages\h2o\backend\bin\h2o.jar'
    # -ip / -web_ip : H2O n'ecoute que sur la boucle locale (sinon Flow est expose sur le reseau local)
    $Demarres['h2o'] = Start-Process -FilePath $Java -PassThru -WindowStyle Hidden -WorkingDirectory $PSScriptRoot `
        -ArgumentList '-jar', "`"$jar`"", '-ip', '127.0.0.1', '-web_ip', '127.0.0.1', '-port', '54321' `
        -RedirectStandardOutput "reports\$Log.log" -RedirectStandardError "reports\$Log.err.log"
    Wait-Url "$UrlH2O/3/Cloud" 'h2o'
    Write-Host "  H2O demarre (PID $($Demarres['h2o'].Id)) : H2O Flow sur $UrlH2O"
}
function Start-Endpoint([string] $Modele, [int] $Port, [string] $Nom) {
    if (Test-Port $Port) { throw "port $Port deja occupe : arreter ce service ou choisir un autre port (-PortH2O / -PortFlaml)" }
    $Demarres[$Nom] = Start-Process -FilePath $Mlflow -PassThru -WindowStyle Hidden -WorkingDirectory $PSScriptRoot `
        -ArgumentList 'models', 'serve', '-m', "models:/$Modele@production", '-p', $Port, '--env-manager', 'local' `
        -RedirectStandardOutput "reports\$Nom.log" -RedirectStandardError "reports\$Nom.err.log"
    Wait-Url "http://127.0.0.1:$Port/ping" $Nom
    $r = Invoke-Prediction $Port 180                         # appel de chauffe : le 1er appel charge le modele
    Write-Host ("  {0} sert models:/{1}@production sur le port {2} | chauffe : HTTP {3} en {4:N1} s" -f $Nom, $Modele, $Port, $r.Code, $r.Secondes)
}
function Invoke-Prediction([int] $Port, [int] $Delai = 60) {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "http://127.0.0.1:$Port/invocations" `
            -ContentType 'application/json' -Body $Corps -TimeoutSec $Delai
        $res = @{ Code = [int]$r.StatusCode; Corps = $r.Content }
    } catch {
        if (-not $_.Exception.Response) { throw }
        $res = @{ Code = [int]$_.Exception.Response.StatusCode; Corps = $_.ErrorDetails.Message }
    }
    $res.Secondes = $sw.Elapsed.TotalSeconds
    [pscustomobject]$res
}
function Show-Erreur($Reponse, [string] $Motif) {          # message + cause racine (stack_trace du serveur)
    $j = $Reponse.Corps | ConvertFrom-Json
    Write-Host ("  HTTP {0} {1} : {2}" -f $Reponse.Code, $j.error_code, ($j.message -split "`n")[0]) -ForegroundColor Yellow
    ($j.stack_trace -split "`n") | Where-Object { $_ -match $Motif } | Select-Object -Last 2 |
        ForEach-Object { Write-Host ("    " + $_.Trim()) -ForegroundColor Yellow }
}
function Invoke-Client([int] $Port) {                   # une serie interrompue est notee, pas fatale
    Remove-Item "reports\latence_${Port}_serie*.json" -ErrorAction SilentlyContinue
    for ($i = 1; $i -le $Series; $i++) {
        Write-Host "  -- serie $i"
        Invoke-Native { & $Py src/client.py $Port } -Tolerer
        if ($global:DernierCode -eq 0) { Copy-Item "reports\latence_$Port.json" "reports\latence_${Port}_serie$i.json" -Force }
        else { Write-Host "  serie $i interrompue : un appel a depasse le delai de 10 s du client" -ForegroundColor Yellow }
    }
    if (-not (Test-Path "reports\latence_${Port}_serie*.json")) { throw "aucune serie complete sur le port $Port" }
}
$chrono = [Diagnostics.Stopwatch]::StartNew()

try {
    # -------------------------------------------------------------------------
    Write-Step 'Environnement, serveur MLflow et Java'
    foreach ($p in $Py, $Mlflow, $Java) { if (-not (Test-Path $p)) { throw "Introuvable : $p" } }
    Invoke-Native { & $Py -c "import h2o, flaml, mlflow, lightgbm, sklearn; print('h2o', h2o.__version__, '| flaml', flaml.__version__, '| mlflow', mlflow.__version__, '| lightgbm', lightgbm.__version__)" }
    try { $null = Invoke-WebRequest -UseBasicParsing "$TrackingUri/health" -TimeoutSec 3 }
    catch { throw "Serveur MLflow injoignable sur $TrackingUri : le demarrer (mlflow server --host 127.0.0.1 --port 5000 ...)." }
    $v = (cmd /c "`"$Java`" -version 2>&1") -join ' '
    if ($v -notmatch 'version "(\d+)(?:\.(\d+))?') { throw "version de Java illisible : $v" }
    $majeure = [int]$Matches[1]; if ($majeure -eq 1) { $majeure = [int]$Matches[2] }   # 1.8 -> 8
    if ($majeure -lt 8 -or $majeure -gt 17) { throw "Java $majeure refuse par H2O 3.46 (8 a 17) : passer -JavaHome vers un JDK 11 ou 17" }
    Write-Host "  Java $majeure ($Java) | MLflow joignable sur $TrackingUri"
    New-Item -ItemType Directory -Force data, reports, models, captures | Out-Null
    if (-not (Test-Path data/transactions.csv)) { Invoke-Native { & $Py donnees.py } }

    # -------------------------------------------------------------------------
    Write-Step 'Etape 1 : plateforme H2O'
    Start-H2O 'h2o-serveur'

    Write-Step 'Etape 2 : AutoML H2O (max_models=10, seed=42) -> registre fraude-h2o'
    Invoke-Native { & $Py src/h2o_automl.py }

    Write-Step "Etape 4 : alias production et point de terminaison H2O (port $PortH2O)"
    Invoke-Native { & $Py src/promouvoir.py fraude-h2o }
    Start-Endpoint 'fraude-h2o' $PortH2O "serve-$PortH2O"

    Write-Step "Etape 5 : client H2O, $Series series de 50 appels"
    Invoke-Client $PortH2O

    # -------------------------------------------------------------------------
    Write-Step 'Etape 6 : FLAML (max_iter=25, seed=42) -> registre fraude-flaml'
    Invoke-Native { & $Py src/flaml_automl.py }
    Invoke-Native { & $Py src/promouvoir.py fraude-flaml }
    Start-Endpoint 'fraude-flaml' $PortFlaml "serve-$PortFlaml"
    Invoke-Client $PortFlaml

    # -------------------------------------------------------------------------
    if ($SansPanne) {
        Write-Step 'Etape 7 : panne controlee ignoree (-SansPanne)'
    } elseif (-not $Demarres.ContainsKey('h2o')) {
        Write-Step 'Etape 7 : panne controlee ignoree (H2O n''a pas ete demarre par ce script, on ne l''arrete pas)'
    } else {
        Write-Step 'Etape 7 : panne controlee'
        Stop-Demarre 'h2o' 54321
        $r = Invoke-Prediction $PortFlaml
        Write-Host ("  H2O arrete -> port {0} (FLAML) : HTTP {1} {2}" -f $PortFlaml, $r.Code, $r.Corps) -ForegroundColor Green
        Write-Host "  H2O arrete -> port $PortH2O (H2O) :"
        Show-Erreur (Invoke-Prediction $PortH2O) 'H2OConnectionError|WinError'
        Start-H2O 'h2o-serveur-redemarre'
        Write-Host "  H2O redemarre, service $PortH2O inchange :"
        Show-Erreur (Invoke-Prediction $PortH2O) 'H2OKeyNotFound|not found'
        Stop-Demarre "serve-$PortH2O" $PortH2O
        Start-Endpoint 'fraude-h2o' $PortH2O "serve-$PortH2O"
        Invoke-Native { & $Py src/client.py $PortH2O } -Tolerer
        if ($global:DernierCode -eq 0) { Copy-Item "reports\latence_$PortH2O.json" "reports\latence_${PortH2O}_apres_panne.json" -Force }
    }

    # -------------------------------------------------------------------------
    Write-Step 'Etape 8 : tableau comparatif et journalisation MLflow'
    Invoke-Native { & $Py src/comparer.py }
}
finally {
    if ($GarderServices) {
        if ($Demarres.Count) { Write-Host ("`nServices laisses en marche : " + (($Demarres.Keys | Sort-Object) -join ', ')) }
    } else {
        foreach ($n in @($Demarres.Keys)) {
            $port = switch -Wildcard ($n) { 'h2o' { 54321 } 'serve-*' { [int]$n.Substring(6) } }
            Stop-Demarre $n $port
        }
    }
}

$chrono.Stop()
Write-Host ''
Write-Host ("TP6 termine en {0:N0} s - resultats dans MLflow : {1} (experience tp6-automl-deploiement, modeles fraude-h2o / fraude-flaml)" -f $chrono.Elapsed.TotalSeconds, $TrackingUri) -ForegroundColor Green
