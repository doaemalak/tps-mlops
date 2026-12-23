<#
.SYNOPSIS
    Rejoue l'integralite du TP 2 (pipeline MLOps simple) en une seule commande.

.DESCRIPTION
    1. Verifie l'environnement (venv cree depuis requirements.txt si absent)
    2. Demarre le serveur de suivi MLflow s'il ne repond pas deja
    3. Genere les donnees (graine fixe) et controle leur qualite (valider.py)
    4. Lance le pipeline : execution parente + enfants, regle de validation
    5. Verifie le garde-fou : modele volontairement degrade -> refus attendu
    6. Verifie le controle des donnees : fichier corrompu -> refus attendu
    7. Rejoue le pipeline de facon portable avec 'mlflow run'
    8. Defis : mesure taille/latence (defi 1) et seuil de cout (defi 2)

.EXAMPLE
    .\run_tp2.ps1
    .\run_tp2.ps1 -SkipDefis
    .\run_tp2.ps1 -Binome binome-07
#>
[CmdletBinding()]
param(
    [string] $TrackingUri = 'http://127.0.0.1:5000',
    [string] $Experiment  = 'tp2-pipeline',
    [string] $Binome      = 'binome-moumen',
    [switch] $SkipGardeFou,
    [switch] $SkipDefis
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot

$Venv   = Join-Path $PSScriptRoot '.venv\Scripts'
$Py     = Join-Path $Venv 'python.exe'
$Mlflow = Join-Path $Venv 'mlflow.exe'

$env:PATH                      = "$Venv;$env:PATH"   # equivalent de Activate.ps1 pour 'mlflow run'
$env:PYTHONIOENCODING          = 'utf-8'             # evite les erreurs d'affichage Unicode sous Windows
$env:PYTHONWARNINGS            = 'ignore'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:MLFLOW_TRACKING_URI       = $TrackingUri

$global:StepNo = 0
function Write-Step([string] $Title) {
    $global:StepNo++
    Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:StepNo, $Title) -ForegroundColor Cyan
}

# Lance une commande native et renvoie son code retour, sans que la sortie
# d'erreur de Python ne declenche 'Stop' (comportement de PowerShell 5.1).
# Les lignes de trace Python sont filtrees pour garder une sortie lisible.
function Invoke-Native([scriptblock] $Command) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Command 2>&1 | ForEach-Object { "$_" } |
            Where-Object { $_ -notmatch '^(Traceback|\s+File |\s+\^|\s+raise |\s+return |\s+self\.|\s+with |\s+subprocess\.)|View (run|experiment)|CalledProcessError|^System\.Management' } |
            ForEach-Object { Write-Host "  $_" }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previous }
    return $code
}

function Assert-Code([int] $Code, [int] $Expected, [string] $What) {
    if ($Code -ne $Expected) { throw "$What : code retour $Code (attendu $Expected)." }
    Write-Host ("  -> code de sortie {0} (attendu {1}) : OK" -f $Code, $Expected) -ForegroundColor Green
}

function Test-MlflowServer {
    try   { (Invoke-WebRequest -UseBasicParsing "$TrackingUri/health" -TimeoutSec 2).StatusCode -eq 200 }
    catch { $false }
}

$chrono = [System.Diagnostics.Stopwatch]::StartNew()

# -----------------------------------------------------------------------------
Write-Step 'Environnement'
if (-not (Test-Path $Py)) {
    Write-Host '  venv absent : creation depuis requirements.txt...'
    python -m venv .venv
    Assert-Code (Invoke-Native { & $Py -m pip install -q -r requirements.txt }) 0 'pip install'
}
New-Item -ItemType Directory -Force data, src, reports, models | Out-Null
Assert-Code (Invoke-Native { & $Py -c "import mlflow, sklearn, yaml, matplotlib; print('mlflow', mlflow.__version__, '| scikit-learn', sklearn.__version__)" }) 0 'imports'

# -----------------------------------------------------------------------------
Write-Step "Serveur de suivi MLflow ($TrackingUri)"
if (Test-MlflowServer) {
    Write-Host '  serveur deja demarre.'
} else {
    $uri = [Uri] $TrackingUri
    $serverArgs = @('server', '--host', $uri.Host, '--port', $uri.Port,
                    '--backend-store-uri', 'sqlite:///mlflow.db',
                    '--default-artifact-root', './mlartifacts')
    $proc = Start-Process -FilePath $Mlflow -ArgumentList $serverArgs -WindowStyle Hidden -PassThru `
                          -RedirectStandardOutput 'mlflow-server.out.log' -RedirectStandardError 'mlflow-server.err.log'
    Write-Host "  demarrage du serveur (PID $($proc.Id))..." -NoNewline
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-MlflowServer)) {
        if ($proc.HasExited)          { throw 'Le serveur MLflow s''est arrete : voir mlflow-server.err.log' }
        if ((Get-Date) -gt $deadline) { throw 'Le serveur MLflow ne repond pas apres 90 s.' }
        Start-Sleep -Seconds 2; Write-Host '.' -NoNewline
    }
    Write-Host ' pret.'
}

# -----------------------------------------------------------------------------
Write-Step 'Donnees : generation (graine fixe) et controle qualite'
Assert-Code (Invoke-Native { & $Py donnees.py }) 0 'donnees.py'
Assert-Code (Invoke-Native { & $Py src/valider.py }) 0 'valider.py'

# -----------------------------------------------------------------------------
Write-Step 'Pipeline : valider -> preparer -> entrainer -> evaluer -> regle de validation'
Assert-Code (Invoke-Native { & $Py pipeline.py }) 0 'pipeline.py'

# -----------------------------------------------------------------------------
if (-not $SkipGardeFou) {
    Write-Step 'Garde-fou : modele volontairement degrade (foret de profondeur 2)'
    Copy-Item params.yaml params.yaml.bak -Force
    try {
        $degrade = @'
import yaml
p = yaml.safe_load(open('params.yaml'))
p['entrainement'].update(modele='random_forest', max_depth=2, ajuster_seuil=False)
yaml.safe_dump(p, open('params.yaml', 'w'), sort_keys=False)
'@
        Assert-Code (Invoke-Native { $degrade | & $Py - }) 0 'degradation de params.yaml'
        Assert-Code (Invoke-Native { & $Py pipeline.py }) 1 'pipeline.py (modele degrade)'
    } finally {
        Move-Item params.yaml.bak params.yaml -Force           # params.yaml toujours restaure
    }

    Write-Step 'Controle des donnees : fichier volontairement corrompu'
    $corrompre = @'
import pandas as pd, numpy as np
df = pd.read_csv('data/transactions.csv')
df.loc[df.sample(40, random_state=1).index, 'montant'] = -df['montant']
df.loc[df.sample(25, random_state=2).index, 'anciennete'] = np.nan
df.loc[df.sample(10, random_state=3).index, 'nuit'] = 3
df.to_csv('data/transactions_corrompu.csv', index=False)
'@
    Assert-Code (Invoke-Native { $corrompre | & $Py - }) 0 'creation du fichier corrompu'
    Assert-Code (Invoke-Native { & $Py src/valider.py data/transactions_corrompu.csv }) 1 'valider.py (fichier corrompu)'
}

# -----------------------------------------------------------------------------
Write-Step "Pipeline portable : mlflow run . (experimentation '$Experiment')"
Assert-Code (Invoke-Native { & $Mlflow run . --env-manager local --experiment-name $Experiment }) 0 'mlflow run'

# -----------------------------------------------------------------------------
if (-not $SkipDefis) {
    Write-Step "Defi 1 : modele sous contraintes (execution '$Binome')"
    Assert-Code (Invoke-Native { & $Py pipeline_defi.py $Binome }) 0 'pipeline_defi.py'

    Write-Step 'Defi 2 : seuil de decision qui minimise le cout'
    Assert-Code (Invoke-Native { & $Py src/seuil_cout.py }) 0 'seuil_cout.py'
}

# -----------------------------------------------------------------------------
$chrono.Stop()
Write-Host ''
Write-Host ("TP2 termine en {0:N0} s - consultez {1}" -f $chrono.Elapsed.TotalSeconds, $TrackingUri) -ForegroundColor Green
