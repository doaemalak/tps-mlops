# Fiche modele - remboursement-rf

Projet de synthese 2, Doae Malak Moumen, matricule R-2023-000316, graine G = 316.

## Usage prevu
Aider un gestionnaire a reperer les dossiers a examiner en priorite : le modele signale les presentations
probablement non remboursees (classe 1). Un humain examine chaque dossier signale.

## Usages exclus
Decider seul du remboursement d'un medicament. Fixer un taux ou un prix. Predire pour un medicament nouveau
tant que PRIX_BR n'est pas connue (voir Limites).

## Donnees
Referentiel des medicaments CNOPS, data.gov.ma, licence ODbL, derniere modification de la fiche : 13 decembre 2021.
Version de production : donnees v1 (DVC, etiquette donnees-v1, md5 68a57c72), 5 917 presentations, 33,41 % non remboursees.
Decoupage : 25 % pour le test, stratifie, graine 316.

## Modele
Foret aleatoire, 200 arbres, profondeur maximale 12, graine 316. 9 variables construites par src/preparation.py.

## Performances (test, 1 480 presentations, donnees v1)
F1 0,7727, precision 0,8322, rappel 0,7212. Regle de qualite : F1 >= 0,65 (params.yaml).
Attention : F1 0,9385 sur les 351 lignes de test ayant un jumeau exact dans l'entrainement, 0,7329 sur les 1 129 autres.

## Explicabilite
SHAP exact (TreeExplainer) pour chaque decision. Variables les plus influentes : nb_meme_dci, dosage, ph.
Graphiques joints dans MLflow (dossier explications/). LIME n'est pas utilise pour expliquer une decision :
son signe sur nb_meme_dci contredit SHAP, et dosage change de signe selon la graine.

## Equite (princeps et generiques)
Fausses alertes : princeps 13,87 %, generiques 1,86 %. Rappel : princeps 83,07 %, generiques 53,30 %.
Sans la variable generique, l'ecart de fausses alertes passe de 12,01 a 7,69 points : il ne disparait pas, car
nb_meme_dci et les prix portent une partie de la meme information.

## Alternatives mesurees
Logistique standardisee : F1 0,4994. Arbre de profondeur 2 : F1 0,6122. Sur les donnees v2 : FLAML 0,8135, H2O 0,8237.

## Limites connues
- Doublons : deux presentations peuvent avoir les 9 memes variables et deux CODE differents. 351 lignes de test sur 1 480
  ont ainsi un jumeau dans l'entrainement. Le F1 mesure est donc optimiste, et une prediction peut reposer sur une
  simple memorisation. Exemple : le medicament personnel passe de P 0,56 a P 0,22 si son jumeau est retire.
- Fuite temporelle : PRIX_BR est fixee lors de la procedure de remboursement, donc inconnue pour un medicament nouveau.
  Sans prix_br ni ecart_br, le F1 passe de 0,7727 a 0,7616.
- dosage ignore l'unite (1,5 G et 750 MG pour la meme molecule) et vaut 0 pour les associations (946 lignes sur 5 917) :
  sa contribution se lit avec prudence.
- nb_meme_dci se calcule sur le fichier complet : une ligne isolee donne 1, et la prediction change.
- Donnees de 2014 (fiche modifiee en 2021) : a revalider avec un referentiel recent.
- Probabilites non calibrees : a lire comme un score. Une valeur proche de 0,5 reste un signal faible.

## Revue
Auteure : Doae Malak Moumen, avec l'aide d'une IA (Claude), autorisee par l'enseignant.
Revue prevue dans 6 mois (mai 2027) ou a chaque nouvelle version du referentiel.
