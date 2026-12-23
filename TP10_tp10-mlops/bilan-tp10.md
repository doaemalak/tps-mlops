# TP 10 - Bilan

## Mesures (etapes 6 et 7)
| Mesure                          | req/s | mediane | p95 |
|---------------------------------|-------|---------|-----|
| Modele charge une seule fois    | 35 | 27.8 ms | 43.6 ms |
| Modele recharge a chaque appel  | 8 | 108.3 ms | 212.8 ms |
| 1 processus, 20 clients         | 31 | 619.3 ms | 882.1 ms |
| 2 processus, 20 clients         | 53 | 381.9 ms | 556.9 ms |

Rapport des medianes (etape 6) : 3.9 fois plus lent quand le modele est recharge a chaque requete.

## Securite (etapes 9 a 16)
| Pratique             | Attaque            | Brouillon | Version securisee |
|----------------------|--------------------|-----------|-------------------|
| 1 HTTPS              | espion             | cle `admin` et dossier lus en clair | octets chiffres (TLS), rien de lisible |
| 2 Cle d'API          | dictionnaire       | cle trouvee en 11 essais | 14 essais, 14 refus 401 |
| 3 Secrets            | docker history     | cle lisible (history + printenv) | aucune cle dans l'image |
| 4 Validation         | entrees piegees    | 3 acceptes (200), 3 plantages (500) | 6/6 refuses (422) |
| 5 Limite de debit    | 100 requetes       | 100 x 200 | 52 x 200, 48 x 429 |
| 6 Erreurs discretes  | montant = abc      | 500 + trace de 5347 caracteres | 422 de 151 caracteres |
| 7 Sans privileges    | touch dans models/ | root : faux modele depose | app : Permission denied |
| 8 Journal            | lecture des logs   | cle et dossier client (110 lignes) | id, version, proba, duree ; 401/422/429 visibles |
