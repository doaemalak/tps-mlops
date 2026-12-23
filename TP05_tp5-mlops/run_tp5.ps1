<#
.SYNOPSIS
    Rejoue l'integralite du TP 5 (AutoML et low-code) et envoie tout dans MLflow (experience tp5-automl).

.DESCRIPTION
    1. verifie les deux environnements (projet : FLAML ; Orange : $HOME\orange-env) et le serveur MLflow
    2. etape 1 : reference (regression logistique)
    3. etape 2 : FLAML sur plusieurs budgets (un run MLflow par budget)
    4. etape 3 : journal d'audit de la recherche FLAML
    5. etapes 4 a 6 : workflow Orange execute avec les vrais widgets (scores, captures, .pkcls, .ows)
    6. etapes 7 a 10 : equivalent Python du workflow KNIME (Scorers + composant AutoML)
    7. etape 11 : tableau comparatif genere a partir des mesures, journalise dans MLflow

.EXAMPLE
    .\run_tp5.ps1
    .\run_tp5.ps1 -Budgets 10,60
#>
[CmdletBinding()]
param(
    [int[]]  $Budgets     = @(10, 60, 120),
    [string] $OrangePython = (Join-Path $HOME 'orange-env\Scripts\python.exe'),
    [string] $TrackingUri  = 'http://127.0.0.1:5000'
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'
$global:Etape = 0
function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Invoke-Native([scriptblock] $Commande) {          # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        & $Commande 2>&1 | ForEach-Object { "$_" } |
            Where-Object { $_ -notmatch 'View (run|experiment)|^System\.Management|^\s*$|pickle fallback|serialize|literal|check_relaxed|^\s+File "|^\s+\^|^Traceback|raise TypeError|return \(' } |
            ForEach-Object { Write-Host "  $_" }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    if ($code -ne 0) { throw "commande en echec (code $code)" }
}
$chrono = [Diagnostics.Stopwatch]::StartNew()

# -----------------------------------------------------------------------------
Write-Step 'Environnements et serveur MLflow'
foreach ($p in $Py, $OrangePython) { if (-not (Test-Path $p)) { throw "Introuvable : $p" } }
Invoke-Native { & $Py -c "import flaml, sklearn, mlflow; print('projet : flaml', flaml.__version__, '| scikit-learn', sklearn.__version__, '| mlflow', mlflow.__version__)" }
Invoke-Native { & $OrangePython -c "import Orange; print('orange :', Orange.version.full_version)" }
try { $null = Invoke-WebRequest -UseBasicParsing "$TrackingUri/health" -TimeoutSec 3 }
catch { throw "Serveur MLflow injoignable sur $TrackingUri : le demarrer (mlflow server --host 127.0.0.1 --port 5000 ...)." }
New-Item -ItemType Directory -Force data, reports, models, workflows, captures | Out-Null
if (-not (Test-Path data/transactions.csv)) { Invoke-Native { & $Py donnees.py } }

# -----------------------------------------------------------------------------
Write-Step 'Etape 1 : reference (regression logistique)'
Invoke-Native { & $Py src/reference.py }

Write-Step "Etape 2 : FLAML, budgets $($Budgets -join ', ') s"
foreach ($b in $Budgets) { Invoke-Native { & $Py src/automl.py $b } }

Write-Step 'Etape 3 : journal d''audit de la recherche'
Invoke-Native { & $Py src/inspecter_flaml.py }
Write-Host ("  reports/flaml.log : {0} lignes (equivalent PowerShell de wc -l)" -f (Get-Content reports/flaml.log).Count)

# -----------------------------------------------------------------------------
Write-Step 'Etapes 4 a 6 : workflow Orange (vrais widgets, hors ecran)'
$env:QT_QPA_PLATFORM = 'offscreen'; $env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
Invoke-Native { & $OrangePython src/orange_workflow.py captures }
Invoke-Native { & $OrangePython src/orange_ows.py captures }
Remove-Item Env:QT_QPA_PLATFORM, Env:QT_QPA_FONTDIR

Write-Step 'Etapes 7 a 10 : equivalent Python du workflow KNIME'
Invoke-Native { & $Py src/knime_equivalent.py }

Write-Step 'Etape 11 : tableau comparatif et journalisation MLflow'
Invoke-Native { & $Py src/journaliser_resultats.py }

$chrono.Stop()
Write-Host ''
Write-Host ("TP5 termine en {0:N0} s - resultats dans MLflow : {1} (experience tp5-automl)" -f $chrono.Elapsed.TotalSeconds, $TrackingUri) -ForegroundColor Green
