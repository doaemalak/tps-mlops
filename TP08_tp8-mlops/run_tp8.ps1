<#
.SYNOPSIS
    Rejoue l'integralite du TP 8 (techniques XAI) et verifie chaque point de controle du cours.

.DESCRIPTION
    1. verifie les outils (.venv du TP, environnement Orange, Java 11), le serveur MLflow, et que Windows
       (Smart App Control) laisse charger numba et matplotlib dans les deux environnements
    2. donnees v1 du TP 4 (dvc pull, md5 cf9f6f86) et pipeline DVC : F1 0.8636
    3. partie A, etapes 1 a 10 : chaque script est execute, sa sortie ecrite dans reports\sorties\ et
       comparee aux valeurs du cours (P 0.8899, SHAP, LIME, contrefactuels, fuite, EBM, equite...)
    4. etape 11 : fiche modele et explications journalisees dans MLflow (experience tp8-explicabilite)
    5. etape 12 : workflow Orange Explain (vrais widgets, hors ecran) -> prediction 0.91, base 0.11
    6. etape 13 : H2O AutoML, contributions SHAP du meilleur modele a arbres (somme en log-cote = P)
    7. etape 14 : garde-fou Prefect : bon modele accepte, modele avec fuite refuse, question 8,
       garde-fou integre au flux reentrainement-fraude du TP 7
    Seuls les processus demarres par ce script (H2O, serveur Prefect) sont arretes a la fin.

.EXAMPLE
    .\run_tp8.ps1
    .\run_tp8.ps1 -SansPartieB          # partie A seulement (sans Orange, H2O ni Prefect)
#>
[CmdletBinding()]
param(
    [string] $TrackingUri = 'http://127.0.0.1:5000',
    [string] $PythonOrange = "$HOME\orange-env\Scripts\python.exe",
    [string] $Java = 'C:\Program Files\Java\jdk-11\bin\java.exe',
    [switch] $SansPartieB
)

$ErrorActionPreference = 'Stop'
Set-Location -Path $PSScriptRoot
$Py      = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Prefect = 'http://127.0.0.1:4200/api'
$UrlH2O  = 'http://127.0.0.1:54321'
$env:PATH = (Join-Path $PSScriptRoot '.venv\Scripts') + ';' + $env:PATH      # dvc, prefect, python du .venv
$env:PREFECT_API_URL = $Prefect
$env:PYTHONWARNINGS = 'ignore'; $env:MLFLOW_DISABLE_AGENT_HINT = '1'; $env:PYTHONIOENCODING = 'utf-8'
$global:Etape = 0
$Demarres = @{}                                                  # nom -> processus lance par ce script
New-Item -ItemType Directory -Force reports\sorties | Out-Null

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Write-Ok([string] $Texte)  { Write-Host "  OK  $Texte" -ForegroundColor Green }
function Assert-Vrai([bool] $Condition, [string] $Message) { if (-not $Condition) { throw "verification en echec : $Message" } ; Write-Ok $Message }
function Assert-Sortie([string] $Texte, [string] $Motif, [string] $Message) {     # valeur du cours dans la sortie
    Assert-Vrai ([regex]::IsMatch($Texte, $Motif, 'Multiline')) $Message
}
function Invoke-Script([string] $Exe, [string[]] $Arguments, [string] $Nom, [string] $Garder = '^$', [switch] $AvecErreurs) {
    # sortie standard -> reports\sorties\<Nom>.txt ; journaux Prefect (stderr) ajoutes avec -AvecErreurs
    $out = "reports\sorties\$Nom.txt"; $err = Join-Path $env:TEMP "tp8_$Nom.err"
    $p = Start-Process -FilePath $Exe -ArgumentList $Arguments -NoNewWindow -Wait -PassThru `
        -WorkingDirectory $PSScriptRoot -RedirectStandardOutput $out -RedirectStandardError $err
    $global:DernierCode = $p.ExitCode
    $lignes = @(Get-Content $out -Encoding UTF8)
    if ($AvecErreurs) { $lignes += @(Get-Content $err -Encoding UTF8); [IO.File]::WriteAllLines((Join-Path $PSScriptRoot $out), [string[]]$lignes) }
    $lignes | Where-Object { $_ -match $Garder } | ForEach-Object { Write-Host "  $($_.Substring(0, [Math]::Min(150, $_.Length)))" }
    $lignes -join "`n"
}
function Test-Port([int] $Port) { [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) }
function Stop-Arbre([int] $Id) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$Id" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Arbre $_.ProcessId }
    Stop-Process -Id $Id -Force -ErrorAction SilentlyContinue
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
function Test-Dll([string] $Python, [string] $Nom) {             # Smart App Control peut bloquer une DLL
    $code = "from numba import njit; from matplotlib import _path; print(njit(lambda x: x + 1)(1))"
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'     # stderr natif sans 'Stop' (PS 5.1)
    try { $r = @(& $Python -c $code 2>&1 | ForEach-Object { "$_" }) } finally { $ErrorActionPreference = $prev }
    if ($r[-1].Trim() -ne '2') {
        throw "$Nom : une bibliotheque est bloquee par Windows (Smart App Control). Installer numba==0.67.0 et matplotlib==3.11.1 (voir requirements.txt) : $(@($r)[-1])"
    }
    Write-Ok "$Nom : numba et matplotlib se chargent (non bloques par Smart App Control)"
}
$chrono = [Diagnostics.Stopwatch]::StartNew()

try {
    # -------------------------------------------------------------------------
    Write-Step 'Outils, serveur MLflow et bibliotheques'
    $verif = @($Py); if (-not $SansPartieB) { $verif += $PythonOrange, $Java }
    foreach ($p in $verif) { if (-not (Test-Path $p)) { throw "Introuvable : $p" } }
    $ErrorActionPreference = 'Continue'
    $v = & $Py -c "import shap, lime, interpret, fairlearn, h2o, sklearn, numba; print('shap', shap.__version__, '| interpret', interpret.__version__, '| fairlearn', fairlearn.__version__, '| h2o', h2o.__version__, '| sklearn', sklearn.__version__, '| numba', numba.__version__)" 2>$null
    $ErrorActionPreference = 'Stop'; Write-Host "  $v"
    Test-Dll $Py '.venv du TP'
    if (-not $SansPartieB) { Test-Dll $PythonOrange 'environnement Orange' }
    try { $null = Invoke-RestMethod "$TrackingUri/health" -TimeoutSec 5 } catch { throw "Serveur MLflow absent sur $TrackingUri : le demarrer (TP 4)" }
    Write-Ok "serveur MLflow joignable : $TrackingUri"

    Write-Step 'Donnees v1 du TP 4 et pipeline DVC (modele du TP 3 : 300 arbres, profondeur 12)'
    $Dvc = Join-Path $PSScriptRoot '.venv\Scripts\dvc.exe'
    $null = Invoke-Script $Dvc @('pull') 'dvc_pull'
    $md5 = (Get-FileHash data\transactions.csv -Algorithm MD5).Hash.ToLower()
    Assert-Vrai ($md5 -eq 'cf9f6f86c141e7df32c61715c493483f') "data/transactions.csv = version v1 (md5 $($md5.Substring(0, 8)))"
    $null = Invoke-Script $Dvc @('repro') 'dvc_repro' -AvecErreurs
    Assert-Vrai ($global:DernierCode -eq 0) 'dvc repro sans erreur'
    $f1 = (Get-Content reports\metrics.json -Raw | ConvertFrom-Json).f1
    Assert-Vrai ($f1 -eq 0.8636) "pipeline a jour : F1 $f1"

    # -------------------------------------------------------------------------
    Write-Step 'Partie A, etapes 1 a 4 : importance, PDP/ICE, SHAP local et global'
    $s = Invoke-Script $Py 'src\xai_importance.py' 'xai_importance' 'P\(fraude\)'
    Assert-Sortie $s 'P\(fraude\) Mme Benali : 0\.8899' 'etape 1 : P(fraude) 0.8899'
    Assert-Sortie $s '^montant\s+0\.480\s+0\.591' 'etape 1 : montant en tete (MDI 0.480, permutation 0.591)'
    $s = Invoke-Script $Py 'src\xai_pdp.py' 'xai_pdp'
    Assert-Sortie $s 'montant\s+PDP de 0\.004 a 0\.447' 'etape 2 : PDP du montant de 0.004 a 0.447 (reports/pdp_ice.png)'
    $s = Invoke-Script $Py 'src\xai_local.py' 'xai_local'
    Assert-Sortie $s 'moyenne du modele : 0\.1153' 'etape 3 : valeur de base SHAP 0.1153'
    Assert-Sortie $s '^nuit\s+\+0\.3677\s*$' 'etape 3 : nuit +0.3677, premiere cause'
    Assert-Sortie $s 'somme\s+: 0\.8899[\s\S]*prediction\s+: 0\.8899' 'etape 3 : efficacite, base + contributions = prediction (0.8899)'
    $s = Invoke-Script $Py 'src\xai_global.py' 'xai_global'
    Assert-Sortie $s '^montant\s+0\.1155' 'etape 4 : SHAP global, montant 0.1155 en tete (3 graphiques)'

    Write-Step 'Partie A, etapes 5 a 7 : LIME, contrefactuels, fuite de donnees'
    $s = Invoke-Script $Py 'src\xai_lime.py' 'xai_lime'
    Assert-Sortie $s "montant > 1007\.36" "etape 5 : regle LIME 'montant > 1007.36'"
    Assert-Sortie $s '^graine 1\s+\+0\.499\s+\+0\.245\s+\+0\.060' 'etape 5 : 500 voisins, anciennete +0.060 (graine 1) contre -0.007 (graine 0)'
    $s = Invoke-Script $Py 'src\contrefactuel.py' 'contrefactuel'
    Assert-Sortie $s 'de jour\s+: P = 0\.098' 'etape 6 : le meme paiement de jour -> P 0.098'
    Assert-Sortie $s 'montant <= 530 MAD[\s\S]*anciennete >= 92 mois' 'etape 6 : montant <= 530 MAD, anciennete >= 92 mois'
    $s = Invoke-Script $Py 'src\fuite.py' 'fuite'
    Assert-Sortie $s 'F1 avec la colonne : 0\.9323' 'etape 7 : F1 0.9323 avec la colonne statut_enquete'
    Assert-Sortie $s '^statut_enquete\s+0\.754' 'etape 7 : la permutation denonce statut_enquete (0.754)'

    Write-Step 'Partie A, etapes 8 a 10 : modeles lisibles, EBM et monotonie, equite'
    $s = Invoke-Script $Py 'src\lisibles.py' 'lisibles'
    Assert-Sortie $s 'log\(montant\) F1 = 0\.8593' 'etape 8 : logistique + log(montant) F1 0.8593'
    Assert-Sortie $s 'feuille 13 \| P = 0\.983' 'etape 8 : arbre profondeur 3, Mme Benali feuille 13, P 0.983'
    $s = Invoke-Script $Py 'src\ebm_monotonie.py' 'ebm_monotonie'
    Assert-Sortie $s 'EBM\s+F1 = 0\.8538' 'etape 9 : EBM F1 0.8538'
    Assert-Sortie $s '-> P = 0\.984' 'etape 9 : explication exacte de l EBM -> P 0.984'
    Assert-Sortie $s 'avec contrainte\s+F1 = 0\.8527' 'etape 9 : boosting monotone F1 0.8527 (reports/monotonie.png)'
    Assert-Sortie $s 'prof\. 3 : accord 92\.1%, accord sur les fraudes de la foret 56\.9%' 'etape 9 : substitut prof. 3, 92.1 % mais 56.9 % sur les fraudes'
    $s = Invoke-Script $Py 'src\equite.py' 'equite'
    Assert-Sortie $s '^A\s+0\.0783\s+0\.0108' 'etape 10 : groupe A, fausses alertes 1.08 %'
    Assert-Sortie $s '^B\s+0\.1506\s+0\.0213' 'etape 10 : groupe B, fausses alertes 2.13 % (deux fois plus)'

    Write-Step 'Etape 11 : fiche modele et explications dans MLflow'
    Assert-Vrai (-not (Select-String -Path MODEL_CARD.md -Pattern 'A COMPLETER' -Quiet)) 'MODEL_CARD.md : rubrique Limites connues completee'
    $s = Invoke-Script $Py 'src\journaliser.py' 'journaliser' 'journalisees'
    $exp = (Invoke-RestMethod "$TrackingUri/api/2.0/mlflow/experiments/get-by-name?experiment_name=tp8-explicabilite").experiment
    $corps = @{ experiment_ids = @($exp.experiment_id); filter = "tags.mlflow.runName = 'xai-foret-v1'"; order_by = @('attributes.start_time DESC'); max_results = 1 } | ConvertTo-Json
    $run = (Invoke-RestMethod -Method Post "$TrackingUri/api/2.0/mlflow/runs/search" -ContentType 'application/json' -Body $corps).runs[0]
    $art = Invoke-RestMethod "$TrackingUri/api/2.0/mlflow/artifacts/list?run_id=$($run.info.run_id)&path=explications"
    $racine = Invoke-RestMethod "$TrackingUri/api/2.0/mlflow/artifacts/list?run_id=$($run.info.run_id)"
    $ecart = ($run.data.metrics | Where-Object { $_.key -eq 'ecart_fausses_alertes' }).value
    Assert-Vrai (@($art.files).Count -eq 5 -and ($racine.files.path -contains 'MODEL_CARD.md')) "run xai-foret-v1 : explications/ ($(@($art.files).Count) images) + MODEL_CARD.md, ecart_fausses_alertes $ecart"

    if (-not $SansPartieB) {
        # ---------------------------------------------------------------------
        Write-Step 'Etape 12 : Orange Explain (vrais widgets, hors ecran)'
        $s = Invoke-Script $PythonOrange @('src\orange_xai.py', 'captures') 'orange_xai' '^Feature Importance|^Explain Prediction|^\s+(montant|nuit|anciennete|freq_24h)|\.ows'
        $o = Get-Content reports\orange_xai.json -Raw | ConvertFrom-Json
        Assert-Vrai ([math]::Abs($o.benali.prediction - 0.91) -lt 0.01 -and [math]::Abs($o.benali.base - 0.11) -lt 0.01) "Explain Prediction : prediction $($o.benali.prediction), valeur de base $($o.benali.base) (cours : 0,91 et 0,11)"
        Assert-Vrai ((@($o.feature_importance_auc.PSObject.Properties.Name)[0]) -eq 'montant') 'Feature Importance (baisse d AUC) : montant en tete'
        Assert-Vrai (Test-Path workflows\explication-tp8.ows) 'workflow enregistre : workflows/explication-tp8.ows'

        Write-Step 'Etape 13 : H2O AutoML et contributions SHAP'
        if (Test-Port 54321) { Write-Host "  H2O tourne deja sur $UrlH2O : il est reutilise" }
        else {
            $jar = Join-Path $PSScriptRoot '.venv\Lib\site-packages\h2o\backend\bin\h2o.jar'
            Start-Fond 'h2o' $Java @('-jar', "`"$jar`"", '-ip', '127.0.0.1', '-web_ip', '127.0.0.1', '-port', '54321')
            Wait-Url "$UrlH2O/3/Cloud" 'h2o'
        }
        $s = Invoke-Script $Py 'src\h2o_xai.py' 'h2o_xai' 'XGBoost|modele explique|Mme Benali|P\(fraude\)'
        $m = [regex]::Match($s, "Mme Benali \(log-cote\) : \{'montant': ([-\d.]+), 'anciennete': ([-\d.]+), 'freq_24h': ([-\d.]+), 'nuit': ([-\d.]+), 'BiasTerm': ([-\d.]+)\}")
        $p1 = [double]([regex]::Match($s, 'P\(fraude\) = ([\d.]+)').Groups[1].Value)
        $z = 0.0; foreach ($i in 1..5) { $z += [double]$m.Groups[$i].Value }
        $sig = 1 / (1 + [math]::Exp(-$z))
        Assert-Vrai ($m.Success -and [math]::Abs($sig - $p1) -lt 0.002) ("log-cote : somme {0:N3} -> 1/(1+e^-z) = {1:N3} = P(fraude) {2}" -f $z, $sig, $p1)
        Assert-Vrai (Test-Path reports\h2o_shap.png) 'graphique SHAP depuis les contributions H2O : reports/h2o_shap.png'

        Write-Step 'Etape 14 : garde-fou d explicabilite dans Prefect'
        if (Test-Port 4200) { Write-Host '  serveur Prefect deja en marche : reutilise' }
        else { Start-Fond 'prefect-serveur' (Join-Path $PSScriptRoot '.venv\Scripts\prefect.exe') @('server', 'start', '--host', '127.0.0.1', '--port', '4200') }
        Wait-Url "$Prefect/health" 'prefect-serveur'
        $s = Invoke-Script $Py 'src\flow_xai.py' 'flow_xai_bon' 'explications plausibles' -AvecErreurs
        Assert-Vrai ($global:DernierCode -eq 0 -and $s -match 'montant en tete \(44%\)') 'modele du TP 3 accepte : montant en tete (44 %)'
        $s = Invoke-Script $Py @('src\flow_xai.py', 'models\model_fuite.pkl', 'data\transactions_fuite.csv') 'flow_xai_fuite' 'ERROR.*controler.*failed' -AvecErreurs
        Assert-Vrai ($global:DernierCode -ne 0 -and $s -match "variables non autorisees : \['statut_enquete'\]") 'modele avec fuite refuse : statut_enquete non autorisee'
        $null = Invoke-Script $Py 'src\fuite_renommee.py' 'fuite_renommee'
        $s = Invoke-Script $Py @('src\q8_garde_fou2.py', 'liste-elargie') 'q8_liste-elargie' 'ERROR.*controler.*failed' -AvecErreurs
        Assert-Vrai ($global:DernierCode -ne 0 -and $s -match 'montant_verifie represente 64% de l importance') 'question 8 : nom anodin autorise -> garde-fou 2 (64 % > 60 %)'
        $s = Invoke-Script $Py 'flow_mlops.py' 'flow_mlops_xai' 'explications plausibles|NOTIFICATION|Flow run .* Finished' -AvecErreurs
        Assert-Vrai ($global:DernierCode -eq 0 -and $s -match 'explications plausibles') 'flux reentrainement-fraude : valider -> controler les explications -> notifier'
    }
}
finally {
    foreach ($n in @($Demarres.Keys)) { Stop-Arbre $Demarres[$n].Id; Write-Host "  $n arrete" }
}

$chrono.Stop()
Write-Host ''
Write-Host ("TP8 termine en {0:N0} s - MLflow : $TrackingUri (experience tp8-explicabilite) | sorties : reports\sorties\" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
