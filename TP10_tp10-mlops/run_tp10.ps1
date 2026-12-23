<#
.SYNOPSIS
    Rejoue l'integralite du TP 10 (API REST : Flask/FastAPI, six etapes, tests, charge, 8 attaques / 8 protections).

.DESCRIPTION
    Chaque etape enregistre sa sortie dans reports\etapeNN_*.txt ; les journaux des serveurs vont dans reports\logs.
    Adaptation locale : le port 8000 est deja occupe sur cette machine (conteneur studyabroad-api),
    l'API FastAPI des etapes 2 a 7 ecoute donc sur 8010 au lieu de 8000. Tous les autres ports sont ceux de l'enonce
    (5000, 8001, 8443, 9001, 9443, 8081, 8082).
    Le script ne touche qu'a ses propres objets : conteneurs "mauvais" et "securisee", images fraude-api:mauvais et
    fraude-api:securisee. L'image fraude-api:securisee est conservee (TP 11 et 12).

.EXAMPLE
    .\run_tp10.ps1
    .\run_tp10.ps1 -SansDocker      # saute les etapes 11 et 15
#>
[CmdletBinding()]
param([switch] $SansDocker)

$ErrorActionPreference = 'Stop'
$Racine = $PSScriptRoot
Set-Location (Join-Path $Racine 'tp10-api')
$Py   = Join-Path $Racine '.venv\Scripts\python.exe'
$R    = Join-Path $Racine 'reports'
$Logs = Join-Path $R 'logs'
New-Item -ItemType Directory -Force $R, $Logs | Out-Null
$PortApi = 8010
$global:Serveurs = @{}
$global:Etape = 0

function Write-Step([string] $Titre) {
    $global:Etape++; Write-Host ''; Write-Host ("[{0}] {1}" -f $global:Etape, $Titre) -ForegroundColor Cyan
}
function Write-Ok([string] $Texte) { Write-Host "  OK  $Texte" -ForegroundColor Green }
function Assert-Vrai($Condition, [string] $Message) {   # vrai au sens PowerShell (tableau non vide, etc.)
    if (-not $Condition) { throw "verification en echec : $Message" }; Write-Ok $Message
}
function Invoke-Capture([string] $Fichier, [scriptblock] $Commande) {   # stderr ne declenche pas 'Stop' (PS 5.1)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { $sortie = @(& $Commande 2>&1 | ForEach-Object { "$_" }) } finally { $ErrorActionPreference = $prev }
    $sortie | Add-Content -Encoding ascii (Join-Path $R $Fichier)
    $sortie | ForEach-Object { Write-Host "    $_" }
    ($sortie -join "`n")
}
function Wait-Port([int] $Port, [int] $Max = 90) {
    for ($i = 0; $i -lt $Max; $i++) {
        if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { return }
        Start-Sleep -Milliseconds 500
    }
    throw "le port $Port n'ecoute pas"
}
function Start-Serveur([string] $Nom, [int] $Port, [string[]] $Arguments) {
    $p = Start-Process $Py -ArgumentList (@('-u') + $Arguments) -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Logs "$Nom.out.log") -RedirectStandardError (Join-Path $Logs "$Nom.log")
    $global:Serveurs[$Nom] = $p.Id
    Wait-Port $Port
    Write-Ok "$Nom en ecoute sur le port $Port (pid $($p.Id))"
}
function Stop-Serveur([string] $Nom) {
    if ($global:Serveurs.ContainsKey($Nom)) {
        & taskkill.exe /PID $global:Serveurs[$Nom] /T /F 2>&1 | Out-Null
        $global:Serveurs.Remove($Nom); Start-Sleep -Milliseconds 800
    }
}
function Get-Journal([string] $Nom) {          # uvicorn : journal applicatif sur stderr, journal d'acces sur stdout
    foreach ($f in "$Nom.log", "$Nom.out.log") { Get-Content (Join-Path $Logs $f) -ErrorAction SilentlyContinue }
}

try {
    # ---------------------------------------------------------------- verifications
    Write-Step 'Verifications : environnement, modele, ports'
    Get-ChildItem $R -Filter 'etape*.txt' | Remove-Item
    Get-ChildItem $Logs | Remove-Item
    Assert-Vrai (Test-Path $Py) '.venv present'
    Assert-Vrai (Test-Path 'models\model.pkl') 'models\model.pkl present'
    foreach ($port in 5000, $PortApi, 8001, 8443, 9001, 9443, 8081, 8082) {
        Assert-Vrai (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) "port $port libre"
    }
    # le brouillon repart avec sa faille 6 (corrigee a l'etape 14)
    (Get-Content api\brouillon.py) -replace 'debug=False', 'debug=True' | Set-Content -Encoding ascii api\brouillon.py

    # ---------------------------------------------------------------- etape 2
    Write-Step 'Etape 2 : Flask contre FastAPI sur montant=abc'
    Start-Serveur 'etape02_flask' 5000 @('-m', 'flask', '--app', 'flask_app', 'run', '--port', '5000')
    Start-Serveur 'etape02_fastapi' $PortApi @('-m', 'uvicorn', 'fastapi_app:app', '--port', "$PortApi")
    $s = Invoke-Capture 'etape02_flask_vs_fastapi.txt' {
        foreach ($u in 'http://127.0.0.1:5000/predict', "http://127.0.0.1:$PortApi/predict") {
            "== POST $u"; & $Py appel.py POST $u
            "== POST $u montant=abc"; & $Py appel.py POST $u montant=abc
        }
    }
    Assert-Vrai ($s -match '500 INTERNAL SERVER ERROR') 'Flask : 500 sur montant=abc'
    Assert-Vrai ($s -match '422 Unprocessable') 'FastAPI : 422 sur montant=abc'
    Assert-Vrai ((Get-Journal 'etape02_flask') -match 'development server') 'avertissement du serveur de developpement Flask'
    Get-Journal 'etape02_flask' | Select-String 'development server' | ForEach-Object { "$_" } |
        Add-Content -Encoding ascii (Join-Path $R 'etape02_flask_vs_fastapi.txt')
    Stop-Serveur 'etape02_flask'; Stop-Serveur 'etape02_fastapi'

    # ---------------------------------------------------------------- etape 4
    Write-Step "Etape 4 : l'API en six etapes, codes HTTP"
    Start-Serveur 'etape04_api' $PortApi @('-m', 'uvicorn', 'api.main:app', '--port', "$PortApi")
    $s = Invoke-Capture 'etape04_codes_http.txt' {
        & curl.exe -sv "http://127.0.0.1:$PortApi/health"; ''
        & $Py appel.py GET  "http://127.0.0.1:$PortApi/health"
        & $Py appel.py GET  "http://127.0.0.1:$PortApi/v1/model-info"
        & $Py appel.py POST "http://127.0.0.1:$PortApi/v1/predict"
        & $Py appel.py POST "http://127.0.0.1:$PortApi/v1/predict" montant=-5
        & $Py appel.py POST "http://127.0.0.1:$PortApi/v1/predict" pays=MA
        & $Py appel.py GET  "http://127.0.0.1:$PortApi/v1/predict"
        & $Py appel.py POST "http://127.0.0.1:$PortApi/predict"
        & $Py appel.py POST "http://127.0.0.1:$PortApi/v1/predict" montant=0
    }
    Assert-Vrai ($s -match '"probabilite":0.8899') 'Mme Benali : 0.8899'
    Assert-Vrai ($s -match 'greater_than' -and $s -match 'extra_forbidden') '422 sur montant=-5 et pays=MA'
    Assert-Vrai ($s -match '405 Method Not Allowed' -and $s -match '404 Not Found') '405 (GET) et 404 (ancienne route)'

    # ---------------------------------------------------------------- etape 5
    Write-Step 'Etape 5 : tests automatiques'
    $s = Invoke-Capture 'etape05_pytest.txt' { & $Py -m pytest -q -p no:cacheprovider }
    Assert-Vrai ($s -match '5 passed') '5 tests passent'

    # ---------------------------------------------------------------- etape 6
    Write-Step 'Etape 6 : modele charge une fois contre recharge a chaque requete'
    Start-Serveur 'etape06_lent' 8001 @('-m', 'uvicorn', 'api.main_lent:app', '--port', '8001')
    $s = Invoke-Capture 'etape06_chargement.txt' {
        'Modele charge une seule fois (api.main) :'
        & $Py tests\charge.py "http://127.0.0.1:$PortApi/v1/predict" 200 1
        'Modele recharge a chaque appel (api.main_lent) :'
        & $Py tests\charge.py 'http://127.0.0.1:8001/v1/predict' 200 1
        & $Py appel.py POST 'http://127.0.0.1:8001/v1/predict'
    }
    Assert-Vrai ($s -match '0.8899') 'meme probabilite avec la version lente'
    if (([regex]::Matches($s, 'requetes, 1 clients')).Count -lt 2) {      # une requete a depasse 30 s (machine figee)
        $s = Invoke-Capture 'etape06_chargement.txt' {
            'Reprise de la version lente sur 50 requetes (une requete a depasse le delai de 30 s) :'
            & $Py tests\charge.py 'http://127.0.0.1:8001/v1/predict' 50 1
        }
    }
    Stop-Serveur 'etape06_lent'

    # ---------------------------------------------------------------- etape 7
    Write-Step 'Etape 7 : 1 processus contre 2 processus, 20 clients'
    Invoke-Capture 'etape07_processus.txt' {
        '1 processus :'; & $Py tests\charge.py "http://127.0.0.1:$PortApi/v1/predict" 400 20
    } | Out-Null
    Stop-Serveur 'etape04_api'
    Start-Serveur 'etape07_workers2' $PortApi @('-m', 'uvicorn', 'api.main:app', '--port', "$PortApi", '--workers', '2')
    Start-Sleep 6                                                       # les deux processus finissent de charger
    Invoke-Capture 'etape07_processus.txt' {
        '2 processus :'; & $Py tests\charge.py "http://127.0.0.1:$PortApi/v1/predict" 400 20
    } | Out-Null
    $w = (Get-Journal 'etape07_workers2') -match 'Started (parent|server) process'
    $w | Add-Content -Encoding ascii (Join-Path $R 'etape07_processus.txt')
    Assert-Vrai (@($w -match 'Started server process').Count -ge 2) 'deux processus serveur demarres'
    Stop-Serveur 'etape07_workers2'

    # ---------------------------------------------------------------- etape 8
    Write-Step 'Etape 8 : cle forte, certificat HTTPS, brouillon (HTTP) et version securisee (HTTPS)'
    if (-not (Test-Path .env)) {
        & $Py -c "import secrets; open('.env', 'w').write('API_KEY=' + secrets.token_urlsafe(32))"
    }
    $CLE = (Get-Content .env).Split('=')[1]
    Assert-Vrai ($CLE.Length -eq 43) 'cle de 43 caracteres dans .env'
    New-Item -ItemType Directory -Force certs | Out-Null
    Invoke-Capture 'etape08_preparer.txt' {
        "API_KEY=<43 caracteres, non recopiee ici>"; & $Py -m trustme -d certs
    } | Out-Null
    Start-Serveur 'brouillon' 8001 @('-m', 'uvicorn', 'api.brouillon:app', '--port', '8001')
    Start-Serveur 'securisee' 8443 @('-m', 'uvicorn', 'api.main_securisee:app', '--port', '8443', '--env-file', '.env',
                                     '--ssl-certfile', 'certs/server.pem', '--ssl-keyfile', 'certs/server.key')
    $s = Invoke-Capture 'etape08_preparer.txt' {
        & $Py appel.py GET  'https://127.0.0.1:8443/health'
        & $Py appel.py POST 'https://127.0.0.1:8443/v1/predict' --cle $CLE
        & $Py appel.py POST 'http://127.0.0.1:8001/v1/predict' --cle admin
    }
    Assert-Vrai (([regex]::Matches($s, '0.8899')).Count -eq 2) '0.8899 sur les deux versions'

    # ---------------------------------------------------------------- etape 9
    Write-Step 'Etape 9 - Pratique 1 HTTPS : un espion sur le reseau'
    foreach ($cas in @(@{n = 'espion_http'; e = 9001; c = 8001; url = 'http://127.0.0.1:9001/v1/predict'; k = 'admin'},
                       @{n = 'espion_https'; e = 9443; c = 8443; url = 'https://127.0.0.1:9443/v1/predict'; k = $CLE})) {
        Start-Serveur $cas.n $cas.e @('attaques\espion.py', "$($cas.e)", "$($cas.c)")
        Invoke-Capture 'etape09_espion.txt' { "== client : POST $($cas.url)"; & $Py appel.py POST $cas.url --cle $cas.k } | Out-Null
        Start-Sleep 1; Stop-Serveur $cas.n
        $vu = Get-Content (Join-Path $Logs "$($cas.n).out.log")
        if ($cas.n -eq 'espion_https') { $vu = $vu | ForEach-Object { $_.Replace($CLE, '<CLE>') } }
        @("== espion $($cas.e) -> $($cas.c) :") + $vu | Add-Content -Encoding ascii (Join-Path $R 'etape09_espion.txt')
        $vu | ForEach-Object { Write-Host "    $_" }
    }
    $s = Get-Content (Join-Path $R 'etape09_espion.txt') -Raw
    Assert-Vrai ($s -match 'X-API-Key: admin') "en HTTP, l'espion lit la cle"
    Assert-Vrai (-not ((Get-Content (Join-Path $Logs 'espion_https.out.log') -Raw) -match 'X-API-Key')) "en HTTPS, l'espion ne voit que des octets chiffres"

    # ---------------------------------------------------------------- etape 10
    Write-Step 'Etape 10 - Pratique 2 Cle d API : attaque par dictionnaire'
    $s = Invoke-Capture 'etape10_dictionnaire.txt' {
        '== brouillon (http://127.0.0.1:8001)'; & $Py attaques\deviner_cle.py 'http://127.0.0.1:8001/v1/predict'
        '== version securisee (https://127.0.0.1:8443)'; & $Py attaques\deviner_cle.py 'https://127.0.0.1:8443/v1/predict'
    }
    Assert-Vrai ($s -match "CLE TROUVEE en 11 essais : 'admin'") 'brouillon : cle trouvee en 11 essais'
    Assert-Vrai ($s -match "echec : aucune des 14 cles") 'version securisee : 14 echecs'

    # ---------------------------------------------------------------- etape 11
    if (-not $SansDocker) {
        Write-Step 'Etape 11 - Pratique 3 Secrets : le code et les images Docker'
        Invoke-Capture 'etape11_secrets.txt' {
            Select-String 'CLE_API =' api\brouillon.py, api\main_securisee.py | ForEach-Object { "$_" }
        } | Out-Null
        Invoke-Capture 'etape11_build.txt' { & docker build -f Dockerfile.mauvais -t fraude-api:mauvais . } | Out-Null
        Assert-Vrai ($LASTEXITCODE -eq 0) 'image fraude-api:mauvais construite'
        Invoke-Capture 'etape11_build.txt' { & docker build -t fraude-api:securisee . } | Out-Null
        Assert-Vrai ($LASTEXITCODE -eq 0) 'image fraude-api:securisee construite'
        $b = (Get-Content (Join-Path $R 'etape11_build.txt')) -match 'SecretsUsedInArgOrEnv|warning found'
        $s = Invoke-Capture 'etape11_secrets.txt' {
            '== avertissement a la construction de fraude-api:mauvais :'; $b
            '== docker history fraude-api:mauvais | Select-String API_KEY'
            & docker history --no-trunc fraude-api:mauvais | Select-String API_KEY | ForEach-Object { "$_".Trim() }
            '== docker run fraude-api:mauvais printenv API_KEY'
            & docker run --rm fraude-api:mauvais printenv API_KEY
            '== docker history fraude-api:securisee | Select-String API_KEY'
            & docker history --no-trunc fraude-api:securisee | Select-String API_KEY | ForEach-Object { "$_".Trim() }
            '== docker run fraude-api:securisee printenv API_KEY'
            & docker run --rm fraude-api:securisee printenv API_KEY
            "(code de sortie : $LASTEXITCODE, aucune cle)"
        }
        Assert-Vrai ($s -match 'k3y-ex3mple-2026') 'la cle de la mauvaise image est lisible'
        Assert-Vrai (-not $s.Substring($s.IndexOf('history fraude-api:securisee')).Contains('k3y')) 'aucune cle dans la bonne image'
    }

    # ---------------------------------------------------------------- etape 12
    Write-Step 'Etape 12 - Pratique 4 Validation : entrees piegees'
    $s = Invoke-Capture 'etape12_entrees_piegees.txt' {
        'Brouillon :'; & $Py attaques\entrees_piegees.py 'http://127.0.0.1:8001/v1/predict' admin
        ''; 'Version securisee :'; & $Py attaques\entrees_piegees.py 'https://127.0.0.1:8443/v1/predict' $CLE
    }
    Assert-Vrai (([regex]::Matches(($s -split 'Version securisee')[1], '-> 422')).Count -eq 6) 'version securisee : 6 refus 422'

    # ---------------------------------------------------------------- etape 13
    Write-Step 'Etape 13 - Pratique 5 Limite de debit : 100 requetes'
    $s = Invoke-Capture 'etape13_inonder.txt' {
        'Brouillon :'; & $Py attaques\inonder.py 'http://127.0.0.1:8001/v1/predict' admin 100
        'Version securisee :'; & $Py attaques\inonder.py 'https://127.0.0.1:8443/v1/predict' $CLE 100
        'Appel suivant :'; & $Py appel.py POST 'https://127.0.0.1:8443/v1/predict' --cle $CLE
    }
    Assert-Vrai ($s -match 'HTTP 429') 'version securisee : reponses 429'

    # ---------------------------------------------------------------- etape 14
    Write-Step 'Etape 14 - Pratique 6 Erreurs discretes'
    $s = Invoke-Capture 'etape14_erreurs.txt' {
        'Brouillon (debug=True) :'; & $Py attaques\provoquer_erreur.py 'http://127.0.0.1:8001/v1/predict' admin
        Start-Sleep 61                          # l'etape 13 a epuise le quota de la minute : sinon 429 au lieu de 422
        ''; 'Version securisee :'; & $Py attaques\provoquer_erreur.py 'https://127.0.0.1:8443/v1/predict' $CLE
    }
    Assert-Vrai ($s -match 'brouillon.py') 'le brouillon revele son code'
    (Get-Content api\brouillon.py) -replace 'debug=True', 'debug=False' | Set-Content -Encoding ascii api\brouillon.py
    Get-Journal 'brouillon' | Set-Content -Encoding ascii (Join-Path $Logs 'brouillon_avant_correction.log')
    Stop-Serveur 'brouillon'
    Start-Serveur 'brouillon' 8001 @('-m', 'uvicorn', 'api.brouillon:app', '--port', '8001')
    $s = Invoke-Capture 'etape14_erreurs.txt' {
        ''; 'Brouillon corrige (debug=False) :'; & $Py attaques\provoquer_erreur.py 'http://127.0.0.1:8001/v1/predict' admin
    }
    Assert-Vrai ($s -match 'HTTP 500 - 21 caracteres') 'brouillon corrige : Internal Server Error seulement'

    # ---------------------------------------------------------------- etape 15
    if (-not $SansDocker) {
        Write-Step 'Etape 15 - Pratique 7 Conteneur sans privileges'
        $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & docker rm -f mauvais securisee 2>&1 | Out-Null; $ErrorActionPreference = $prev
        $s = Invoke-Capture 'etape15_conteneurs.txt' {
            & docker run -d --name mauvais -p 8081:8000 fraude-api:mauvais
            & docker run -d --name securisee -p 8082:8000 --env-file .env fraude-api:securisee
        }
        Wait-Port 8082; Start-Sleep 5
        $s = Invoke-Capture 'etape15_conteneurs.txt' {
            & $Py appel.py POST 'http://127.0.0.1:8082/v1/predict' --cle $CLE
            '== mauvais : whoami / touch / ls'
            & docker exec mauvais whoami
            & docker exec mauvais touch models/modele_pirate.pkl
            & docker exec mauvais ls -l models
            '== securisee : whoami / touch / ls'
            & docker exec securisee whoami
            & docker exec securisee touch models/modele_pirate.pkl
            & docker exec securisee ls -l models
        }
        Assert-Vrai ($s -match 'root' -and $s -match 'modele_pirate.pkl') 'conteneur mauvais : root, faux modele depose'
        Assert-Vrai ($s -match 'Permission denied') 'conteneur securise : Permission denied'
    }

    # ---------------------------------------------------------------- etape 16
    Write-Step 'Etape 16 - Pratique 8 Journal'
    $jb = @(Get-Content (Join-Path $Logs 'brouillon_avant_correction.log')) -match 'cle=|POST /v1/predict'
    $js = @(Get-Journal 'securisee') -match 'prediction id=|POST /v1/predict'
    $o = @('Terminal 1 (brouillon) : extrait') + ($jb | Select-Object -First 6) +
         @('', "  ... $(@($jb -match 'cle=admin').Count) lignes contiennent la cle et le dossier du client", '',
           'Terminal 2 (version securisee) : extrait') + ($js | Select-Object -First 4) +
         @('', '  Comptes par code HTTP dans le journal de la version securisee :') +
         (($js -match 'HTTP/1.1"') | ForEach-Object { ($_ -split 'HTTP/1.1" ')[1] } | Group-Object |
           Sort-Object Name | ForEach-Object { "    $($_.Count) x $($_.Name)" })
    $o | Set-Content -Encoding ascii (Join-Path $R 'etape16_journal.txt'); $o | ForEach-Object { Write-Host "    $_" }
    Assert-Vrai (-not ((Get-Journal 'securisee') -match [regex]::Escape($CLE))) 'la cle n apparait jamais dans le journal securise'

    # ---------------------------------------------------------------- etape 17
    Write-Step 'Etape 17 : nettoyage'
    Stop-Serveur 'brouillon'; Stop-Serveur 'securisee'
    if (-not $SansDocker) {
        Invoke-Capture 'etape17_nettoyage.txt' { & docker rm -f mauvais securisee; & docker rmi fraude-api:mauvais } | Out-Null
        Write-Ok 'conteneurs supprimes, image fraude-api:mauvais supprimee, fraude-api:securisee conservee'
    }
    Write-Host ''; Write-Host 'TP 10 rejoue avec succes. Sorties dans reports\' -ForegroundColor Green
}
finally {
    foreach ($n in @($global:Serveurs.Keys)) { Stop-Serveur $n }
}
