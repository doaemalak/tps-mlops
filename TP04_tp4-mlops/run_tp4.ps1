<#
.SYNOPSIS
    Rejoue les demonstrations du TP 4 (DVC + suivi MLflow) sur le depot existant.

.DESCRIPTION
    Ne reecrit pas l'historique Git (les etiquettes v1, v2, v3 sont conservees) :
    1. demarre le serveur MLflow s'il ne repond pas (base mlflow.db du projet)
    2. dvc pull puis verifie que donnees et pipeline sont a jour (dvc status)
    3. retour arriere v1 / v2 : git checkout + dvc checkout, controle du facteur 1.3
    4. dvc repro sans changement : toutes les etapes doivent etre sautees (cache)
    5. trois experiences dvc exp run (aucun commit), tableau dvc exp show
    6. clone d'un collegue dans un dossier temporaire, dvc pull, empreintes MD5 comparees

.EXAMPLE
    .\run_tp4.ps1
    .\run_tp4.ps1 -MlflowServeur ..\tp-mlops\.venv\Scripts\mlflow.exe
#>
[CmdletBinding()]
param([string] $MlflowServeur = '')

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Venv = Join-Path $PSScriptRoot '.venv\Scripts'
if (-not $MlflowServeur) { $MlflowServeur = Join-Path $Venv 'mlflow.exe' }
$env:PATH = "$Venv;$env:PATH"                              # = Activate.ps1 (les etapes lancent 'python')
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'

$global:Etape = 0
function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Invoke-Native([scriptblock] $Commande) {         # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $sortie = & $Commande 2>&1 | ForEach-Object { "$_" } |
            Where-Object { $_ -notmatch 'Downloading artifacts|View (run|experiment)|Waiting up to|RemoteException|^\s*$|^>' }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    $sortie | ForEach-Object { Write-Host "  $_" }
    if ($code -ne 0) { throw "commande en echec (code $code)" }
    return ($sortie -join "`n")
}
function Assert([bool] $Condition, [string] $Message) {
    if (-not $Condition) { throw "ECHEC : $Message" }
    Write-Host "  -> $Message : OK" -ForegroundColor Green
}
function Test-Url([string] $Url) {
    try { (Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 2).StatusCode -eq 200 } catch { $false }
}

$chrono = [Diagnostics.Stopwatch]::StartNew()
if (git status --porcelain --untracked-files=no) { throw 'Le depot contient des modifications non commitees : les commiter ou les annuler avant.' }

# -----------------------------------------------------------------------------
Write-Step 'Serveur MLflow (port 5000, base mlflow.db du projet)'
if (Test-Url 'http://127.0.0.1:5000/health') { Write-Host '  serveur deja demarre' } else {
    $srv = Start-Process -FilePath $MlflowServeur -WindowStyle Hidden -PassThru `
        -ArgumentList @('server', '--host', '127.0.0.1', '--port', '5000', '--backend-store-uri',
                        'sqlite:///mlflow.db', '--default-artifact-root', './mlartifacts') `
        -RedirectStandardOutput 'mlflow-server.out.log' -RedirectStandardError 'mlflow-server.err.log'
    $limite = (Get-Date).AddSeconds(120)
    while (-not (Test-Url 'http://127.0.0.1:5000/health')) {
        if ($srv.HasExited -or (Get-Date) -gt $limite) { throw 'Le serveur MLflow ne demarre pas : voir mlflow-server.err.log' }
        Start-Sleep 2
    }
    Write-Host "  serveur demarre (PID $($srv.Id))"
}

# -----------------------------------------------------------------------------
Write-Step 'Donnees et pipeline a jour (dvc pull, dvc status)'
Invoke-Native { dvc pull } | Out-Null
$st = Invoke-Native { dvc status }
Assert ($st -match 'up to date') 'donnees et pipeline a jour'

# -----------------------------------------------------------------------------
Write-Step 'Retour arriere : v1 puis version courante (git checkout + dvc checkout)'
$branche = git rev-parse --abbrev-ref HEAD
try {
    git checkout -q v1 2>$null; Invoke-Native { dvc checkout } | Out-Null
    $m1 = [double]((Get-Content data/transactions.csv -TotalCount 2)[1].Split(',')[0])
    Write-Host "  v1 : premier montant = $m1"
} finally {
    git checkout -q $branche 2>$null; Invoke-Native { dvc checkout } | Out-Null
}
$m2 = [double]((Get-Content data/transactions.csv -TotalCount 2)[1].Split(',')[0])
Write-Host "  $branche : premier montant = $m2"
Assert ([math]::Round($m1 * 1.3, 2) -eq $m2) "montant v2 = montant v1 x 1.3 ($m1 x 1.3 = $m2)"

# -----------------------------------------------------------------------------
Write-Step 'dvc repro sans changement : tout doit venir du cache'
$r = Invoke-Native { dvc repro }
Assert ($r -match 'Data and pipelines are up to date' -and $r -notmatch 'Running stage') 'aucune etape rejouee'

# -----------------------------------------------------------------------------
Write-Step 'Experiences dvc exp run (chacune devient un run MLflow, aucun commit)'
$avant = git rev-list --count HEAD
foreach ($d in 8, 16) { Invoke-Native { dvc exp run -S "entrainement.max_depth=$d" } | Out-Null }
Invoke-Native { dvc exp run -S entrainement.n_estimators=600 -S entrainement.max_depth=20 } | Out-Null
$env:COLUMNS = '220'
Invoke-Native { dvc exp show --only-changed --drop Created --no-pager } | Out-Null
Assert ((git rev-list --count HEAD) -eq $avant) "aucun commit cree ($avant commits)"
git checkout -q -- . ; Invoke-Native { dvc checkout } | Out-Null    # workspace remis a l'etat commite

# -----------------------------------------------------------------------------
Write-Step 'Travail en equipe : clone, dvc pull, empreintes MD5'
$projet = (Get-Location).Path
$clone = Join-Path $env:TEMP ("collegue-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
git clone -q $projet $clone 2>$null
Push-Location $clone
try {
    Assert (-not (Test-Path data/transactions.csv)) 'le CSV est absent du clone (seul le pointeur .dvc est dans Git)'
    Invoke-Native { dvc pull } | Out-Null
    $h1 = (Get-FileHash data/transactions.csv -Algorithm MD5).Hash
    $h0 = (Get-FileHash (Join-Path $projet 'data/transactions.csv') -Algorithm MD5).Hash
    Write-Host "  md5 collegue : $h1"; Write-Host "  md5 projet   : $h0"
    Assert ($h1 -eq $h0) 'empreintes identiques'
    Assert ((Invoke-Native { dvc status }) -match 'up to date') 'pipeline a jour chez le collegue (rien a recalculer)'
} finally { Pop-Location; Remove-Item -Recurse -Force $clone -ErrorAction SilentlyContinue }   # clone temporaire

$chrono.Stop()
Write-Host ''
Write-Host ("TP4 termine en {0:N0} s - experiences visibles dans MLflow : http://127.0.0.1:5000 (experience tp4-dvc)" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
