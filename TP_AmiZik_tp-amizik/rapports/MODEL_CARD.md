# Model card : amizik-reco

| | |
|---|---|
| Version servie | v14, alias `champion` |
| Méthode | `hybride_equilibre` : somme pondérée de scores entre 0 et 1 (popularite 0.2, amis 0.4, gouts 0.2, collaboratif 0.2) |
| Données | jeu simulé AmiZik, jusqu'à fin 2026-12 (262279 lectures), md5 `df13961ad14468f0c574b1aad4fc1cfb.dir` |
| Code | commit `01c6171` |
| Prochain réentraînement | dès réception des données de 2027-01, le 01/02/2027 (flux `mise-a-jour-mensuelle`) |

## Usage prévu
Proposer à un utilisateur d'AmiZik K contenus (1 à 50) qu'il n'a jamais lus, chacun avec sa raison. Hors usage : classer
des créateurs, décider d'une rémunération, déduire quoi que ce soit sur une personne réelle.

## Fonctionnement
Quatre signaux : lectures du mois précédent (popularité), contenus appréciés récemment par les amis pondérés par la force
du lien (amis), profil de genres et qualité des contenus (goûts), factorisation de la matrice utilisateurs × contenus
(collaboratif). Sans historique : les amis, sinon les centres d'intérêt déclarés, sinon les tendances.
Ni la ville, ni l'âge, ni la langue ne sont utilisés.

## Mesures sur 2026-12
Méthode apprise sur ce qui précède le mois ; 1689 utilisateurs, dont 57 inscrits depuis moins d'un mois.

| Métrique | Popularité | Modèle | Popularité, récents | Modèle, récents |
|---|---|---|---|---|
| recall_20 | 0,160 | 0,193 | 0,166 | 0,221 |
| precision_10 | 0,050 | 0,054 | 0,060 | 0,075 |
| ndcg_10 | 0,091 | 0,099 | 0,081 | 0,133 |
| couverture | 0,033 | 0,375 | 0,013 | 0,135 |

La version servie a ensuite été réapprise avec 2026-12 inclus : sa vraie performance sera connue le mois suivant.

## Mois par mois (Recall@20)
| Mois | Popularité | Champion | Challenger | Verdict | Servi ensuite |
|---|---|---|---|---|---|
| 2026-06 | 0,125 | – | 0,201 | promu | hybride_equilibre v2 |
| 2026-07 | 0,129 | 0,198 | 0,190 | rejete | hybride_equilibre v4 |
| 2026-08 | 0,120 | 0,189 | 0,191 | promu | hybride_social v6 |
| 2026-09 | 0,118 | 0,186 | 0,188 | promu | hybride_equilibre v8 |
| 2026-10 | 0,160 | 0,201 | 0,184 | rejete | hybride_equilibre v10 |
| 2026-11 | 0,171 | 0,205 | 0,196 | rejete | hybride_equilibre v12 |
| 2026-12 | 0,160 | 0,193 | 0,191 | rejete | hybride_equilibre v14 |

## Limites
- **Environ quatre contenus à retrouver sur cinq ne sont pas dans les 20 proposés.** Mieux que la popularité, loin d'un sans-faute.
- **Démarrage à froid.** Moins d'historique, donc plus dépendant des amis. Peu d'utilisateurs récents : chiffres instables.
- **Nouveaux contenus.** Mis en ligne après la date d'apprentissage, ils attendent le mois suivant ; sans lecture récente, ils
  restent presque invisibles.
- **Contenus peu recommandés.** Une part du catalogue (62%) n'apparaît dans aucune liste de 20.
- **Genres nouveaux.** Un genre inconnu (« shorts », septembre 2026) n'entre dans les goûts qu'au réentraînement suivant.
- **Bulle de filtre.** Goûts et amis renforcent l'existant ; suivre la couverture.
- **Mesure hors ligne.** On ne voit que ce que les gens ont lu sans nos recommandations ; seul un test A/B dirait le gain réel.
- **Écarts faibles entre hybrides.** Quelques millièmes de Recall : une promotion ne prouve pas toujours un vrai progrès.
- **Données simulées.** Rien ne garantit les mêmes résultats sur de vraies personnes.

## Modèle associé : amizik-partage (v7)
Classe les amis par probabilité d'ouvrir un partage. Sur 2026-12 : AUC 0,690, F1 0,718 contre
0,717 pour « tous ouverts ». Il sert donc à ordonner, pas à prédire l'ouverture d'un partage isolé.
Famille figée par FLAML en juin 2026, réapprise chaque mois.
