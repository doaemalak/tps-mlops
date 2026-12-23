<#
.SYNOPSIS
    Rejoue l'integralite du TP 3 (modeles et artefacts dans MLflow) en une seule commande.

.DESCRIPTION
    1. Verifie l'environnement (python, dvc, git) et le serveur MLflow
    2. Genere les donnees, les versionne avec DVC et les pousse vers le remote
    3. Lance 3 entrainements complets (parametres, metriques, tags, artefacts, modele signe)
    4. Enregistre les 3 meilleures executions dans le registre 'fraude'
    5. Pose les alias staging / production et documente la version de production
    6. Demontre le retour arriere (deplacement d'alias, aucun code modifie)
    7. Sert le modele promu en HTTP et teste une requete valide et des requetes invalides

.EXAMPLE
    .\run_tp3.ps1
    .\run_tp3.ps1 -Python ..\tp2-mlops\.venv\Scripts\python.exe   # autre environnement Python
#>
[CmdletBinding()]
param(
    [string] $Python      = '',          # defaut : .venv\Scripts\python.exe du projet
    [string] $Dvc         = '',          # defaut : .venv\Scripts\dvc.exe du projet
    [string] $TrackingUri = 'http://127.0.0.1:5000',
    [int]    $Port        = 8000,
    [string[]] $Grid      = @('200 8', '300 12', '500 16')
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
# PowerShell 5.1 : $PSScriptRoot est vide dans les valeurs par defaut de param()
if (-not $Python) { $Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }
if (-not $Dvc)    { $Dvc    = Join-Path $PSScriptRoot '.venv\Scripts\dvc.exe' }
$Python = (Resolve-Path $Python).Path
$env:PATH                      = "$(Split-Path $Python);$env:PATH"
$env:PYTHONWARNINGS            = 'ignore'
$env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:MLFLOW_TRACKING_URI       = $TrackingUri
$Service = "http://127.0.0.1:$Port"

$global:StepNo = 0
function Write-Step([string] $Title) {
    $global:StepNo++
    Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:StepNo, $Title) -ForegroundColor Cyan
}

# Commande native : renvoie le code retour ; stderr ne declenche pas 'Stop' (PowerShell 5.1)
function Invoke-Native([scriptblock] $Command) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Command 2>&1 | ForEach-Object { "$_" } |
            Where-Object { $_ -notmatch '^(Traceback|\s+File |\s+\^|\s+raise |\s+return )|Waiting up to|View (run|experiment)|^System\.Management|^\s*$' } |
            ForEach-Object { Write-Host "  $_" }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previous }
    return $code
}

function Assert-Code([int] $Code, [int] $Expected, [string] $What) {
    if ($Code -ne $Expected) { throw "$What : code retour $Code (attendu $Expected)." }
}

function Test-Url([string] $Url) {
    try   { (Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 2).StatusCode -eq 200 }
    catch { $false }
}

# POST JSON vers le service ; renvoie le code HTTP et le corps de la reponse
function Invoke-Prediction([string] $Json) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$Service/invocations" `
                               -ContentType 'application/json' -Body $Json
        return @{ Code = [int] $r.StatusCode; Body = $r.Content }
    } catch [System.Net.WebException] {
        # PowerShell 5.1 : le corps de la reponse d'erreur est dans ErrorDetails
        return @{ Code = [int] $_.Exception.Response.StatusCode; Body = $_.ErrorDetails.Message }
    }
}

$chrono = [System.Diagnostics.Stopwatch]::StartNew()

# -----------------------------------------------------------------------------
Write-Step 'Environnement et serveur de suivi'
$code = Invoke-Native { & $Python -c "import pandas, sklearn, mlflow, yaml; print('python OK : mlflow', mlflow.__version__, '| scikit-learn', sklearn.__version__)" }
if ($code -ne 0) {
    throw "Imports Python impossibles avec $Python (sur ce poste, Smart App Control peut bloquer une DLL : relancer avec -Python vers un autre venv)."
}
Assert-Code (Invoke-Native { & $Dvc --version }) 0 'dvc --version'
if (-not (Test-Url "$TrackingUri/health")) { throw "Serveur MLflow injoignable sur $TrackingUri (le demarrer comme au TP 1)." }
Write-Host "  serveur MLflow : OK ($TrackingUri)"
$occupant = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($occupant) {                                  # n'importe quel processus, pas seulement un service MLflow
    $nom = (Get-Process -Id $occupant.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    throw "Le port $Port est deja utilise (processus $nom, PID $($occupant.OwningProcess)) : choisir un autre port avec -Port."
}

# -----------------------------------------------------------------------------
Write-Step 'Donnees : generation, versionnement DVC et envoi vers le remote'
Assert-Code (Invoke-Native { & $Python donnees.py }) 0 'donnees.py'
Assert-Code (Invoke-Native { & $Dvc add -q data/transactions.csv }) 0 'dvc add'
Assert-Code (Invoke-Native { & $Dvc push -q }) 0 'dvc push'
Get-Content data/transactions.csv.dvc | Select-String '^- md5:' | ForEach-Object { Write-Host "  pointeur DVC :$($_.Line.TrimStart('-'))" }

# -----------------------------------------------------------------------------
Write-Step "Entrainements complets ($($Grid.Count) executions, experimentation tp3-registre)"
foreach ($p in $Grid) {
    $a = $p -split ' '
    Write-Host ("  rf-{0}-{1} :" -f $a[0], $a[1]) -NoNewline
    Assert-Code (Invoke-Native { & $Python src/train_complet.py $a[0] $a[1] }) 0 "train_complet.py $p"
}

# -----------------------------------------------------------------------------
Write-Step "Registre : les $($Grid.Count) meilleures executions de cette serie deviennent des versions de 'fraude'"
$enregistrer = @'
import sys, json, mlflow
exp = mlflow.get_experiment_by_name('tp3-registre')
# executions terminees de cette serie uniquement (une execution en echec peut avoir un F1)
runs = mlflow.search_runs([exp.experiment_id], filter_string="attributes.status = 'FINISHED'",
                          order_by=['attributes.start_time DESC'], max_results=int(sys.argv[1]))
runs = runs.sort_values('metrics.f1', ascending=False)
versions = []
for _, r in runs.iterrows():
    mv = mlflow.register_model(f"runs:/{r.run_id}/model", 'fraude')
    versions.append(mv.version)
    print(f"version {mv.version} - {r['tags.mlflow.runName']} - F1 {r['metrics.f1']:.4f}")
json.dump(versions, open('reports/versions.json', 'w'))
'@
Assert-Code (Invoke-Native { $enregistrer | & $Python - $Grid.Count }) 0 'enregistrement'
$versions = Get-Content reports/versions.json | ConvertFrom-Json
$best = [string] $versions[0]; $second = [string] $versions[1]

# -----------------------------------------------------------------------------
Write-Step "Alias : production -> v$best (meilleur F1), staging -> v$second"
$aliases = @'
import sys
from mlflow import MlflowClient
c = MlflowClient(); best, second = sys.argv[1:3]
c.set_registered_model_alias('fraude', 'staging', second)
c.set_registered_model_alias('fraude', 'production', best)
c.update_model_version('fraude', best, description='meilleur F1 de la serie, promue par run_tp3.ps1')
for a in ['staging', 'production']:
    print(a, '->  version', c.get_model_version_by_alias('fraude', a).version)
'@
Assert-Code (Invoke-Native { $aliases | & $Python - $best $second }) 0 'alias'

# -----------------------------------------------------------------------------
Write-Step "Retour arriere : v$second promue puis production rendue a v$best"
Assert-Code (Invoke-Native { & $Python src/retour_arriere.py $second $best }) 0 'retour_arriere.py'

# -----------------------------------------------------------------------------
Write-Step "Service HTTP du modele promu ($Service)"
$proc = Start-Process -FilePath $Python -ArgumentList @('src/servir.py', 'models:/fraude@production', $Port) `
                      -WindowStyle Hidden -PassThru `
                      -RedirectStandardOutput 'reports/servir.out.log' -RedirectStandardError 'reports/servir.err.log'
try {
    $deadline = (Get-Date).AddSeconds(120)
    while (-not (Test-Url "$Service/ping")) {
        if ($proc.HasExited)          { throw 'Le service s''est arrete : voir reports/servir.err.log' }
        if ((Get-Date) -gt $deadline) { throw 'Le service ne repond pas apres 120 s.' }
        Start-Sleep -Seconds 2
    }
    Get-Content reports/servir.out.log | Select-String '^service' | ForEach-Object { Write-Host "  $($_.Line)" }

    $tests = @(
        @{ Titre = 'requete valide';               Attendu = 200; Json = '{"dataframe_records": [{"montant": 8500, "anciennete": 3, "freq_24h": 9, "nuit": 1}]}' },
        @{ Titre = 'colonne nuit absente';         Attendu = 400; Json = '{"dataframe_records": [{"montant": 8500, "anciennete": 3, "freq_24h": 9}]}' },
        @{ Titre = 'colonne mal nommee';           Attendu = 400; Json = '{"dataframe_records": [{"montant": 8500, "age_compte": 3, "freq_24h": 9, "nuit": 1}]}' },
        @{ Titre = 'montant non numerique';        Attendu = 400; Json = '{"dataframe_records": [{"montant": "beaucoup", "anciennete": 3, "freq_24h": 9, "nuit": 1}]}' }
    )
    foreach ($t in $tests) {
        $r = Invoke-Prediction $t.Json
        $msg = $r.Body
        if ($r.Code -ne 200) {                     # extrait la cause utile du message d'erreur MLflow
            $err = ($r.Body | ConvertFrom-Json).message
            $msg = ([regex]::Match($err, "Model is missing inputs \[[^\]]*\](\. Note that there were extra inputs: \[[^\]]*\])?|Failed to convert column \w+ to type '\w+'")).Value
        }
        Write-Host ("  {0,-24} HTTP {1} (attendu {2}) {3}" -f $t.Titre, $r.Code, $t.Attendu, $msg)
        if ($r.Code -ne $t.Attendu) { throw "$($t.Titre) : HTTP $($r.Code) au lieu de $($t.Attendu)." }
    }
} finally {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue      # le service est toujours arrete
}

# -----------------------------------------------------------------------------
$chrono.Stop()
Write-Host ''
Write-Host ("TP3 termine en {0:N0} s - consultez {1}" -f $chrono.Elapsed.TotalSeconds, $TrackingUri) -ForegroundColor Green
