"""Ecrit bilan-tp10.md et CR_TP10.html a partir des sorties reelles de reports/ et des captures/.
Le PDF est ensuite produit par Edge : voir la fin de run_tp10.ps1 ou la commande dans le README.
Usage : python faire_compte_rendu.py"""
import html, re
from pathlib import Path

RACINE = Path(__file__).parent
R, C = RACINE / 'reports', RACINE / 'captures'
lire = lambda n: (R / n).read_text(encoding='utf-8-sig', errors='replace')
CHARGE = r'(\d+) requetes, (\d+) clients : (\d+) req/s, mediane ([\d.]+) ms, p95 ([\d.]+) ms'


def mesures(fichier):
    return [dict(rs=int(m[2]), med=float(m[3]), p95=float(m[4])) for m in re.findall(CHARGE, lire(fichier))]


def codes(texte, code):
    m = re.search(rf'HTTP {code} : (\d+)', texte)
    return int(m.group(1)) if m else 0


une, lent = mesures('etape06_chargement.txt')[:2]
w1, w2 = mesures('etape07_processus.txt')[:2]
rapport = lent['med'] / une['med']
dico = lire('etape10_dictionnaire.txt')
essais = int(re.search(r'CLE TROUVEE en (\d+) essais', dico).group(1))
pieges = lire('etape12_entrees_piegees.txt').split('Version securisee')
b200, b500, s422 = pieges[0].count('-> 200'), pieges[0].count('-> 500'), pieges[1].count('-> 422')
inon = lire('etape13_inonder.txt').split('Version securisee')
ib200, is200, is429 = codes(inon[0], 200), codes(inon[1], 200), codes(inon[1], 429)
err = [int(x) for x in re.findall(r'HTTP \d+ - (\d+) caracteres', lire('etape14_erreurs.txt'))]
tests = re.search(r'(\d+) passed in ([\d.]+)s', lire('etape05_pytest.txt'))
journal = lire('etape16_journal.txt')
nb_cle_journal = re.search(r'(\d+) lignes contiennent la cle', journal)
nb_cle_journal = nb_cle_journal.group(1) if nb_cle_journal else '?'


def ms(d):
    return f"{d['rs']} | {d['med']:.1f} ms | {d['p95']:.1f} ms"


# ------------------------------------------------------------------ bilan (format de l'enonce)
bilan = f"""# TP 10 - Bilan

## Mesures (etapes 6 et 7)
| Mesure                          | req/s | mediane | p95 |
|---------------------------------|-------|---------|-----|
| Modele charge une seule fois    | {ms(une)} |
| Modele recharge a chaque appel  | {ms(lent)} |
| 1 processus, 20 clients         | {ms(w1)} |
| 2 processus, 20 clients         | {ms(w2)} |

Rapport des medianes (etape 6) : {rapport:.1f} fois plus lent quand le modele est recharge a chaque requete.

## Securite (etapes 9 a 16)
| Pratique             | Attaque            | Brouillon | Version securisee |
|----------------------|--------------------|-----------|-------------------|
| 1 HTTPS              | espion             | cle `admin` et dossier lus en clair | octets chiffres (TLS), rien de lisible |
| 2 Cle d'API          | dictionnaire       | cle trouvee en {essais} essais | 14 essais, 14 refus 401 |
| 3 Secrets            | docker history     | cle lisible (history + printenv) | aucune cle dans l'image |
| 4 Validation         | entrees piegees    | {b200} acceptes (200), {b500} plantages (500) | {s422}/6 refuses (422) |
| 5 Limite de debit    | 100 requetes       | {ib200} x 200 | {is200} x 200, {is429} x 429 |
| 6 Erreurs discretes  | montant = abc      | 500 + trace de {err[0]} caracteres | 422 de {err[1]} caracteres |
| 7 Sans privileges    | touch dans models/ | root : faux modele depose | app : Permission denied |
| 8 Journal            | lecture des logs   | cle et dossier client ({nb_cle_journal} lignes) | id, version, proba, duree ; 401/422/429 visibles |
"""
(RACINE / 'bilan-tp10.md').write_text(bilan, encoding='ascii', errors='replace')

# ------------------------------------------------------------------ compte rendu HTML
def pre(fichier, debut=None, fin=None):
    lignes = lire(fichier).splitlines()[debut:fin]
    return '<pre>' + html.escape('\n'.join(lignes)) + '</pre>'


def capture(nom, legende):
    if not (C / nom).exists():
        return ''
    return f'<figure><img src="captures/{nom}"><figcaption>{legende}</figcaption></figure>'


def tableau(lignes, entetes):
    t = '<table><tr>' + ''.join(f'<th>{h}</th>' for h in entetes) + '</tr>'
    for l in lignes:
        t += '<tr>' + ''.join(f'<td>{c}</td>' for c in l) + '</tr>'
    return t + '</table>'


secu = [('1 HTTPS', 'espion sur le r&eacute;seau', 'cl&eacute; <code>admin</code> et dossier lus en clair', 'octets chiffr&eacute;s (TLS)'),
        ('2 Cl&eacute; d&#39;API', 'dictionnaire (14 cl&eacute;s)', f'cl&eacute; trouv&eacute;e en {essais} essais', '14 refus 401'),
        ('3 Secrets', 'docker history / printenv', 'cl&eacute; <code>k3y-ex3mple-2026</code> lisible', 'aucune cl&eacute; dans l&#39;image'),
        ('4 Validation', '6 entr&eacute;es pi&eacute;g&eacute;es', f'{b200} accept&eacute;es (200), {b500} plantages (500)', f'{s422}/6 refus&eacute;es (422)'),
        ('5 Limite de d&eacute;bit', '100 requ&ecirc;tes', f'{ib200} &times; 200', f'{is200} &times; 200, {is429} &times; 429'),
        ('6 Erreurs discr&egrave;tes', 'montant = abc', f'500 + trace de {err[0]} caract&egrave;res', f'422 de {err[1]} caract&egrave;res'),
        ('7 Sans privil&egrave;ges', 'touch dans models/', 'root : faux mod&egrave;le d&eacute;pos&eacute;', 'app : Permission denied'),
        ('8 Journal', 'lecture des journaux', 'cl&eacute; et dossier du client', 'id, version, proba, dur&eacute;e')]

doc = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Compte rendu TP 10</title>
<style>
@page {{ size: A4; margin: 16mm 15mm; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; color: #1d2433; line-height: 1.45; }}
header {{ background: #1b2a4a; color: #fff; padding: 18px 22px; border-radius: 6px; }}
header h1 {{ margin: 0 0 4px; font-size: 19pt; }} header p {{ margin: 0; color: #b9c6e0; }}
h2 {{ color: #1b2a4a; border-bottom: 2px solid #1b2a4a; padding-bottom: 3px; margin-top: 26px; page-break-after: avoid; }}
h3 {{ color: #2d4a80; margin: 16px 0 6px; page-break-after: avoid; }}
table {{ border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9.5pt; page-break-inside: avoid; }}
th, td {{ border: 1px solid #c8d1e0; padding: 4px 7px; text-align: left; vertical-align: top; }}
th {{ background: #e8edf6; }}
pre {{ background: #f4f6fa; border: 1px solid #dde3ee; padding: 7px 9px; font-size: 8.2pt; white-space: pre-wrap;
      word-break: break-all; page-break-inside: avoid; }}
code {{ background: #eef1f7; padding: 0 3px; border-radius: 3px; font-size: 9pt; }}
figure {{ margin: 10px 0; page-break-inside: avoid; }} figure img {{ width: 100%; border: 1px solid #333; }}
figcaption {{ font-size: 9pt; color: #555; text-align: center; margin-top: 3px; }}
.note {{ background: #fff6e5; border-left: 4px solid #e0a020; padding: 6px 10px; margin: 8px 0; }}
.q {{ page-break-inside: avoid; margin-bottom: 10px; }} .q b {{ color: #1b2a4a; }}
</style></head><body>
<header><h1>Compte rendu &mdash; TP 10</h1>
<p>Construire, d&eacute;ployer et s&eacute;curiser l'API REST du mod&egrave;le &middot; MLOps, partie 8 &middot; Doae Malak Moumen</p></header>

<h2>1. Contexte et environnement</h2>
<p>Le TP est r&eacute;alis&eacute; dans <code>tp10-mlops/tp10-api</code> avec le mod&egrave;le du TP 8
(<code>models/model.pkl</code>, for&ecirc;t al&eacute;atoire, md5 <code>5bfb2ca0&hellip;</code>, scikit-learn 1.9.1).
Toutes les sorties ci-dessous ont &eacute;t&eacute; obtenues r&eacute;ellement par le script <code>run_tp10.ps1</code>,
qui rejoue les 17 &eacute;tapes et enregistre chaque r&eacute;sultat dans <code>reports/</code>.
Fil rouge v&eacute;rifi&eacute; : le dossier de Mme Benali donne toujours <b>0,8899</b>.</p>
<div class="note"><b>Adaptations locales.</b> (1) Le port 8000 est d&eacute;j&agrave; occup&eacute; sur la machine par un autre
conteneur Docker ; l'API locale des &eacute;tapes 2 &agrave; 7 &eacute;coute donc sur <b>8010</b>. Les autres ports sont ceux de
l'&eacute;nonc&eacute; (5000, 8001, 8443, 9001, 9443, 8081, 8082). (2) Windows Smart App Control a bloqu&eacute; une DLL de
pandas 3.1.2 ; l'environnement local utilise pandas 3.0.6 (m&ecirc;me r&eacute;sultat 0,8899).
(3) Sous Windows, <code>localhost</code> essaie d'abord IPv6 (<code>::1</code>) alors qu'uvicorn n'&eacute;coute qu'en IPv4 :
chaque nouvelle connexion perdait environ 2 s (m&eacute;diane mesur&eacute;e 2 291 ms contre 211 ms). Les appels utilisent donc
<code>127.0.0.1</code>, que le certificat trustme couvre aussi. (4) Le premier build Docker a &eacute;chou&eacute; apr&egrave;s
2 h 20 sur des erreurs DNS dans le conteneur (paquet corrompu, empreinte non conforme), comme au TP 9. Les Dockerfiles
reprennent donc la ligne <code>pip install --timeout 180 --retries 10</code> et le <code>requirements.txt</code> du TP 9
(fastapi 0.162.0, pandas 3.1.0 au lieu de 0.162.2 et 3.1.1) : la couche des biblioth&egrave;ques est r&eacute;utilis&eacute;e
depuis le cache, sans r&eacute;seau. Le reste des Dockerfiles est celui de l'&eacute;nonc&eacute;.</div>

<h2>2. Partie A &mdash; Flask contre FastAPI (&eacute;tape 2)</h2>
{capture('c1_etape02_flask_vs_fastapi.png', 'Capture 1 &ndash; montant=abc : Flask r&eacute;pond 500 (page HTML), FastAPI 422 (JSON, champ fautif)')}
<p>Pour la m&ecirc;me erreur du client, Flask plante (500, page HTML g&eacute;n&eacute;rique) alors que FastAPI valide le corps
avec le sch&eacute;ma Pydantic et renvoie 422 en JSON en d&eacute;signant <code>loc: ["body","montant"]</code>.
Flask affiche aussi l'avertissement &laquo; This is a development server &raquo;.</p>

<h2>3. Partie B &mdash; L'API en six &eacute;tapes</h2>
<h3>&Eacute;tape 4 &mdash; codes HTTP</h3>
{pre('etape04_codes_http.txt', -17)}
{tableau([('200', 'succ&egrave;s : sant&eacute;, infos du mod&egrave;le, pr&eacute;diction 0,8899'),
          ('422', 'donn&eacute;es refus&eacute;es par le sch&eacute;ma (montant &le; 0, champ <code>pays</code> inconnu)'),
          ('405', 'bonne adresse, mauvaise m&eacute;thode (GET sur /v1/predict)'),
          ('404', 'adresse inconnue (l&#39;ancienne route /predict n&#39;existe plus)')], ['Code', 'Signification'])}
<h3>&Eacute;tape 5 &mdash; tests</h3>
<p><b>{tests.group(1)} tests passent</b> en {tests.group(2)} s (sant&eacute;, Mme Benali = 0,8899, montant n&eacute;gatif,
champ manquant, champ inconnu).</p>
<h3>&Eacute;tapes 6 et 7 &mdash; mesures</h3>
{tableau([('Mod&egrave;le charg&eacute; une seule fois (200 req, 1 client)', une['rs'], f"{une['med']:.1f} ms", f"{une['p95']:.1f} ms"),
          ('Mod&egrave;le recharg&eacute; &agrave; chaque appel (200 req, 1 client)', lent['rs'], f"{lent['med']:.1f} ms", f"{lent['p95']:.1f} ms"),
          ('1 processus, 20 clients (400 req)', w1['rs'], f"{w1['med']:.1f} ms", f"{w1['p95']:.1f} ms"),
          ('2 processus, 20 clients (400 req)', w2['rs'], f"{w2['med']:.1f} ms", f"{w2['p95']:.1f} ms")],
         ['Mesure', 'req/s', 'm&eacute;diane', 'p95'])}
<p>Recharger le mod&egrave;le (8 Mo) &agrave; chaque requ&ecirc;te rend la m&eacute;diane <b>{rapport:.1f} fois</b> plus
&eacute;lev&eacute;e. Avec 2 processus, le d&eacute;bit passe de {w1['rs']} &agrave; {w2['rs']} req/s.</p>

<h2>4. Partie C &mdash; 8 attaques, 8 protections</h2>
<h3>Pratique 1 &mdash; HTTPS (&eacute;tape 9)</h3>
{capture('c2_etape09_espion_http.png', 'Capture 2 &ndash; en HTTP, l&#39;espion lit la cl&eacute; X-API-Key: admin et le dossier du client')}
{capture('c3_etape09_espion_https.png', 'Capture 3 &ndash; en HTTPS, l&#39;espion ne voit que des octets chiffr&eacute;s ; le client re&ccedil;oit 0,8899')}
<h3>Pratique 2 &mdash; cl&eacute; d'API (&eacute;tape 10)</h3>
{capture('c4_etape10_dictionnaire.png', f'Capture 4 &ndash; brouillon : cl&eacute; trouv&eacute;e en {essais} essais ; version s&eacute;curis&eacute;e : 14 &eacute;checs')}
<h3>Pratique 3 &mdash; secrets (&eacute;tape 11)</h3>
{pre('etape11_secrets.txt')}
<h3>Pratique 4 &mdash; validation (&eacute;tape 12)</h3>
{pre('etape12_entrees_piegees.txt')}
<h3>Pratique 5 &mdash; limite de d&eacute;bit (&eacute;tape 13)</h3>
{pre('etape13_inonder.txt')}
<h3>Pratique 6 &mdash; erreurs discr&egrave;tes (&eacute;tape 14)</h3>
{pre('etape14_erreurs.txt')}
<h3>Pratique 7 &mdash; conteneur sans privil&egrave;ges (&eacute;tape 15)</h3>
{capture('c5_etape15_conteneurs.png', 'Capture 5 &ndash; whoami et touch : root &eacute;crit dans models/, app re&ccedil;oit Permission denied')}
<h3>Pratique 8 &mdash; journal (&eacute;tape 16)</h3>
{pre('etape16_journal.txt')}

<h2>5. Bilan</h2>
{tableau(secu, ['Pratique', 'Attaque', 'Brouillon', 'Version s&eacute;curis&eacute;e'])}

<h2>6. R&eacute;ponses aux questions</h2>
<div class="q"><b>1. Flask 500 ou FastAPI 422 : lequel aide le d&eacute;veloppeur client ?</b><br>
FastAPI. Le code 422 dit que <i>la requ&ecirc;te du client</i> est en cause (famille 4xx) et non le serveur ; le corps JSON
indique le champ fautif (<code>body.montant</code>), le type d'erreur (<code>float_parsing</code>) et la valeur re&ccedil;ue
(<code>"abc"</code>). Le d&eacute;veloppeur corrige sans rien demander. Le 500 de Flask fait croire &agrave; une panne du serveur
et renvoie une page HTML g&eacute;n&eacute;rique, sans indice exploitable par un programme.</div>

<div class="q"><b>2. Diff&eacute;rence entre 404, 405 et 422 (&eacute;tape 4).</b><br>
<b>404 Not Found</b> : l'adresse n'existe pas (<code>/predict</code> a &eacute;t&eacute; remplac&eacute;e par <code>/v1/predict</code>).
<b>405 Method Not Allowed</b> : l'adresse existe mais pas pour cette m&eacute;thode (GET au lieu de POST).
<b>422 Unprocessable Content</b> : adresse et m&eacute;thode correctes, mais le contenu viole le sch&eacute;ma
(<code>montant=-5</code> sous la borne <code>gt=0</code>, champ <code>pays</code> interdit par <code>extra="forbid"</code>).
Le 404 et le 405 sont d&eacute;cid&eacute;s par le routage, le 422 par la validation.</div>

<div class="q"><b>3. M&eacute;dianes de l'&eacute;tape 6, tests et main_lent.py.</b><br>
M&eacute;diane {une['med']:.1f} ms (mod&egrave;le charg&eacute; une fois) contre {lent['med']:.1f} ms (recharg&eacute; &agrave; chaque
requ&ecirc;te) : rapport &asymp; <b>{rapport:.1f}</b>. Les cinq tests passent quand m&ecirc;me car ce sont des tests
<i>fonctionnels</i> : ils v&eacute;rifient les codes et la valeur 0,8899, que la version lente renvoie aussi. Aucun ne mesure le temps.
Un <b>test de performance</b> l'aurait d&eacute;tect&eacute; : un test qui envoie N requ&ecirc;tes et exige une latence m&eacute;diane
ou p95 sous un seuil (par exemple p95 &lt; 100 ms), ou un test de charge en int&eacute;gration continue avec <code>tests/charge.py</code>.</div>

<div class="q"><b>4. D&eacute;bits de l'&eacute;tape 7 et limite de d&eacute;bit avec --workers 2.</b><br>
{w1['rs']} req/s avec 1 processus, {w2['rs']} req/s avec 2 processus (20 clients simultan&eacute;s). Avec 2 processus, la limite
de 60 requ&ecirc;tes par minute n'est <b>plus respect&eacute;e exactement</b> : le compteur <code>appels</code> est un dictionnaire
en m&eacute;moire, propre &agrave; chaque processus. Chaque worker compte s&eacute;par&eacute;ment, et selon la r&eacute;partition des
connexions un client peut obtenir jusqu'&agrave; 2 &times; 60 = 120 r&eacute;ponses par minute. Il faut un compteur partag&eacute;
(Redis) ou une limite appliqu&eacute;e en amont (passerelle, Nginx).</div>

<div class="q"><b>5. Une cl&eacute; de 43 caract&egrave;res aurait-elle &eacute;t&eacute; prot&eacute;g&eacute;e en HTTP ?</b><br>
Non. L'espion lit l'en-t&ecirc;te <code>X-API-Key</code> en clair, quelle que soit sa longueur, et peut la rejouer
imm&eacute;diatement. La force de la cl&eacute; prot&egrave;ge contre la devinette (&eacute;tape 10), pas contre l'&eacute;coute.
Il faut toujours combiner une <b>cl&eacute; forte</b> (authentification) et <b>HTTPS</b> (confidentialit&eacute; du transport),
plus une bonne garde du secret (pratique 3).</div>

<div class="q"><b>6. Les 401 ne sont pas compt&eacute;s par limiter_debit : quelle protection ?</b><br>
Limiter <b>aussi les &eacute;checs d'authentification, par adresse IP</b> : par exemple une d&eacute;pendance qui compte les 401 par IP
et r&eacute;pond 429 (ou bloque l'IP quelques minutes) au-del&agrave; de 5 ou 10 &eacute;checs par minute, avec un d&eacute;lai croissant.
En production, on le fait dans une passerelle ou un WAF (limite par IP, fail2ban), avec une alerte sur le taux de 401.
La cl&eacute; al&eacute;atoire de 256 bits rend de toute fa&ccedil;on la recherche exhaustive impossible ; la limite emp&ecirc;che
surtout la saturation et rend l'attaque visible.</div>

<div class="q"><b>7. Pourquoi .env est-il dans .gitignore et dans .dockerignore ? O&ugrave; placer la cl&eacute; en production ?</b><br>
Ce sont deux canaux de fuite diff&eacute;rents. <code>.gitignore</code> emp&ecirc;che la cl&eacute; d'entrer dans l'historique Git
(clon&eacute;, pouss&eacute;, et dont on ne l'efface plus vraiment). <code>.dockerignore</code> emp&ecirc;che <code>COPY</code> de
l'embarquer dans une couche de l'image, que <code>docker history</code>, <code>docker save</code> ou un registre exposent &agrave;
quiconque r&eacute;cup&egrave;re l'image. En production, la cl&eacute; vient d'un <b>coffre &agrave; secrets</b> (HashiCorp Vault,
AWS Secrets Manager, Azure Key Vault, Secret Kubernetes) et est inject&eacute;e au d&eacute;marrage en variable d'environnement
ou en fichier mont&eacute;, jamais dans le code ni dans l'image.</div>

<div class="q"><b>8. Pourquoi une probabilit&eacute; pour nuit = 7 est-elle plus dangereuse qu'une erreur 500 ?</b><br>
Une 500 est visible : le client sait que sa requ&ecirc;te a &eacute;chou&eacute;, l'erreur appara&icirc;t dans le journal et la supervision.
Une r&eacute;ponse 200 avec une probabilit&eacute; calcul&eacute;e sur une valeur impossible est une <b>erreur silencieuse</b> :
le mod&egrave;le extrapole hors de son domaine d'entra&icirc;nement, la r&eacute;ponse a l'air valide et sera utilis&eacute;e pour
une d&eacute;cision (bloquer ou laisser passer une transaction). Personne ne s'en aper&ccedil;oit, et un attaquant peut s'en
servir pour sonder le mod&egrave;le et trouver des entr&eacute;es qui &eacute;chappent &agrave; la d&eacute;tection.</div>

<div class="q"><b>9. Pratiques assur&eacute;es par le code ou par le d&eacute;ploiement.</b><br>
{tableau([('Code de l&#39;API', '2 cl&eacute; d&#39;API (APIKeyHeader, compare_digest) ; 4 validation (sch&eacute;ma Pydantic) ; '
           '5 limite de d&eacute;bit (limiter_debit) ; 6 erreurs discr&egrave;tes (pas de debug=True) ; 8 journal sans donn&eacute;es personnelles'),
          ('D&eacute;ploiement', '1 HTTPS (certificat sur uvicorn, ou Nginx/passerelle devant l&#39;API) ; '
           '3 secrets (.env, .dockerignore, coffre &agrave; secrets) ; 7 conteneur sans privil&egrave;ges (USER app dans le Dockerfile)')],
         ['Responsable', 'Pratiques'])}
Plusieurs sont partag&eacute;es : la limite de d&eacute;bit et la lecture du secret dans l'environnement sont dans le code, mais en
production elles reposent aussi sur la passerelle (compteur partag&eacute;) et sur le coffre ; l'exploitation du journal (alertes
sur 401/422/429) rel&egrave;ve de la supervision.</div>

<h2>7. Livrables</h2>
<ul>
<li><code>tp10-api/</code> commit&eacute; dans Git, sans <code>.env</code>, <code>certs</code> ni <code>.venv</code>.</li>
<li><code>bilan-tp10.md</code> compl&eacute;t&eacute; avec les mesures r&eacute;elles.</li>
<li>Captures : <code>captures/c1</code> &agrave; <code>c5</code> (&eacute;tapes 2, 9, 10, 15), produites &agrave; partir des sorties
r&eacute;elles de <code>reports/</code>.</li>
<li>Mesures et sorties enregistr&eacute;es dans MLflow, exp&eacute;rience <code>tp10-api-securite</code>.</li>
</ul>
</body></html>"""
(RACINE / 'CR_TP10.html').write_text(doc, encoding='utf-8')
print('bilan-tp10.md et CR_TP10.html ecrits')
