# Fiche modele - detection-fraude (foret du TP 3)
## Usage prevu
Signaler une transaction pour verification humaine. Le client recoit une raison et un contrefactuel.
## Usages exclus
Blocage definitif sans revue humaine (loi 09-08, art. 11). Octroi de credit.
## Donnees
transactions.csv, 5 000 lignes, 11,4 % de fraudes, version DVC du TP 4 : etiquette v1 (md5 cf9f6f86).
## Performances (test, 1 250 transactions)
F1 0.8636 - precision 0.8769 - rappel 0.8507.
## Explicabilite
SHAP (TreeExplainer) par decision ; graphiques globaux journalises dans MLflow.
Variables les plus influentes : montant, puis anciennete, nuit, freq_24h.
## Equite (groupe A/B fictif du TP)
Fausses alertes : A 1,08 % ; B 2,13 %. Variable proxy identifiee : anciennete.
## Alternatives interpretables mesurees
Logistique + log(montant) : F1 0.8593. EBM : F1 0.8538.
## Limites connues
- Seuils absolus en MAD : la foret decoupe le montant sur des valeurs fixes. Sur les donnees v2 du TP 4
  (montants x 1,3), le F1 reste 0.8636 mais Mme Benali passe de P 0.89 a 0.67 : apres inflation, changement
  de devise ou nouvelle collecte, il faut reentrainer ET reverifier les explications, pas seulement le F1.
- Equite : le groupe B subit deux fois plus de fausses alertes (2,13 % contre 1,08 %) via l'anciennete,
  sans que le modele voie le groupe. A surveiller a chaque version (metrique ecart_fausses_alertes, MLflow).
- LIME n'est pas stable pour anciennete et freq_24h (changement de signe selon la graine) : seules les
  contributions de montant et nuit peuvent etre communiquees au client.
- Contrefactuels : seul "le meme paiement de jour" (P 0.098) est actionnable ; "92 mois d'anciennete"
  ne l'est pas et ne doit pas etre propose.
- Donnees synthetiques, 5 000 lignes, sans validation dans le temps : performances a confirmer sur des
  transactions reelles et recentes ; probabilites non calibrees (a lire comme un score).
- Fuite de donnees : toute colonne connue apres la decision (ex. statut_enquete) gonfle le score (F1 0.93) ;
  le garde-fou Prefect (flow_xai.py) refuse le modele, mais ne reconnait une telle colonne que par son nom.
## Revue
Auteur : Doae Malak Moumen - revue prevue dans 6 mois (mai 2027).
