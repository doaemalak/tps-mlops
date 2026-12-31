"""Compte rendu : une réponse par question, chiffres lus dans rapports/ -> compte_rendu/CR_AmiZik.html (puis PDF par Edge)."""
import html
import json
import subprocess
from pathlib import Path

import pandas as pd

R = Path(__file__).resolve().parents[1]
RA = R / "rapports"


def j(nom, ref=None):
    if ref:                                   # l'état de juin 2026, relu dans Git
        return json.loads(subprocess.run(["git", "show", f"{ref}:rapports/{nom}.json"], cwd=R, capture_output=True, encoding="utf-8").stdout)
    return json.loads((RA / f"{nom}.json").read_text(encoding="utf-8"))


JUIN = subprocess.run(["git", "log", "--format=%h", "--grep=Phase F : premier champion", "-1"], cwd=R, capture_output=True, text=True).stdout.strip()
val, dec, met, par, fla, ora, exp = (j(n, JUIN) for n in ("validation", "decoupage", "metriques", "partage", "flaml", "orange", "exploration"))
fui, sha = j("fuite_aleatoire", JUIN), j("shap", JUIN)
hist = [h for h in j("historique_mensuel")]
surv = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((RA / "surveillance").glob("*.json"))}
fr = lambda x, n=3: "–" if x is None else f"{x:.{n}f}".replace(".", ",")
pc = lambda x, n=1: f"{100 * x:.{n}f} %".replace(".", ",")
preuve = lambda n: "<pre>" + html.escape((RA / "preuves" / f"{n}.txt").read_text(encoding="utf-8").strip()) + "</pre>"
img = lambda n, leg, d="captures": f'<figure><img src="../{d}/{n}.png"><figcaption>{leg}</figcaption></figure>'


def tab(entetes, lignes):
    return ("<table><tr>" + "".join(f"<th>{e}</th>" for e in entetes) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in lignes) + "</table>")


def git(*a):
    return subprocess.run(["git", *a], cwd=R, capture_output=True, encoding="utf-8").stdout


r = met["resultats"]
ch = met["choisi_sur_validation"]
pop, best, amis = r["popularite"]["test"], r[ch]["test"], r["amis"]["test"]
S, V = dec["test"], dec["validation"]
readme = (R / "README.md").read_text(encoding="utf-8")
fiche = [l.split(". ", 1)[1] for l in readme.split("## Fiche de cadrage")[1].split("##")[0].strip().splitlines()]
import re  # noqa: E402

md = lambda s: re.sub(r"`([^`]+)`", r"<code>\1</code>", re.sub(r"\*(.+?)\*", r"<em>\1</em>", re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)))
m = fui["meme_verite_recall_20"]
imp = list(par["importance_permutation_auc"].items())[:3]
defauts = [(k.replace("_", " "), d["nombre"], pc(d["part"], 2), d["traitement"]) for k, d in val["defauts"].items()]
promus = [h for h in hist if h["verdict"] == "promu" and h["champion"] is not None]

sections = f"""
<h2>Phase A</h2>
<h3>A1. Fiche de cadrage, décision, trace dans les données</h3><ol>{''.join(f'<li>{md(x)}</li>' for x in fiche)}</ol>
<p>L'utilisateur décide <strong>quoi lancer maintenant</strong>. On le voit dans <code>interactions.csv</code> : une ligne par lecture, avec sa <code>source</code>, son <code>taux_completion</code> et <code>aime</code>. Une bonne recommandation donne une première lecture terminée à 60 % ou plus, ou aimée.</p>
<h3>A2. Ce qui n'entre jamais dans Git</h3>
<p>Les CSV et les modèles vont dans le stockage DVC (Git garde <code>amizik.dvc</code>, <code>data/raw.dvc</code>, <code>dvc.lock</code>) ; les runs et le registre dans <code>mlflow.db</code> et <code>mlartifacts/</code> ; les secrets dans <code>.env</code> ; <code>.venv</code> se recrée avec <code>requirements.txt</code>.</p>
<pre>{html.escape(git('log', '--graph', '--oneline', '-24', JUIN))}</pre>

<h2>Phase B</h2>
<h3>B1. Le .dvc, le tag et ce que contient Git</h3>
<pre>$ git show data-2026-06:data/raw.dvc
{git('show', 'data-2026-06:data/raw.dvc')}
$ git ls-tree -r --name-only data-2026-06 | grep -E "data|amizik"
{git('ls-tree', '-r', '--name-only', 'data-2026-06', 'data', 'amizik.dvc')}</pre>
<p>Git ne contient que l'empreinte md5 du dossier, sa taille et son nombre de fichiers. <code>git checkout data-2026-06</code> puis <code>dvc checkout</code> remettent les CSV exacts de juin.</p>
<h3>B2. Rapport de validation (base au 30/06/2026, {val['interactions_brutes']} lectures reçues, {val['interactions_propres']} gardées)</h3>
{tab(['Défaut', 'Nombre', 'Part', 'Traitement'], defauts)}
<p>Les durées impossibles viennent d'une saisie 10 fois trop grande : le taux de complétion de ces lignes, lui, est juste, donc on corrige au lieu de supprimer. {val['interets_non_declares']} utilisateurs n'ont déclaré aucun centre d'intérêt : ce n'est pas une erreur, le recommandeur a un repli. Le seuil est contrôlé sur le total <em>et</em> sur le dernier mois, pour qu'un mois abîmé ne se noie pas dans l'historique.</p>
<h3>B3. Trois constats dans Orange</h3>
<p>1. <strong>Les partages d'amis plaisent le plus</strong> : {pc(exp['sources']['partage_ami']['part_aime'])} de « J'aime », contre {pc(exp['sources']['tendances']['part_aime'])} pour les tendances.</p>{img('orange_aime_par_source', "Part de « J'aime » par source (Bar Plot)")}
<p>2. <strong>Le fil d'amis est déjà la 2<sup>e</sup> source</strong> ({pc(exp['sources']['fil_amis']['part_lectures'])} des lectures), alors que les partages, les plus aimés, n'en font que {pc(exp['sources']['partage_ami']['part_lectures'])}.</p>{img('orange_sources', "Lectures par source, coupées par « J'aime » (Distributions)")}
<p>3. <strong>Tout le monde a des amis</strong> : {fr(exp['amis_par_utilisateur']['mediane'], 0)} en médiane, {exp['amis_par_utilisateur']['max']} au plus, personne n'en a aucun. Le signal social couvre donc toute la base.</p>{img('orange_amis', "Nombre d'amis par utilisateur (Distributions)")}
<p>Déduction : le signal « amis » doit peser lourd, et la popularité seule est le plus mauvais guide. Attention, c'est une corrélation : on reçoit surtout d'un ami ce qui a des chances de plaire.</p>

<h2>Phase C</h2>
<h3>C1. Dates et taille de la vérité</h3>
{tab(['', 'Historique', 'Test', 'Utilisateurs', 'Contenus', 'Paires', 'Moyenne'], [
 ['Validation (choix du réglage)', f"{V['historique_debut']} → {V['historique_fin']}", f"{V['test_debut']} → {V['test_fin']}", V['utilisateurs'], V['contenus'], V['paires'], fr(V['moyenne_par_utilisateur'], 2)],
 ['<strong>Test</strong>', f"{S['historique_debut']} → {S['historique_fin']}", f"{S['test_debut']} → {S['test_fin']}", S['utilisateurs'], S['contenus'], S['paires'], fr(S['moyenne_par_utilisateur'], 2)]])}
<p>{S['utilisateurs_actifs']} utilisateurs déjà inscrits sont actifs en juin ; {S['utilisateurs']} ont au moins un contenu à retrouver. Écartées : {S['paires_deja_lues_ecartees']} paires déjà lues et {S['paires_publiees_pendant_le_mois_ecartees']} paires sur des contenus mis en ligne en juin, qu'aucun modèle ne pouvait proposer au 1<sup>er</sup> juin. Les compter baisserait le Recall de toutes les méthodes.</p>
<h3>C2. La popularité, et pourquoi le Recall@20</h3>
{tab(['Recall@20', 'Precision@10', 'NDCG@10', 'Couverture', 'Recall@20 récents'], [[fr(pop['recall_20']), fr(pop['precision_10']), fr(pop['ndcg_10']), pc(pop['couverture']), f"{fr(pop['recall_20_recents'])} ({pop['nb_recents']} utilisateurs)"]])}
<p>L'exactitude ne dit rien ici : sur près de 1 800 contenus, un utilisateur en apprécie environ {fr(S['moyenne_par_utilisateur'], 0)}. Un modèle qui répond toujours « non » aurait plus de 99 % d'exactitude sans rien recommander. Le Recall@20 mesure ce qui compte : parmi ce qu'il allait aimer, combien se trouvait dans les 20 titres montrés.</p>
<h3>C3. Découper au hasard</h3>
<p>Avec un tirage au hasard du même volume, {pc(fui['part_test_avec_futur_dans_apprentissage'])} des lectures de test ont, dans l'apprentissage, une lecture <em>postérieure</em> du même utilisateur. Pour isoler l'effet, on cache une moitié de juin et on compare, <strong>sur la même vérité</strong>, un modèle arrêté au 31 mai et un modèle qui voit l'autre moitié de juin :</p>
{tab(['Méthode', 'Sans futur', 'Avec futur', 'Gain fictif'], [[n, fr(m[n]['sans_futur']), fr(m[n]['avec_futur']), f"+{100 * (m[n]['avec_futur'] / m[n]['sans_futur'] - 1):.0f} %"] for n in ('popularite', 'amis', 'gouts', 'collaboratif', ch)])}
<p>« Amis » est le plus gonflé : il voit ce que les amis écoutent <em>pendant</em> le mois à prédire. Ce gain disparaît en production. Point à noter : le tirage au hasard sur toute la période donne à {ch} un Recall@20 de {fr(fui['recall_20'][ch])}, proche des {fr(best['recall_20'])} honnêtes. La vérité y est différente (neuf mois mélangés), donc les deux chiffres ne se comparent pas : la fuite ne se voit pas forcément au score.</p>

<h2>Phase D</h2>
<h3>D1. Les runs (test : juin 2026)</h3>
{tab(['Méthode', 'Poids', 'Recall@20 mai', 'Recall@20 juin', 'NDCG@10', 'Couverture', 'Verdict'], [[('<strong>%s</strong>' % n if n == ch else n), ' '.join(f'{k} {v}' for k, v in P.items()), fr(r[n]['validation']['recall_20']), fr(r[n]['test']['recall_20']), fr(r[n]['test']['ndcg_10']), pc(r[n]['test']['couverture']), r[n]['verdict'].replace('_', ' ')] for n, P in __import__('yaml').safe_load(git('show', JUIN + ':params.yaml'))['reglages'].items()])}
<p>Seuil : {fr(pop['recall_20'])} + 0,02 = {fr(met['seuil_promotion'])}. Le réglage est <strong>choisi sur mai</strong> ({ch}), puis jugé sur juin. <code>hybride_perso</code> fait un peu mieux en juin ({fr(r['hybride_perso']['test']['recall_20'])}), mais le choisir pour cela reviendrait à régler le modèle sur l'examen.</p>{img('mlflow_runs', 'Les runs dans MLflow')}
<h3>D2. « Amis » contre la popularité</h3>
<p>Oui : {fr(amis['recall_20'])} contre {fr(pop['recall_20'])}. Pour les {pop['nb_recents']} inscrits récents, l'écart est plus net : {fr(amis['recall_20_recents'])} contre {fr(pop['recall_20_recents'])}. Un nouvel inscrit a peu d'historique, donc les goûts et le filtrage collaboratif manquent de matière ({fr(r['collaboratif']['test']['recall_20_recents'])} pour ce dernier), mais ses amis, eux, ont un passé. Avec {pop['nb_recents']} utilisateurs, ces chiffres varient beaucoup d'un mois à l'autre.</p>
<h3>D3. Couverture</h3>
<p>{ch} recommande au moins une fois {pc(best['couverture'])} du catalogue ({round(best['couverture'] * 1790)} contenus sur 1 790), contre {pc(pop['couverture'])} pour la popularité. Ne montrer que le populaire enferme : ces titres sont lus parce qu'on les montre, puis montrés parce qu'ils sont lus. Les nouveautés et les petits créateurs restent invisibles, et tout le monde voit la même page. Notre modèle garde ce défaut en partie : un contenu sans aucune lecture le mois précédent n'est jamais proposé par « goûts ».</p>
<h3>D4. dvc dag et reproduction</h3>{preuve('dvc_dag')}{preuve('clone_neuf')}

<h2>Phase E</h2>
<h3>E1. F1 des références et de FLAML (juin, {par['partages_test']} partages, {pc(par['taux_ouverture_test'])} ouverts)</h3>
{tab(['Modèle', 'F1 « ouvert »', 'Précision', 'Rappel', 'AUC'], [['Tous ouverts', fr(par['references']['tous_ouverts']['f1']), fr(par['references']['tous_ouverts']['precision']), '1,000', '0,500'], ['Le destinataire aime ce genre', *[fr(par['references']['aime_ce_genre'][k]) for k in ('f1', 'precision', 'rappel')], '–'], [f"FLAML : {fla['famille']}", *[fr(par['modele'][k]) for k in ('f1', 'precision', 'rappel', 'auc')]], ['Orange : Logistic Regression', fr(ora['logistic_regression']['f1_ouvert']), '–', '–', fr(ora['logistic_regression']['auc'])], ['Orange : Random Forest', fr(ora['random_forest']['f1_ouvert']), '–', '–', fr(ora['random_forest']['auc'])]])}
<p>Budget {fla['budget_s']} s, {fla['essais']} essais, meilleur modèle trouvé à {fr(fla['temps_du_meilleur_s'], 0)} s. <strong>En F1, FLAML ne bat pas « tous ouverts »</strong> : plus de la moitié des partages sont ouverts, dire toujours oui est donc difficile à battre. Mais cette référence ne classe personne, or le bouton « À partager avec… » a besoin d'un ordre. FLAML a donc cherché sur l'AUC (validation : mai) et atteint {fr(par['modele']['auc'])}. La régression logistique d'Orange fait aussi bien ({fr(ora['logistic_regression']['auc'])}) : <strong>le gain ne vaut pas la complexité</strong>, un modèle linéaire suffirait.</p>{img('orange_test_and_score', 'Test and Score dans Orange')}
<h3>E2. Contenu ou relation ?</h3>
<p>Les trois premières variables (perte d'AUC quand on les brouille) : {', '.join(f'<code>{k}</code> ({fr(v)})' for k, v in imp)}. <strong>C'est l'accord entre le contenu et les goûts du destinataire qui décide.</strong> Brouiller toutes les variables de contenu ramène l'AUC à {fr(par['auc_contenu_brouille'])}, soit le hasard ; brouiller toutes celles de la relation la laisse à {fr(par['auc_relation_brouillee'])}.</p>

<h2>Phase F</h2>
<h3>F1. Le registre</h3>{img('mlflow_registre', 'Modèle amizik-reco : versions, alias, tags')}
<p>L'API demande <code>models:/amizik-reco@champion</code>. L'alias dit « celui qui sert », le numéro change chaque mois. Avec un numéro écrit dans le code, il faudrait modifier et redéployer l'API à chaque promotion ; avec l'alias, promouvoir ou revenir en arrière est une seule opération dans le registre.</p>
<h3>F2. Trois recommandations et leur raison</h3>{preuve('trois_recommandations')}
<p>La raison énonce un fait vérifiable, celui du signal qui pèse le plus dans le score. Le test <code>test_raisons_exactes</code> recalcule chaque énoncé depuis les CSV, sans passer par le modèle (nombre d'amis, genre réellement écouté, rang dans les tendances), pour un utilisateur sur 25. Le fait est donc exact ; mais c'est la raison <em>principale</em>, pas la seule : le score additionne quatre signaux.</p>{img('shap_global', "SHAP, importance globale du modèle d'ouverture", 'rapports')}{img('shap_local', f"SHAP, un partage : probabilité {fr(sha['exemple']['probabilite'], 2)}, réellement ouvert", 'rapports')}
<h3>F3. Model card</h3><p>Dans le dépôt : <code>rapports/MODEL_CARD.md</code>.</p>

<h2>Phase G</h2>
<h3>G1. Le flux et les tags</h3>{img('prefect_flux', 'Exécution complète de mise-a-jour-mensuelle')}<pre>$ git tag --list "data-*"
{git('tag', '--list', 'data-*')}</pre>
<h3>G2. Mois par mois (Recall@20)</h3>
{tab(['Mois', 'Popularité', 'Champion', 'Challenger', 'Verdict', 'Servi ensuite'], [[h['mois'], fr(h['popularite']), f"{fr(h['champion'])} ({h['champion_methode']} v{h['champion_version']})", f"{fr(h['challenger'])} ({h['challenger_methode']})", h['verdict'], f"{h['nouveau_champion_methode']} v{h['nouveau_champion_version']}"] for h in hist if h['champion'] is not None])}
<p>Les deux sont mesurés sur le même mois M, qu'aucun n'a vu : le champion est la version du registre apprise jusqu'à la fin de M−1, le challenger est le meilleur autre réglage de M−1. {len(promus)} promotion(s) : {', '.join(h['mois'] + ' (' + h['challenger_methode'] + ')' for h in promus) or 'aucune'}. Les écarts entre hybrides sont petits : la règle évite de promouvoir une méthode qui ne bat pas la popularité, mais un écart de quelques millièmes entre deux hybrides peut n'être que du bruit.</p>
<p>MLflow ne garde pas l'historique des alias. Chaque version porte donc ses tags (rôle, verdict, mois, commit, md5 des données) et <code>rapports/historique_mensuel.json</code> est commité chaque mois :</p>{preuve('registre')}
<h3>G3. Ce que les données ont montré</h3>
{tab(['Mois', 'Alertes'], [[k, '<br>'.join(html.escape(a) for a in s['alertes']) or 'rien'] for k, s in surv.items()])}
<p>Trois changements réels. <strong>Septembre</strong> : la catégorie « shorts » apparaît (valeur jamais vue, PSI des genres {fr(surv['2026-09']['repartitions']['genre_categorie']['psi'], 2)}), puis gagne environ 3 points par mois, jusqu'à 13 % des lectures en décembre. <strong>Novembre</strong> : le taux de partage passe de 5,9 % à 8,9 %, et reste haut. Et plus tôt, <strong>l'été</strong> éloigne l'éducation. Le flux a signalé, réappris avec le mois inclus (les shorts entrent donc dans le modèle dès le mois suivant leur apparition) et laissé la règle décider ; une alerte de dérive n'arrête pas le flux, seul un défaut de qualité le fait.</p>
<h3>G4. Tableau de bord et alerte</h3>{img('nodered_tableau', 'Tableau de bord servi par Node-RED')}<p>Extrait du journal. L'échec sur 2027-03 est provoqué exprès (mois hors séquence) pour vérifier l'alerte :</p>{preuve('alertes')}

<h2>Phase H</h2>
<h3>H1. Réponses de l'API</h3>{preuve('api_reponses')}
<h3>H2. 401, 422, 429, et la clé</h3>{preuve('api_codes')}
<p>La vraie clé est dans <code>.env</code>, ignoré par Git, et passe au conteneur par une variable d'environnement au lancement. Vérification, en cherchant la valeur exacte de la clé :</p>{preuve('cle_absente')}
<h3>H3. Temps de réponse</h3>{preuve('latence')}
<p>Au démarrage : modèles chargés une seule fois, tables de scores déjà calculées en mémoire, et une première recommandation faite à vide. Une requête ne fait plus qu'une somme de quatre lignes et un tri.</p>

<h2>Phase I</h2>
<h3>I1. « Pour toi » et « Tes amis écoutent » (U00004)</h3>{img('site_pour_toi', 'Pour toi')}{img('site_amis', 'Tes amis écoutent')}
<p>Le trajet : le navigateur demande <code>/</code> au site ; Flask lit le compte dans la session et appelle <code>GET /recommandations/U00004?k=20</code> en ajoutant <code>X-API-Key</code> ; l'API vérifie débit, clé et identifiant, interroge le champion en mémoire, journalise et répond en JSON ; Flask ajoute titres et créateurs, puis rend la page. La clé ne quitte jamais le serveur. Si l'API répond 429 ou se tait, la page affiche un message clair et le catalogue reste ouvert.</p>{img('site_contenu', 'Fiche : lecteur factice et « À partager avec… »')}
<h3>I2. Lectures faites sur le site</h3>{preuve('site_activite')}
<p>Mêmes colonnes que le jeu de données. Pour les réintégrer : à la fin du mois, ajouter ces lignes à <code>mensuel/AAAA-MM/interactions.csv</code> et <code>partages.csv</code> avant de lancer le flux. Elles passent alors par la même validation. Les identifiants commencent par S : aucun conflit avec les E… et P… existants.</p>

<h2>Phase J</h2>
<h3>J1. docker compose</h3><pre>{html.escape((R / 'docker-compose.yml').read_text(encoding='utf-8'))}</pre>{preuve('compose')}
<p>Si MLflow démarre après l'API : l'API démarre quand même, <code>/health</code> répond 503 et elle réessaie (2, 4, 8… 30 s) jusqu'à charger le champion. Le site attend que l'API soit saine.</p>{preuve('mlflow_en_retard')}
<h3>J2. kind</h3>{preuve('kind')}
<p>Aucun appel perdu. Kubernetes retire le pod du Service, le <code>preStop</code> de 5 s lui laisse finir ses requêtes, l'autre réplique répond, et le Deployment recrée un pod qui ne reçoit du trafic qu'une fois <code>/health</code> à 200, donc modèle chargé.</p>
"""

CSS = """@page{size:A4;margin:16mm 15mm}body{font:10.5pt/1.5 "Segoe UI",sans-serif;color:#1b1f3b}h1{font-size:22pt;line-height:1.2;margin:0 0 4px}
h2{font-size:16pt;margin:26px 0 6px;border-bottom:2px solid #c2410c;padding-bottom:3px;break-after:avoid}h3{font-size:11.5pt;margin:16px 0 5px;break-after:avoid}
p{margin:5px 0 8px}table{border-collapse:collapse;width:100%;margin:8px 0;font-size:9pt}th,td{border:1px solid #d5d3cb;padding:4px 7px;text-align:left;vertical-align:top}th{background:#f3f1ea}tr{break-inside:avoid}
pre{background:#f6f5f0;border:1px solid #dfdcd2;padding:8px;font:7.6pt/1.4 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}code{font-family:Consolas,monospace;font-size:.92em}
figure{margin:8px 0 12px;break-inside:avoid;text-align:center}img{max-width:100%;max-height:105mm;border:1px solid #dfdcd2}figcaption{font-size:8.5pt;color:#5d6178}"""
page = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Compte rendu AmiZik</title><style>{CSS}</style>
<h1>AmiZik : recommandation entre amis, gérée par MLOps</h1><p>Compte rendu du TP projet. Binôme : Doae Malak Moumen et ……………… (matricules : ……………… / ………………)</p>{sections}</html>"""
(R / "compte_rendu" / "CR_AmiZik.html").write_text(page, encoding="utf-8")
print("compte_rendu/CR_AmiZik.html")
