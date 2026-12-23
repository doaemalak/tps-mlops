<#
.SYNOPSIS
    Rejoue l'integralite du TP 1 (boite a outils MLOps) en une seule commande.

.DESCRIPTION
    1. Verifie l'environnement (venv, mlflow, dvc, git)
    2. Demarre le serveur de suivi MLflow s'il ne repond pas deja
    3. Genere le jeu de donnees (graine fixe)
    4. Lance la serie de 5 entrainements journalises dans MLflow
    5. Selectionne la meilleure execution sur f1_test, l'enregistre dans le
       registre et lui pose l'alias 'production'
    6. Recharge le modele par son alias et fait une prediction de controle
    7. Versionne le jeu de donnees avec DVC (idempotent)

.EXAMPLE
    .\run_tp1.ps1
    .\run_tp1.ps1 -SkipRegister          # uniquement donnees + entrainements
    .\run_tp1.ps1 -Grid '300 12','500 16'
#>
[CmdletBinding()]
param(
    [string]   $TrackingUri = 'http://127.0.0.1:5000',
    [string]   $Experiment  = 'tp1-decouverte',
    [string]   $ModelName   = 'fraude-tp1',
    [string]   $Alias       = 'production',
    [string[]] $Grid        = @('100 4', '200 8', '300 12', '500 16', '600 24'),
    [switch]   $SkipRegister,
    [switch]   $SkipDvc
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot                 # toujours travailler depuis tp-mlops

# --- Outils du venv (appel explicite : pas besoin d'activer le venv) ---------
$Py     = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Mlflow = Join-Path $PSScriptRoot '.venv\Scripts\mlflow.exe'
$Dvc    = Join-Path $PSScriptRoot '.venv\Scripts\dvc.exe'

$env:PYTHONWARNINGS            = 'ignore'        # sortie console lisible
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:MLFLOW_TRACKING_URI       = $TrackingUri

$global:StepNo = 0
function Write-Step([string] $Title) {
    $global:StepNo++
    Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:StepNo, $Title) -ForegroundColor Cyan
}

# Execute une commande native ; echoue proprement si le code retour <> 0.
# (En PowerShell 5.1, ce qui arrive sur stderr ne doit pas declencher 'Stop'.)
function Invoke-Native([scriptblock] $Command, [string] $What) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try     { & $Command; $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $previous }
    if ($code -ne 0) { throw "$What a echoue (code retour $code)." }
}

function Test-MlflowServer {
    try   { (Invoke-WebRequest -UseBasicParsing "$TrackingUri/health" -TimeoutSec 2).StatusCode -eq 200 }
    catch { $false }
}

$chrono = [System.Diagnostics.Stopwatch]::StartNew()

# -----------------------------------------------------------------------------
Write-Step 'Verification de l''environnement'
foreach ($tool in @($Py, $Mlflow, $Dvc)) {
    if (-not (Test-Path $tool)) {
        throw "Introuvable : $tool. Creez le venv : python -m venv .venv ; pip install mlflow dvc scikit-learn pandas numpy joblib"
    }
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git n''est pas installe.' }
New-Item -ItemType Directory -Force data, models, src | Out-Null
Invoke-Native { & $Mlflow --version } 'mlflow --version'
Invoke-Native { & $Dvc --version }    'dvc --version'

# -----------------------------------------------------------------------------
Write-Step "Serveur de suivi MLflow ($TrackingUri)"
if (Test-MlflowServer) {
    Write-Host 'Serveur deja demarre.'
} else {
    $uri  = [Uri] $TrackingUri
    $serverArgs = @('server', '--host', $uri.Host, '--port', $uri.Port,
                    '--backend-store-uri', 'sqlite:///mlflow.db',
                    '--default-artifact-root', './mlartifacts')
    $proc = Start-Process -FilePath $Mlflow -ArgumentList $serverArgs -WindowStyle Hidden -PassThru `
                          -RedirectStandardOutput 'mlflow-server.out.log' `
                          -RedirectStandardError  'mlflow-server.err.log'
    Write-Host "Demarrage du serveur (PID $($proc.Id))..." -NoNewline
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-MlflowServer)) {
        if ($proc.HasExited)          { throw 'Le serveur MLflow s''est arrete : voir mlflow-server.err.log' }
        if ((Get-Date) -gt $deadline) { throw 'Le serveur MLflow ne repond pas apres 90 s.' }
        Start-Sleep -Seconds 2; Write-Host '.' -NoNewline
    }
    Write-Host ' pret.'
}

# -----------------------------------------------------------------------------
Write-Step 'Generation du jeu de donnees'
Invoke-Native { & $Py donnees.py } 'donnees.py'

# -----------------------------------------------------------------------------
Write-Step "Serie de $($Grid.Count) entrainements (experimentation '$Experiment')"
foreach ($p in $Grid) {
    $a = $p -split ' '                            # '200 8' -> n_estimators, max_depth
    $out = Invoke-Native { & $Py src/train.py $a[0] $a[1] 2>$null } "train.py $p"
    Write-Host ("  rf-{0}-{1} : {2}" -f $a[0], $a[1], ($out | Select-String '^F1 =' | Select-Object -Last 1))
}

# -----------------------------------------------------------------------------
if (-not $SkipRegister) {
    Write-Step "Enregistrement de la meilleure execution -> $ModelName@$Alias"
    $register = @'
import sys, mlflow
from mlflow import MlflowClient
experiment, model_name, alias = sys.argv[1:4]
client = MlflowClient()
exp = client.get_experiment_by_name(experiment)
best = client.search_runs([exp.experiment_id], filter_string="metrics.f1_test > 0",
                          order_by=['metrics.f1_test DESC', 'attributes.start_time DESC'],
                          max_results=1)[0]
print('  meilleure execution :', best.info.run_name, best.info.run_id,
      'f1_test = %.4f' % best.data.metrics['f1_test'])
mv = mlflow.register_model(f'runs:/{best.info.run_id}/model', model_name)
client.set_registered_model_alias(model_name, alias, mv.version)
client.set_model_version_tag(model_name, mv.version, 'f1_test', '%.4f' % best.data.metrics['f1_test'])
print('  version', mv.version, 'promue en', alias)
'@
    Invoke-Native { $register | & $Py - $Experiment $ModelName $Alias 2>$null } 'Enregistrement du modele'

    Write-Step "Rechargement par alias (models:/$ModelName@$Alias)"
    $predict = @'
import sys, mlflow, pandas as pd
m = mlflow.pyfunc.load_model(f'models:/{sys.argv[1]}@{sys.argv[2]}')
# montant en float : la signature du modele impose le type double
X = pd.DataFrame([{'montant': 8500.0, 'anciennete': 3, 'freq_24h': 9, 'nuit': 1}])
print('  prediction :', m.predict(X), '(1 = transaction suspecte)')
'@
    Invoke-Native { $predict | & $Py - $ModelName $Alias 2>$null } 'Rechargement du modele'
}

# -----------------------------------------------------------------------------
if (-not $SkipDvc) {
    Write-Step 'Versioning des donnees avec DVC'
    if (-not (Test-Path .git)) { Invoke-Native { git init -q } 'git init' }
    if (-not (Test-Path .dvc)) { Invoke-Native { & $Dvc init -q } 'dvc init' }
    Invoke-Native { & $Dvc add -q data/transactions.csv } 'dvc add'
    Get-Content data/transactions.csv.dvc | ForEach-Object { Write-Host "  $_" }
    Write-Host ("  pointeur : {0} octets pour un CSV de {1} octets" -f `
        (Get-Item data/transactions.csv.dvc).Length, (Get-Item data/transactions.csv).Length)
}

# -----------------------------------------------------------------------------
$chrono.Stop()
Write-Host ''
Write-Host ("TP1 termine en {0:N0} s - consultez {1}" -f $chrono.Elapsed.TotalSeconds, $TrackingUri) -ForegroundColor Green
