"""Écrit rapports/MODEL_CARD.md à partir des derniers résultats."""
import json

from src.commun import RAPPORTS, debut, decaler, lire_params

if __name__ == "__main__":
    p = lire_params()
    lire = lambda n: json.loads((RAPPORTS / f"{n}.json").read_text(encoding="utf-8"))
    h, m, s, val = lire("historique_mensuel"), lire("metriques"), lire("partage"), lire("validation")
    d = h[-1]
    methode = d["nouveau_champion_methode"]
    r, ref = m["resultats"][methode]["test"], m["resultats"]["popularite"]["test"]
    f = lambda x: f"{x:.3f}".replace(".", ",")
    lignes = "\n".join(f"| {k} | {f(ref[k])} | {f(r[k])} | {f(ref[k + '_recents'])} | {f(r[k + '_recents'])} |"
                       for k in ("recall_20", "precision_10", "ndcg_10", "couverture"))
    mois = "\n".join(f"| {x['mois']} | {f(x['popularite'])} | {f(x['champion']) if x['champion'] else '–'} | {f(x['challenger'])} | "
                     f"{x['verdict']} | {x['nouveau_champion_methode']} v{x['nouveau_champion_version']} |" for x in h)
    poids = ", ".join(f"{k} {v}" for k, v in p["reglages"][methode].items())
    (RAPPORTS / "MODEL_CARD.md").write_text(f"""# Model card : amizik-reco

| | |
|---|---|
| Version servie | v{d['nouveau_champion_version']}, alias `champion` |
| Méthode | `{methode}` : somme pondérée de scores entre 0 et 1 ({poids}) |
| Données | jeu simulé AmiZik, jusqu'à fin {d['mois']} ({val['interactions_propres']} lectures), md5 `{d['donnees_md5']}` |
| Code | commit `{d['commit']}` |
| Prochain réentraînement | dès réception des données de {decaler(d['mois'], 1)}, le {debut(decaler(d['mois'], 2)):%d/%m/%Y} (flux `mise-a-jour-mensuelle`) |

## Usage prévu
Proposer à un utilisateur d'AmiZik K contenus (1 à 50) qu'il n'a jamais lus, chacun avec sa raison. Hors usage : classer
des créateurs, décider d'une rémunération, déduire quoi que ce soit sur une personne réelle.

## Fonctionnement
Quatre signaux : lectures du mois précédent (popularité), contenus appréciés récemment par les amis pondérés par la force
du lien (amis), profil de genres et qualité des contenus (goûts), factorisation de la matrice utilisateurs × contenus
(collaboratif). Sans historique : les amis, sinon les centres d'intérêt déclarés, sinon les tendances.
Ni la ville, ni l'âge, ni la langue ne sont utilisés.

## Mesures sur {d['mois']}
Méthode apprise sur ce qui précède le mois ; {r['nb_utilisateurs']} utilisateurs, dont {r['nb_recents']} inscrits depuis moins d'un mois.

| Métrique | Popularité | Modèle | Popularité, récents | Modèle, récents |
|---|---|---|---|---|
{lignes}

La version servie a ensuite été réapprise avec {d['mois']} inclus : sa vraie performance sera connue le mois suivant.

## Mois par mois (Recall@20)
| Mois | Popularité | Champion | Challenger | Verdict | Servi ensuite |
|---|---|---|---|---|---|
{mois}

## Limites
- **Environ quatre contenus à retrouver sur cinq ne sont pas dans les 20 proposés.** Mieux que la popularité, loin d'un sans-faute.
- **Démarrage à froid.** Moins d'historique, donc plus dépendant des amis. Peu d'utilisateurs récents : chiffres instables.
- **Nouveaux contenus.** Mis en ligne après la date d'apprentissage, ils attendent le mois suivant ; sans lecture récente, ils
  restent presque invisibles.
- **Contenus peu recommandés.** Une part du catalogue ({1 - r['couverture']:.0%}) n'apparaît dans aucune liste de 20.
- **Genres nouveaux.** Un genre inconnu (« shorts », septembre 2026) n'entre dans les goûts qu'au réentraînement suivant.
- **Bulle de filtre.** Goûts et amis renforcent l'existant ; suivre la couverture.
- **Mesure hors ligne.** On ne voit que ce que les gens ont lu sans nos recommandations ; seul un test A/B dirait le gain réel.
- **Écarts faibles entre hybrides.** Quelques millièmes de Recall : une promotion ne prouve pas toujours un vrai progrès.
- **Données simulées.** Rien ne garantit les mêmes résultats sur de vraies personnes.

## Modèle associé : amizik-partage (v{d['partage_version']})
Classe les amis par probabilité d'ouvrir un partage. Sur {d['mois']} : AUC {f(s['modele']['auc'])}, F1 {f(s['modele']['f1'])} contre
{f(s['references']['tous_ouverts']['f1'])} pour « tous ouverts ». Il sert donc à ordonner, pas à prédire l'ouverture d'un partage isolé.
Famille figée par FLAML en juin 2026, réapprise chaque mois.
""", encoding="utf-8", newline="\n")
    print("rapports/MODEL_CARD.md")
