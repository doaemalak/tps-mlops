<#
.SYNOPSIS
    Rejoue le projet Medicaments de bout en bout (phases A a D) et verifie les points de controle.

.DESCRIPTION
    A. verifie le fichier brut (taille, MD5) et les versions, lance l'exploration
    B. compare les algorithmes (un run par algorithme dans medicaments-exploration)
    C. pipeline accepte (version 1), pipeline refuse (algorithme faible, code de sortie 1),
       puis mlflow run -P choix_algorithme=arbre_decision (version plus simple, "succeeded")
    D. alias, promotion et retour arriere, service HTTP du modele production,
       requete valide (attendu {"predictions": [1, 0]}) et requetes invalides (HTTP 400)

.EXAMPLE
    .\run_projet.ps1
    .\run_projet.ps1 -Port 8001 -Defis
    .\run_projet.ps1 -MlflowServeur ..\tp-mlops\.venv\Scripts\mlflow.exe   # autre installation pour le serveur
#>
[CmdletBinding()]
param(
    [int]    $Port          = 8000,
    [string] $MlflowServeur = '',        # defaut : .venv\Scripts\mlflow.exe du projet
    [string] $AlgoSimple    = 'arbre_decision',
    [string] $AlgoFaible    = 'regression_logistique',
    [switch] $Defis
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Venv = Join-Path $PSScriptRoot '.venv\Scripts'
$Py = Join-Path $Venv 'python.exe'; $Mlflow = Join-Path $Venv 'mlflow.exe'
if (-not $MlflowServeur) { $MlflowServeur = $Mlflow }
$env:PATH = "$Venv;$env:PATH"                              # = Activate.ps1 (mlflow run, models serve)
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'
$env:MLFLOW_TRACKING_URI = 'http://127.0.0.1:5000'         # lu par mlflow run et mlflow models serve
$Service = "http://127.0.0.1:$Port"

$global:Etape = 0
function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Invoke-Native([scriptblock] $Commande) {         # stderr de Python ne declenche pas 'Stop'
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        & $Commande 2>&1 | ForEach-Object { "$_" } |
            Where-Object { $_ -notmatch '^(Traceback|\s+File |\s+\^|\s+raise |\s+return )|View (run|experiment)|Waiting up to|Created directory|^System\.Management|^\s*$' } |
            ForEach-Object { Write-Host "  $_" }
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    return $code
}
function Assert-Code([int] $Code, [int] $Attendu, [string] $Quoi) {
    if ($Code -ne $Attendu) { throw "$Quoi : code de sortie $Code (attendu $Attendu)." }
    Write-Host "  -> code de sortie $Code (attendu $Attendu) : OK" -ForegroundColor Green
}
function Test-Url([string] $Url) {
    try { (Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 2).StatusCode -eq 200 } catch { $false }
}
function Invoke-Prediction([string] $Fichier) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$Service/invocations" `
                               -ContentType 'application/json' -InFile $Fichier
        return @{ Code = [int] $r.StatusCode; Corps = $r.Content }
    } catch [System.Net.WebException] {                     # PowerShell 5.1 : corps dans ErrorDetails
        return @{ Code = [int] $_.Exception.Response.StatusCode; Corps = $_.ErrorDetails.Message }
    }
}
$chrono = [Diagnostics.Stopwatch]::StartNew()

# ---------------------------------------------------------------------------- A
Write-Step 'Phase A : fichier brut, versions, exploration'
$brut = Get-Item 'data/brut/ref-des-medicaments-cnops-2014.xlsx'
$md5 = (Get-FileHash $brut.FullName -Algorithm MD5).Hash.ToLower()
Write-Host "  $($brut.Name) : $($brut.Length) octets, md5 $md5"
if ($brut.Length -ne 530243 -or $md5 -ne '68a57c72d5eeb4c5256fba3322393d32') { throw 'Fichier brut non conforme.' }
Assert-Code (Invoke-Native { & $Py -c "import platform, mlflow, sklearn, pandas, openpyxl; print('Python', platform.python_version(), '| MLflow', mlflow.__version__, '| scikit-learn', sklearn.__version__, '| pandas', pandas.__version__, '| openpyxl', openpyxl.__version__)" }) 0 'versions'
Assert-Code (Invoke-Native { & $Py src/explorer.py }) 0 'explorer.py'

# ------------------------------------------------------------------- serveur
Write-Step 'Serveur de suivi MLflow (port 5000, SQLite)'
if (Test-Url "$env:MLFLOW_TRACKING_URI/health") { Write-Host '  serveur deja demarre' } else {
    $srv = Start-Process -FilePath $MlflowServeur -WindowStyle Hidden -PassThru `
        -ArgumentList @('server', '--host', '127.0.0.1', '--port', '5000', '--backend-store-uri',
                        'sqlite:///mlflow.db', '--default-artifact-root', './mlartifacts') `
        -RedirectStandardOutput 'mlflow-server.out.log' -RedirectStandardError 'mlflow-server.err.log'
    $limite = (Get-Date).AddSeconds(120)
    while (-not (Test-Url "$env:MLFLOW_TRACKING_URI/health")) {
        if ($srv.HasExited) { throw 'Le serveur MLflow s''est arrete : voir mlflow-server.err.log' }
        if ((Get-Date) -gt $limite) { throw 'Le serveur MLflow ne repond pas.' }
        Start-Sleep 2
    }
    Write-Host "  serveur demarre (PID $($srv.Id))"
}
$occupant = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($occupant) {
    throw "Le port $Port est deja utilise (PID $($occupant.OwningProcess), $((Get-Process -Id $occupant.OwningProcess).ProcessName)) : choisir -Port."
}

# ---------------------------------------------------------------------------- B
Write-Step 'Phase B : comparaison des algorithmes (medicaments-exploration)'
Assert-Code (Invoke-Native { & $Py src/comparer.py }) 0 'comparer.py'

# ---------------------------------------------------------------------------- C
Write-Step 'Phase C : pipeline accepte (algorithme de params.yaml)'
Assert-Code (Invoke-Native { & $Py pipeline.py }) 0 'pipeline accepte'

Write-Step "Phase C : pipeline refuse (params.yaml -> $AlgoFaible)"
Copy-Item params.yaml params.yaml.bak -Force
try {
    (Get-Content params.yaml) -replace '^(\s*algorithme:\s*)\S+', "`${1}$AlgoFaible" | Set-Content -Encoding ascii params.yaml
    Get-Content params.yaml | Select-String '^\s*algorithme:' | ForEach-Object { Write-Host "  params.yaml :$($_.Line)" }
    Assert-Code (Invoke-Native { & $Py pipeline.py }) 1 'pipeline refuse'
} finally { Move-Item params.yaml.bak params.yaml -Force }          # params.yaml toujours restaure

Write-Step "Phase C : mlflow run -P choix_algorithme=$AlgoSimple (version plus simple)"
Assert-Code (Invoke-Native { & $Mlflow run . --env-manager local --experiment-name medicaments-pipeline -P "choix_algorithme=$AlgoSimple" }) 0 'mlflow run'

# ---------------------------------------------------------------------------- D
Write-Step 'Phase D : signature du modele enregistre'
$sig = @'
import mlflow, yaml
from mlflow.models import get_model_info
nom = yaml.safe_load(open('params.yaml'))['mlflow']['modele_enregistre']
info = get_model_info(f'models:/{nom}/1')
print('entrees :', ', '.join(f'{c.name}:{c.type}' for c in info.signature.inputs.inputs))
print('sortie  :', ', '.join(str(c.type) for c in info.signature.outputs.inputs))
'@
Assert-Code (Invoke-Native { $sig | & $Py - }) 0 'signature'

Write-Step 'Phase D : registre, alias, promotion et retour arriere'
Assert-Code (Invoke-Native { & $Py src/exemples.py }) 0 'exemples.py'
Assert-Code (Invoke-Native { & $Py src/registre.py }) 0 'registre.py'

Write-Step "Phase D : service HTTP du modele production ($Service)"
$svc = Start-Process -FilePath $Mlflow -WindowStyle Hidden -PassThru `
    -ArgumentList @('models', 'serve', '-m', 'models:/medicament-generique@production', '-p', $Port, '--env-manager', 'local') `
    -RedirectStandardOutput 'reports/serve.out.log' -RedirectStandardError 'reports/serve.err.log'
try {
    $limite = (Get-Date).AddSeconds(120)
    while (-not (Test-Url "$Service/ping")) {
        if ($svc.HasExited) { throw 'Le service s''est arrete : voir reports/serve.err.log' }
        if ((Get-Date) -gt $limite) { throw 'Le service ne repond pas.' }
        Start-Sleep 2
    }
    $tests = @(@{ Titre = 'requete valide (MYNAZOL, EPREX)'; Fichier = 'reports/requete_valide.json'; Attendu = 200 },
               @{ Titre = 'variable nb_noms_dci absente';   Fichier = 'reports/requete_invalide.json'; Attendu = 400 },
               @{ Titre = 'prix envoye en texte';           Fichier = 'reports/requete_type_invalide.json'; Attendu = 400 })
    foreach ($t in $tests) {
        $r = Invoke-Prediction $t.Fichier
        $msg = $r.Corps
        if ($r.Code -ne 200) {
            $msg = ([regex]::Match(($r.Corps | ConvertFrom-Json).message,
                    "Model is missing inputs \[[^\]]*\]|Failed to convert column \w+ to type '\w+'")).Value
        }
        Write-Host ("  {0,-34} HTTP {1} (attendu {2}) {3}" -f $t.Titre, $r.Code, $t.Attendu, $msg)
        if ($r.Code -ne $t.Attendu) { throw "$($t.Titre) : HTTP $($r.Code)" }
    }
    $valide = (Invoke-Prediction 'reports/requete_valide.json').Corps
    if ($valide -notmatch '"predictions":\s*\[1,\s*0\]') { throw "reponse inattendue : $valide" }
} finally {
    # mlflow models serve lance uvicorn dans un processus enfant : on arrete l'arbre entier
    Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'scoring_server' -and $_.CommandLine -match "--port $Port" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Stop-Process -Id $svc.Id -Force -ErrorAction SilentlyContinue
}

# ----------------------------------------------------------------------- defis
if ($Defis) {
    Write-Step 'Defis bonus : decoupage par molecule, doublons, variable tiree de FORME'
    Assert-Code (Invoke-Native { & $Py src/defis.py }) 0 'defis.py'
}

$chrono.Stop()
Write-Host ''
Write-Host ("Projet termine en {0:N0} s - consultez http://127.0.0.1:5000" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
