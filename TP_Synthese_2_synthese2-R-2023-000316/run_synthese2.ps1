<#
.SYNOPSIS
    Rejoue la partie deterministe du TP de synthese 2 et verifie les resultats de la graine G = 316.

.DESCRIPTION
    1. outils, serveur MLflow, dvc pull, donnees v1 (md5 68a57c72)
    2. pipeline dvc repro : F1 0.7727, puis retour v2 / v1 par git + dvc checkout (F1 0.733 sur la v2)
    3. validation : un fichier sans PPV est refuse ; profondeur 2 : le modele est refuse
    4. registre : alias production sur la version 1, service sur le port 8000 (200, puis 400 sans dosage)
    5. explications : importance, SHAP, equite, retrait de prix_br, modeles lisibles
    6. flux Prefect : profondeur 2 et fuite decision_cnops, tous deux refuses (rien n'est enregistre)

    Ne sont pas rejoues ici, car ils dependent du temps ou d'outils a part : FLAML (budget en secondes), H2O,
    Orange, Node-RED et la capture des interfaces (voir README.md). Seuls les services demarres par ce script
    sont arretes a la fin. Le serveur MLflow (port 5000) doit deja tourner : le script ne le touche pas.

.EXAMPLE
    .\run_synthese2.ps1
#>
[CmdletBinding()]
param(
    [string] $TrackingUri = 'http://127.0.0.1:5000'
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Prefect = 'http://127.0.0.1:4200/api'
$Xl = 'data\brut\ref-des-medicaments-cnops-2014.xlsx'
$env:PATH = (Join-Path $PSScriptRoot '.venv\Scripts') + ';' + $env:PATH
$env:PREFECT_API_URL = $Prefect; $env:MLFLOW_TRACKING_URI = $TrackingUri; $env:PYTHONPATH = 'src'
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'; $env:PYTHONIOENCODING = 'utf-8'
$global:Etape = 0
$Demarres = @{}

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Assert-Vrai([bool] $Condition, [string] $Message) {
    if (-not $Condition) { throw "verification en echec : $Message" }
    Write-Host "  OK  $Message" -ForegroundColor Green
}
function Invoke-Native([scriptblock] $Commande) {      # stderr ne declenche pas 'Stop' (PowerShell 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $s = @(& $Commande 2>&1 | ForEach-Object { "$_" }); $global:DernierCode = $LASTEXITCODE }
    finally { $ErrorActionPreference = $prev }
    $s -join "`n"
}
function Get-F1 { (Get-Content reports\metrics.json -Raw | ConvertFrom-Json).f1 }
function Get-Md5 { (Get-FileHash $Xl -Algorithm MD5).Hash.ToLower() }
function Set-Donnees([string] $Tag) {                  # retour exact a une version : git checkout, puis dvc checkout
    $null = Invoke-Native { git checkout $Tag -- "$Xl.dvc" }
    $null = Invoke-Native { dvc checkout "$Xl.dvc" }
}
function Test-Port([int] $Port) { [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) }
function Stop-Arbre([int] $Id) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$Id" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Arbre $_.ProcessId }
    Stop-Process -Id $Id -Force -ErrorAction SilentlyContinue
}
function Start-Fond([string] $Nom, [string] $Exe, [string[]] $Arguments, [string] $Url) {
    $Demarres[$Nom] = Start-Process -FilePath $Exe -ArgumentList $Arguments -PassThru -WindowStyle Hidden `
        -WorkingDirectory $PSScriptRoot -RedirectStandardOutput "reports\$Nom.log" -RedirectStandardError "reports\$Nom.err.log"
    $fin = (Get-Date).AddSeconds(240)
    while ((Get-Date) -lt $fin) {
        try { $null = Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 3; return } catch { Start-Sleep 3 }
        if ($Demarres[$Nom].HasExited) { throw "$Nom s'est arrete : voir reports\$Nom.err.log" }
    }
    throw "$Nom ne repond pas sur $Url"
}
$chrono = [Diagnostics.Stopwatch]::StartNew()
$PointeurInitial = [IO.File]::ReadAllBytes("$PSScriptRoot\$Xl.dvc")
$ParamsInitial = [IO.File]::ReadAllBytes("$PSScriptRoot\params.yaml")

try {
    Write-Step 'Outils, serveur MLflow, donnees'
    if (-not (Test-Path $Py)) { throw 'Environnement absent : python -m venv .venv ; pip install -r requirements.txt' }
    try { $null = Invoke-RestMethod "$TrackingUri/health" -TimeoutSec 5 } catch { throw "Serveur MLflow absent sur $TrackingUri" }
    foreach ($p in 8000, 4200) { if (Test-Port $p) { throw "le port $p est occupe : le liberer avant le rejeu" } }
    $null = Invoke-Native { dvc pull }
    Set-Donnees 'donnees-v1'
    Assert-Vrai ((Get-Md5) -eq '68a57c72d5eeb4c5256fba3322393d32') 'donnees v1 : md5 68a57c72, identique au portail'

    Write-Step 'Pipeline DVC et versions des donnees'
    $null = Invoke-Native { dvc repro }
    Assert-Vrai ((Get-F1) -eq 0.7727) "dvc repro sur la v1 : F1 $(Get-F1)"
    $s = Invoke-Native { dvc repro }
    Assert-Vrai ($s -match 'up to date') 'seconde execution : tout vient du cache'
    Set-Donnees 'donnees-v2'; $null = Invoke-Native { dvc repro }
    Assert-Vrai ((Get-F1) -eq 0.733) "dvc repro sur la v2 : F1 $(Get-F1)"
    Set-Donnees 'donnees-v1'; $null = Invoke-Native { dvc repro }
    Assert-Vrai ((Get-Md5) -eq '68a57c72d5eeb4c5256fba3322393d32' -and (Get-F1) -eq 0.7727) 'retour a la v1 : meme md5, meme F1'

    Write-Step 'Regles : fichier non conforme, profondeur 2'
    $copie = Join-Path $env:TEMP 's2_sans_ppv.xlsx'
    $null = Invoke-Native { & $Py -c "import pandas as pd, sys; pd.read_excel(sys.argv[1]).drop(columns='PPV').to_excel(sys.argv[2], index=False)" $Xl $copie }
    $s = Invoke-Native { & $Py src\validation.py $copie }
    Assert-Vrai ($global:DernierCode -ne 0 -and $s -match "colonnes manquantes : \['PPV'\]") 'fichier sans PPV refuse'
    Remove-Item $copie -ErrorAction SilentlyContinue
    [IO.File]::WriteAllText("$PSScriptRoot\params.yaml", [IO.File]::ReadAllText("$PSScriptRoot\params.yaml").Replace('max_depth: 12', 'max_depth: 2'))
    $s = Invoke-Native { dvc repro }
    Assert-Vrai ($global:DernierCode -ne 0 -and $s -match 'MODELE REFUSE') 'profondeur 2 : dvc repro echoue sur la regle de qualite'
    [IO.File]::WriteAllBytes("$PSScriptRoot\params.yaml", $ParamsInitial)
    $null = Invoke-Native { dvc repro }
    Assert-Vrai ((Get-F1) -eq 0.7727) 'retour a la profondeur 12 : F1 0.7727 (cache)'

    Write-Step 'Registre et service du modele de production (port 8000)'
    $s = Invoke-Native { & $Py src\registre.py predire production }
    Assert-Vrai ($s -match 'version 1 ' -and $s -match 'probabilite de non remboursement : 0\.5622') 'production = version 1 : ZINOXIME, P 0.5622'
    Start-Fond 'serve-8000' $Py @('-m', 'mlflow', 'models', 'serve', '-m', 'models:/remboursement-rf@production', '-p', '8000', '--env-manager', 'local') 'http://127.0.0.1:8000/ping'
    $s = Invoke-Native { & $Py src\appeler_service.py }
    Assert-Vrai ($s -match 'HTTP 200' -and $s -match '"predictions": \[1\]') 'requete valide : HTTP 200, prediction 1'
    Assert-Vrai ($s -match 'HTTP 400' -and $s -match "missing inputs \['dosage'\]") 'requete sans dosage : HTTP 400'
    Stop-Arbre $Demarres['serve-8000'].Id; $Demarres.Remove('serve-8000')

    Write-Step 'Explications (donnees v1)'
    $s = Invoke-Native { & $Py src\xp_importance.py }
    Assert-Vrai ($s -match '(?m)^nb_meme_dci\s+0\.2527') 'permutation : nb_meme_dci 0.2527 en tete'
    $s = Invoke-Native { & $Py src\xp_shap.py }
    Assert-Vrai ($s -match 'base \+ somme des contributions = 0\.3336 \+0\.2286 = 0\.5622') 'SHAP : 0.3336 + 0.2286 = 0.5622'
    $s = Invoke-Native { & $Py src\xp_contrefactuel.py }
    Assert-Vrai ($s -match 'statut inverse .* P = 0\.4474') 'contrefactuel : statut inverse, P 0.4474'
    $s = Invoke-Native { & $Py src\xp_voisins.py }
    Assert-Vrai ($s -match 'retire de l entrainement : 0\.2219') 'jumeau retire de l entrainement : P 0.2219'
    $s = Invoke-Native { & $Py src\xp_equite.py }
    Assert-Vrai ($s -match '(?m)^princeps\s+0\.4237\s+0\.1387') 'equite : fausses alertes princeps 13.87 %'
    $s = Invoke-Native { & $Py src\xp_fuite_prix.py }
    Assert-Vrai ($s -match 'sans prix_br ni ecart_br .* F1 0\.7616') 'sans prix_br ni ecart_br : F1 0.7616'
    $s = Invoke-Native { & $Py src\xp_lisibles.py }
    Assert-Vrai ($s -match 'logistique F1 0\.4994' -and $s -match 'arbre profondeur 2 : F1 0\.6122') 'logistique 0.4994, arbre de profondeur 2 0.6122'

    Write-Step 'Flux Prefect : les deux refus (rien n est enregistre au registre)'
    Start-Fond 'prefect-serveur' (Join-Path $PSScriptRoot '.venv\Scripts\prefect.exe') @('server', 'start', '--host', '127.0.0.1', '--port', '4200') "$Prefect/health"
    $s = Invoke-Native { & $Py flows\flow_reentrainement.py --profondeur 2 }
    Assert-Vrai ($global:DernierCode -ne 0 -and $s -match 'F1 0\.3\d+ < seuil 0\.65') 'profondeur 2 : flux Failed sur controler_qualite'
    $s = Invoke-Native { & $Py flows\flow_reentrainement.py --avec-fuite }
    Assert-Vrai ($global:DernierCode -ne 0 -and $s -match "variables non autorisees \['decision_cnops'\]") 'decision_cnops : flux Failed sur controler_explicabilite'
}
finally {
    foreach ($n in @($Demarres.Keys)) { Stop-Arbre $Demarres[$n].Id; Write-Host "  $n arrete" }
    [IO.File]::WriteAllBytes("$PSScriptRoot\params.yaml", $ParamsInitial)
    [IO.File]::WriteAllBytes("$PSScriptRoot\$Xl.dvc", $PointeurInitial)
    $null = Invoke-Native { dvc checkout }
}

$chrono.Stop()
Write-Host ''
Write-Host ("Synthese 2 rejouee en {0:N0} s - matricule R-2023-000316, G = 316, experience MLflow medicaments-R-2023-000316" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
