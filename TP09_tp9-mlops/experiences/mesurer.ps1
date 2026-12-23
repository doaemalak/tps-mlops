<#
    Experiences des questions 5, 6 et 7 (le cluster tp-mlops et les images 1.0, 2.0 et 2.1 doivent exister).
    Chaque cas est ecrit dans reports\experience_*.txt ; le Deployment de l'enonce est reapplique a la fin.
#>
$ErrorActionPreference = 'Continue'
Set-Location -Path (Split-Path $PSScriptRoot)

function Start-Client([int] $Duree) {
    Start-Job -ArgumentList $Duree { param($d) kubectl run client --rm -i --restart=Never --image=fraude-api:1.0 -- python api/client.py $d 2>&1 | ForEach-Object { "$_" } }
}
function Get-Bilan([string[]] $Lignes) {       # total des reponses et des erreurs a partir des lignes du client
    $ok = 0; $err = 0; $pire = 0
    foreach ($l in $Lignes) {
        if ($l -match 'erreurs: (\d+)') { $e = [int]$Matches[1]; $err += $e; if ($e -gt $pire) { $pire = $e } }
        if ($l -match "^\d\d:\d\d:\d\d \{") { foreach ($m in [regex]::Matches($l, ": (\d+)[,}]")) { $ok += [int]$m.Groups[1].Value } }
    }
    "BILAN : $ok reponses, $err erreurs (pire tranche de 2 s : $pire erreurs)"
}
function Invoke-MiseAJour([string] $Nom, [string] $Image, [int] $Duree, [int] $Attente = 90) {
    # client en continu pendant que le Deployment passe a $Image
    $c = Start-Client $Duree; Start-Sleep 8
    $sortie = & {
        "PS> kubectl set image deployment/fraude-api api=$Image"; kubectl set image deployment/fraude-api api=$Image
        "PS> kubectl rollout status deployment/fraude-api --timeout=$($Attente)s"; kubectl rollout status deployment/fraude-api --timeout="$($Attente)s"
        "PS> kubectl get pods"; kubectl get pods
    } 2>&1 | ForEach-Object { "$_" }
    Wait-Job $c -Timeout ($Duree + 60) | Out-Null; $client = @(Receive-Job $c); Remove-Job $c -Force
    $bilan = Get-Bilan $client
    @($sortie) + @('--- client') + ($client | Where-Object { $_ -match '^\d\d:\d\d:\d\d|reponses par pod' }) + $bilan |
        Out-File -Encoding utf8 -Append "reports\experience_$Nom.txt"
    Write-Host "$Nom -> $Image : $bilan"
}
function Set-Deployment([string] $Fichier, [string] $Image) {     # applique un manifeste, attend qu'il soit stable
    kubectl apply -f $Fichier 2>&1 | Out-Null
    kubectl set image deployment/fraude-api api=$Image 2>&1 | Out-Null
    kubectl rollout status deployment/fraude-api --timeout=120s 2>&1 | Out-Null
    Start-Sleep 8
}
Remove-Item reports\experience_*.txt -ErrorAction SilentlyContinue

# --- Question 5 : Service dont le selector ne designe aucun pod
& {
    "PS> kubectl apply -f experiences/service-mauvais-selector.yaml"; kubectl apply -f experiences/service-mauvais-selector.yaml
    Start-Sleep 3
    "PS> kubectl get pods -l app=fraude --no-headers   # pods portant l'etiquette du selector"; kubectl get pods -l app=fraude --no-headers
    "PS> kubectl get endpointslices -l kubernetes.io/service-name=fraude-api-mauvais"; kubectl get endpointslices -l kubernetes.io/service-name=fraude-api-mauvais
    "PS> kubectl get endpointslices -l kubernetes.io/service-name=fraude-api       # le bon Service"; kubectl get endpointslices -l kubernetes.io/service-name=fraude-api
    $code = "import urllib.request as u, sys`nfor h in ('fraude-api-mauvais', 'fraude-api'):`n    try: print(h, '->', u.urlopen('http://' + h + '/health', timeout=3).read().decode())`n    except Exception as e: print(h, '-> ERREUR :', e)"
    "PS> # appel des deux Services depuis un pod du cluster"
    kubectl run testsvc --rm -i --restart=Never --image=fraude-api:1.0 -- python -c $code
    "PS> kubectl delete -f experiences/service-mauvais-selector.yaml"; kubectl delete -f experiences/service-mauvais-selector.yaml
} 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'All commands and output|try pressing enter' } | Out-File -Encoding utf8 reports\experience_q5_selector.txt
Write-Host 'q5 : selector ecrit'

# --- Question 7 : mises a jour avec et sans preStop, trois passages chacune
Set-Deployment 'fraude-api\k8s\deployment.yaml' 'fraude-api:2.0'
foreach ($im in 'fraude-api:1.0', 'fraude-api:2.0', 'fraude-api:1.0') { Invoke-MiseAJour 'q7_avec_prestop' $im 40; Start-Sleep 8 }
Set-Deployment 'experiences\deployment-sans-prestop.yaml' 'fraude-api:2.0'
foreach ($im in 'fraude-api:1.0', 'fraude-api:2.0', 'fraude-api:1.0') { Invoke-MiseAJour 'q7_sans_prestop' $im 40; Start-Sleep 8 }

# --- Question 6 : la version en panne 2.1, sans readinessProbe
Set-Deployment 'experiences\deployment-sans-readiness.yaml' 'fraude-api:2.0'
Invoke-MiseAJour 'q6_sans_readiness' 'fraude-api:2.1' 60 40
kubectl rollout undo deployment/fraude-api 2>&1 | Out-Null
kubectl rollout status deployment/fraude-api --timeout=120s 2>&1 | Out-Null

# --- Retour au Deployment de l'enonce (version 2.0, comme apres le retour arriere)
Set-Deployment 'fraude-api\k8s\deployment.yaml' 'fraude-api:2.0'
Write-Host 'termine : Deployment de l enonce reapplique'
