<#
.SYNOPSIS
    Rejoue l'integralite du TP 9 (Docker, puis Kubernetes avec kind) et en verifie chaque resultat.

.DESCRIPTION
    1. verifie les outils, le moteur Docker et le modele (md5 identique au TP 8, entraine sur les donnees v1)
    2. etape 1 : premiers conteneurs (Python 3.12 dans le conteneur, conteneur arrete visible puis supprime)
    3. etapes 6 a 8 : image fraude-api:1.0, conteneur, 0.8899, 422 sans "nuit", scikit-learn 1.9.1, arret, suppression
    4. etape 9 : duree de reconstruction, bon ordre / mauvais ordre du Dockerfile
    5. etape 10 : docker save / rmi / load, meme identifiant
    6. etapes 11 a 14 : cluster kind, kind load, Deployment + Service, 0.8899 par le tunnel
    7. etapes 15 a 17 : repartition sur 2 pods, 4 pods, pod supprime puis recree
    8. etape 18 : mise a jour 1.0 -> 2.0 sous trafic, 0 erreur
    9. etape 19 : version en panne 2.1, aucun impact client, retour arriere
    10. etape 20 : nettoyage. L'image fraude-api:1.0 et le dossier fraude-api sont conserves (TP 10 et 12).

    Le script ne touche qu'a ses propres objets : conteneurs "essai" et "fraude", images fraude-api:*, cluster
    tp-mlops. Il s'arrete si l'un de ces noms est deja pris, ou si le port 8000 ou 8080 est occupe. Le cluster
    n'est supprime a la fin que s'il l'a cree lui-meme.

.EXAMPLE
    .\run_tp9.ps1
    .\run_tp9.ps1 -SansMauvaisOrdre     # saute les deux reinstallations de l'etape 9 (connexion lente)
    .\run_tp9.ps1 -GarderCluster        # laisse le cluster et le Deployment pour les explorer
#>
[CmdletBinding()]
param(
    [switch] $SansMauvaisOrdre,
    [switch] $GarderCluster
)

$ErrorActionPreference = 'Stop'
Set-Location -Path (Join-Path $PSScriptRoot 'fraude-api')
$Sorties = Join-Path $PSScriptRoot 'reports\rejeu'
New-Item -ItemType Directory -Force $Sorties | Out-Null
$Modele  = Join-Path $PSScriptRoot '..\tp8-mlops\models\model.pkl'
$Md5     = '5bfb2ca0ed87fb93fd167f9ed4c19e93'                   # dvc.lock du TP 8 (donnees v1)
$Contexte = 'kind-tp-mlops'
$Corps   = '{"montant": 1800, "anciennete": 30, "freq_24h": 4, "nuit": 1}'
$Fichier = Join-Path $PWD 'api\main.py'
$CodeInitial = $null
$ClusterCree = $false
$PortForward = $null
$ConteneurLance = $false
$global:Etape = 0

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''
    Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Write-Ok([string] $Texte)  { Write-Host "  OK  $Texte" -ForegroundColor Green }
function Assert-Vrai([bool] $Condition, [string] $Message) { if (-not $Condition) { throw "verification en echec : $Message" } ; Write-Ok $Message }
function Invoke-Native([scriptblock] $Commande, [string] $Garder = '^$') {   # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try {
        $sortie = @(& $Commande 2>&1 | ForEach-Object { "$_" })
        $global:DernierCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    $sortie | Where-Object { $_ -match $Garder } | ForEach-Object { Write-Host "  $_" }
    $sortie
}
function K { & kubectl --context $Contexte @args }
function Test-Port([int] $Port) { [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) }
function Test-Conteneur([string] $Nom) {                         # nom exact, arrete ou non
    (Invoke-Native { docker ps -a --filter "name=^/$Nom$" --format '{{.Names}}' }) -contains $Nom
}
function Test-Image([string] $Nom) {
    $null = Invoke-Native { docker image inspect $Nom }
    $global:DernierCode -eq 0
}
function Get-ImageId([string] $Nom) { (Invoke-Native { docker image inspect --format '{{.Id}}' $Nom } | Select-Object -Last 1).Trim() }
function Build-Image([string] $Tag, [string] $Dockerfile = 'Dockerfile', [string] $Nom) {   # renvoie la duree en secondes
    $t = [Diagnostics.Stopwatch]::StartNew()
    $s = Invoke-Native { docker build --progress=plain -f $Dockerfile -t $Tag . }
    $s | Out-File -Encoding utf8 (Join-Path $Sorties "build_$Nom.txt")
    if ($global:DernierCode -ne 0) { throw "docker build $Tag en echec : voir reports\rejeu\build_$Nom.txt" }
    @{ Duree = $t.Elapsed.TotalSeconds; Pip = ($s | Where-Object { $_ -match 'RUN pip install' } | Select-Object -First 1); Cache = (($s -join "`n") -match '(?s)RUN pip install[^\n]*\n#\d+ CACHED') }
}
function Set-CodeVersion([string] $De, [string] $Vers, [switch] $ModeleFaux) {   # garde les fins de ligne
    $c = [IO.File]::ReadAllText($Fichier).Replace("VERSION = `"$De`"", "VERSION = `"$Vers`"")
    if ($ModeleFaux) { $c = $c.Replace('model.pkl', 'modele.pkl') }
    [IO.File]::WriteAllText($Fichier, $c)
}
function Wait-Url([string] $Url, [int] $Secondes = 60) {     # 127.0.0.1 : 'localhost' tente d'abord ::1 (2 s perdues)
    $fin = (Get-Date).AddSeconds($Secondes)
    while ((Get-Date) -lt $fin) { try { $null = Invoke-RestMethod $Url -TimeoutSec 2; return } catch { Start-Sleep 1 } }
    throw "$Url ne repond pas apres $Secondes s"
}
function Start-Client([int] $Duree) {                            # le client de l'enonce, dans un pod du cluster
    Start-Job -ArgumentList $Contexte, $Duree { param($ctx, $d)
        kubectl --context $ctx run client --rm -i --restart=Never --image=fraude-api:1.0 -- python api/client.py $d 2>&1 | ForEach-Object { "$_" } }
}
function Read-Client($Job, [int] $Delai, [string] $Nom) {        # attend le client, ecrit sa sortie, renvoie le bilan
    Wait-Job $Job -Timeout $Delai | Out-Null
    $l = @(Receive-Job $Job | Where-Object { $_ -match '^\d\d:\d\d:\d\d \{|reponses par pod' }); Remove-Job $Job -Force
    $l | Out-File -Encoding utf8 (Join-Path $Sorties "client_$Nom.txt")
    $rep = 0; $err = 0; $pods = 0; $v = @{}
    foreach ($x in $l) {
        if ($x -notmatch 'erreurs: (\d+)') { continue }
        $err += [int]$Matches[1]
        if ($x -match 'pods: (\d+)' -and [int]$Matches[1] -gt $pods) { $pods = [int]$Matches[1] }
        foreach ($m in [regex]::Matches($x, "'v([\d.]+)': (\d+)")) { $rep += [int]$m.Groups[2].Value; $v[$m.Groups[1].Value] = 1 }
    }
    @{ Reponses = $rep; Erreurs = $err; Pods = $pods; Versions = @($v.Keys | Sort-Object) }
}
$chrono = [Diagnostics.Stopwatch]::StartNew()

try {
    # -------------------------------------------------------------------------
    Write-Step 'Outils, moteur Docker et modele du TP 8'
    foreach ($o in 'docker', 'kubectl', 'kind') { if (-not (Get-Command $o -ErrorAction SilentlyContinue)) { throw "$o introuvable" } }
    $v = Invoke-Native { docker version --format '{{.Server.Version}} {{.Server.Os}}' } | Select-Object -Last 1
    if ($global:DernierCode -ne 0) { throw 'Moteur Docker injoignable : lancer Docker Desktop' }
    Write-Host "  docker $v | $(Invoke-Native { kind version } | Select-Object -Last 1)"
    foreach ($n in 'essai', 'fraude') { if (Test-Conteneur $n) { throw "un conteneur '$n' existe deja : ce script ne le supprimera pas" } }
    foreach ($p in 8000, 8080) { if (Test-Port $p) { throw "le port $p est occupe : liberer ce port avant le rejeu" } }
    if (-not (Test-Path 'models\model.pkl')) {
        if (-not (Test-Path $Modele)) { throw "Modele introuvable : $Modele (dvc pull dans tp8-mlops)" }
        Copy-Item $Modele 'models\model.pkl'
    }
    Assert-Vrai ((Get-FileHash 'models\model.pkl' -Algorithm MD5).Hash.ToLower() -eq $Md5) "modele identique au TP 8 (md5 $($Md5.Substring(0, 8)))"
    $CodeInitial = [IO.File]::ReadAllText($Fichier)
    Assert-Vrai ($CodeInitial -match 'VERSION = "1\.0"' -and $CodeInitial -match 'models/model\.pkl') 'api/main.py : VERSION 1.0, models/model.pkl'

    # -------------------------------------------------------------------------
    Write-Step 'Etape 1 : premiers conteneurs'
    $s = Invoke-Native { docker run --rm python:3.12-slim python --version } | Select-Object -Last 1
    Assert-Vrai ($s -match '^Python 3\.12') "dans le conteneur : $s (machine : $(Invoke-Native { python --version } | Select-Object -Last 1))"
    $null = Invoke-Native { docker run --name essai python:3.12-slim python --version }
    Assert-Vrai (Test-Conteneur 'essai') 'sans --rm, le conteneur arrete reste visible (docker ps -a)'
    $null = Invoke-Native { docker rm essai }
    Assert-Vrai (-not (Test-Conteneur 'essai')) 'docker rm essai : supprime'

    # -------------------------------------------------------------------------
    Write-Step 'Etapes 6 a 8 : image, conteneur, test, observation'
    $b = Build-Image 'fraude-api:1.0' -Nom '1.0'
    Write-Ok ("docker build -t fraude-api:1.0 . : {0:N1} s" -f $b.Duree)
    $null = Invoke-Native { docker run -d --name fraude -p 127.0.0.1:8000:8000 fraude-api:1.0 }
    if ($global:DernierCode -ne 0) { throw 'docker run en echec' }
    $ConteneurLance = $true
    Wait-Url 'http://127.0.0.1:8000/health'
    $r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/predict -ContentType 'application/json' -Body $Corps
    Assert-Vrai ($r.probabilite -eq 0.8899) "Docker : probabilite $($r.probabilite), hote $($r.hote)"
    $code = 0; try { $null = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/predict -ContentType 'application/json' -Body '{"montant": 1800, "anciennete": 30, "freq_24h": 4}' } catch { $code = $_.Exception.Response.StatusCode.value__ }
    Assert-Vrai ($code -eq 422) 'requete sans "nuit" : code 422'
    $s = Invoke-Native { docker exec fraude python -c "import sklearn; print(sklearn.__version__)" } | Select-Object -Last 1
    Assert-Vrai ($s -eq '1.9.1') "scikit-learn dans le conteneur : $s"
    $null = Invoke-Native { docker stop fraude }; $null = Invoke-Native { docker rm fraude }
    Assert-Vrai (-not (Test-Conteneur 'fraude')) 'conteneur arrete et supprime ; image conservee'
    $ConteneurLance = $false

    # -------------------------------------------------------------------------
    Write-Step 'Etape 9 : effet de l ordre des instructions'
    [IO.File]::AppendAllText($Fichier, "# modification`n")
    $bon = Build-Image 'fraude-api:1.1' -Nom 'bon_ordre'
    Assert-Vrai ($bon.Cache) ("bon ordre, code modifie : {0:N1} s, pip repris du cache" -f $bon.Duree)
    if (-not $SansMauvaisOrdre) {
        $m = "FROM python:3.12-slim`nWORKDIR /app`nCOPY . .`nRUN pip install --no-cache-dir --timeout 180 --retries 10 -r requirements.txt`nCMD [`"uvicorn`", `"api.main:app`", `"--host`", `"0.0.0.0`", `"--port`", `"8000`"]`n"
        [IO.File]::WriteAllText((Join-Path $PWD 'Dockerfile.mauvais'), $m)
        $null = Build-Image 'fraude-api:mauvais' 'Dockerfile.mauvais' 'mauvais_premiere'
        [IO.File]::AppendAllText($Fichier, "# modification 2`n")
        $mau = Build-Image 'fraude-api:mauvais' 'Dockerfile.mauvais' 'mauvais_apres'
        Assert-Vrai (-not $mau.Cache -and $mau.Duree -gt $bon.Duree) ("mauvais ordre, code modifie : {0:N1} s, tout est reinstalle (rapport {1:N0})" -f $mau.Duree, ($mau.Duree / $bon.Duree))
        Remove-Item 'Dockerfile.mauvais'
        $null = Invoke-Native { docker rmi fraude-api:mauvais }
    } else { Write-Host '  mauvais ordre saute (-SansMauvaisOrdre)' }
    $null = Invoke-Native { docker rmi fraude-api:1.1 }
    [IO.File]::WriteAllText($Fichier, $CodeInitial)

    # -------------------------------------------------------------------------
    Write-Step 'Etape 10 : transporter l image sans registre'
    $avant = Get-ImageId 'fraude-api:1.0'
    $null = Invoke-Native { docker save -o fraude-api-1.0.tar fraude-api:1.0 }
    $mo = (Get-Item fraude-api-1.0.tar).Length / 1MB
    $null = Invoke-Native { docker rmi fraude-api:1.0 }
    Assert-Vrai (-not (Test-Image 'fraude-api:1.0')) ("docker save ({0:N0} Mo), puis image supprimee" -f $mo)
    $null = Invoke-Native { docker load -i fraude-api-1.0.tar }
    Assert-Vrai ((Get-ImageId 'fraude-api:1.0') -eq $avant) "docker load : meme identifiant ($($avant.Substring(7, 12)))"

    # -------------------------------------------------------------------------
    Write-Step 'Etapes 11 a 14 : cluster kind, Deployment, Service, tunnel'
    if ((Invoke-Native { kind get clusters }) -contains 'tp-mlops') { Write-Host '  cluster tp-mlops deja present : reutilise' }
    else {
        $null = Invoke-Native { kind create cluster --name tp-mlops }
        if ($global:DernierCode -ne 0) { throw 'kind create cluster en echec' }
        $ClusterCree = $true
    }
    $null = Invoke-Native { K wait --for=condition=Ready node --all --timeout=120s }
    Assert-Vrai ($global:DernierCode -eq 0) "noeud Ready : $(Invoke-Native { K get nodes --no-headers } | Select-Object -Last 1)"
    $null = Invoke-Native { kind load docker-image fraude-api:1.0 --name tp-mlops }
    Assert-Vrai ($global:DernierCode -eq 0) 'kind load docker-image fraude-api:1.0'
    $null = Invoke-Native { K apply -f k8s/ }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s }
    Assert-Vrai ($global:DernierCode -eq 0) 'kubectl apply -f k8s/ : 2 pods prets'
    $PortForward = Start-Process kubectl -ArgumentList '--context', $Contexte, 'port-forward', 'service/fraude-api', '8080:80' -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Sorties 'port_forward.txt') -RedirectStandardError (Join-Path $Sorties 'port_forward.err.txt')
    Wait-Url 'http://127.0.0.1:8080/health'
    $r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/predict -ContentType 'application/json' -Body $Corps
    Assert-Vrai ($r.probabilite -eq 0.8899) "Kubernetes : probabilite $($r.probabilite), hote $($r.hote)"
    Stop-Process -Id $PortForward.Id -Force; $PortForward = $null

    # -------------------------------------------------------------------------
    Write-Step 'Etapes 15 a 17 : repartition, 4 pods, auto-reparation'
    $c = Read-Client (Start-Client 10) 70 'etape15'
    Assert-Vrai ($c.Pods -eq 2 -and $c.Erreurs -eq 0) "2 pods : $($c.Reponses) reponses reparties, $($c.Erreurs) erreur"
    $null = Invoke-Native { K scale deployment fraude-api --replicas=4 }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s }
    $c = Read-Client (Start-Client 6) 70 'etape16'
    Assert-Vrai ($c.Pods -eq 4 -and $c.Erreurs -eq 0) "4 pods : $($c.Reponses) reponses reparties, $($c.Erreurs) erreur"
    $avantPods = Invoke-Native { K get pods -l app=fraude-api -o "jsonpath={.items[*].metadata.name}" } | Select-Object -Last 1
    $victime = ($avantPods -split ' ')[0]
    $null = Invoke-Native { K delete pod $victime }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s }
    $apresPods = (Invoke-Native { K get pods -l app=fraude-api -o "jsonpath={.items[*].metadata.name}" } | Select-Object -Last 1) -split ' '
    $nouveau = @($apresPods | Where-Object { ($avantPods -split ' ') -notcontains $_ })
    Assert-Vrai ($apresPods.Count -eq 4 -and $nouveau.Count -eq 1 -and $apresPods -notcontains $victime) "pod $victime supprime : $($nouveau[0]) recree sans intervention"
    $null = Invoke-Native { K scale deployment fraude-api --replicas=2 }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s }
    Start-Sleep 8                                               # fin d'arret des 2 pods retires (preStop)

    # -------------------------------------------------------------------------
    Write-Step 'Etape 18 : mise a jour progressive vers la version 2.0'
    Set-CodeVersion '1.0' '2.0'
    $null = Build-Image 'fraude-api:2.0' -Nom '2.0'
    $null = Invoke-Native { kind load docker-image fraude-api:2.0 --name tp-mlops }
    $j = Start-Client 40; Start-Sleep 8
    $null = Invoke-Native { K set image deployment/fraude-api api=fraude-api:2.0 }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s } 'successfully'
    $c = Read-Client $j 100 'etape18'
    Assert-Vrai ($c.Erreurs -eq 0 -and $c.Versions -contains '1.0' -and $c.Versions -contains '2.0') "$($c.Reponses) requetes pendant la mise a jour, $($c.Erreurs) erreur (versions : $($c.Versions -join ', '))"

    # -------------------------------------------------------------------------
    Write-Step 'Etape 19 : version en panne 2.1, puis retour arriere'
    Set-CodeVersion '2.0' '2.1' -ModeleFaux
    $null = Build-Image 'fraude-api:2.1' -Nom '2.1'
    $null = Invoke-Native { kind load docker-image fraude-api:2.1 --name tp-mlops }
    $j = Start-Client 75; Start-Sleep 6
    $null = Invoke-Native { K set image deployment/fraude-api api=fraude-api:2.1 }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=40s }
    Assert-Vrai ($global:DernierCode -ne 0) 'kubectl rollout status : timed out, la mise a jour ne progresse pas'
    $lignes = Invoke-Native { K get pods -l app=fraude-api --no-headers } 'CrashLoopBackOff|Error'
    $mauvais = ($lignes | Where-Object { $_ -match 'CrashLoopBackOff|Error' } | Select-Object -First 1) -split '\s+' | Select-Object -First 1
    Assert-Vrai ([bool]$mauvais) "pod en panne : $mauvais"
    $journal = Invoke-Native { K logs $mauvais }
    Assert-Vrai (($journal -join ' ') -match "No such file or directory: 'models/modele.pkl'") 'kubectl logs : FileNotFoundError models/modele.pkl'
    $null = Invoke-Native { K rollout undo deployment/fraude-api }
    $null = Invoke-Native { K rollout status deployment/fraude-api --timeout=120s } 'successfully'
    Assert-Vrai ($global:DernierCode -eq 0) 'kubectl rollout undo : retour a la version 2.0'
    $c = Read-Client $j 135 'etape19'
    Assert-Vrai ($c.Erreurs -eq 0 -and ($c.Versions -join ',') -eq '2.0') "$($c.Reponses) requetes pendant la panne, $($c.Erreurs) erreur, uniquement v2.0"
}
finally {
    if ($PortForward) { Stop-Process -Id $PortForward.Id -Force -ErrorAction SilentlyContinue }
    if ($ConteneurLance) { $null = Invoke-Native { docker rm -f fraude } }      # lance par ce script, arret sur erreur
    Get-Job | Remove-Job -Force -ErrorAction SilentlyContinue
    if ($CodeInitial) { [IO.File]::WriteAllText($Fichier, $CodeInitial) }       # VERSION 1.0, models/model.pkl
    Remove-Item 'Dockerfile.mauvais', 'fraude-api-1.0.tar' -ErrorAction SilentlyContinue
}

# -----------------------------------------------------------------------------
Write-Step 'Etape 20 : nettoyage'
if ($GarderCluster) { Write-Host '  cluster tp-mlops conserve (-GarderCluster)' }
else {
    $null = Invoke-Native { K delete -f k8s/ }
    if ($ClusterCree) { $null = Invoke-Native { kind delete cluster --name tp-mlops }; Write-Ok 'cluster tp-mlops supprime' }
    else { Write-Host '  cluster preexistant conserve ; Deployment et Service supprimes' }
    foreach ($t in 'fraude-api:2.0', 'fraude-api:2.1') { $null = Invoke-Native { docker rmi $t } }
}
Assert-Vrai ((Test-Image 'fraude-api:1.0') -and [IO.File]::ReadAllText($Fichier) -eq $CodeInitial) 'image fraude-api:1.0 et code d origine conserves (TP 10 et 12)'

$chrono.Stop()
Write-Host ''
Write-Host ("TP9 termine en {0:N0} s - 0.8899 sur la machine, dans Docker et dans Kubernetes" -f $chrono.Elapsed.TotalSeconds) -ForegroundColor Green
