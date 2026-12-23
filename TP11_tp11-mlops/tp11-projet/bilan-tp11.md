# TP 11 - Bilan
Parcours mobile : React Native (Flutter aussi realise)     Appareil : navigateur (taille iPhone 390x844)

Adaptations au poste : le port 8000 etait pris par un autre conteneur (arrete pendant le TP) ;
le port 5000 est pris par MLflow, donc Flask tourne sur 5001. Django 5.2 (Python 3.11).

## Contrat (etape 3)
| Champ envoye | Type    | Bornes            |   | Champ renvoye  | Type    |
|--------------|---------|-------------------|---|----------------|---------|
| montant      | number  | > 0 et <= 1000000 |   | fraude         | boolean |
| anciennete   | integer | 0 a 600 (mois)    |   | probabilite    | number  |
| freq_24h     | integer | 0 a 500           |   | version_modele | string  |
| nuit         | integer | 0 ou 1            |   | id_requete     | string  |

Codes : 200 prediction ; 401 cle absente ou invalide ; 422 donnees invalides (bornes, type,
champ inconnu) ; 429 plus de 60 requetes par minute pour la cle.
Adresse du poste (wifi) : 10.22.89.173 -> http://10.22.89.173:8000/health repond 200.

## Flask et Django (etapes 4 a 9)
| Test          | Flask v1                         | Flask v2                     | Django                                                    |
|---------------|----------------------------------|------------------------------|-----------------------------------------------------------|
| Mme Benali    | Fraude probable : 0.8899         | Fraude probable : 0.8899     | Fraude probable : 0,8899 - modele 1.0.0, ref. 56c436de    |
| montant = -5  | Transaction normale : 0.0011 (!) | Valeur hors bornes : montant | Assurez-vous que cette valeur est superieure ou egale a 0.01. |
| API arretee   | (sans objet)                     | (sans objet)                 | Service de prediction indisponible, reessayez plus tard.  |

Autres dossiers Django : (250, 84, 1, jour) -> Transaction normale 0,0 (ref. 4594cc68) ;
(12000, 2, 15, nuit) -> Fraude probable 1,0 (ref. d7399380). Les trois references sont dans
l'administration et dans le journal de l'API ; le test -5 n'est ni dans l'une ni dans l'autre.

## Couche service sans ecran (etape 12)
| Cas                 | React Native (node essai.mjs)                  | Flutter (dart run bin/essai.dart)              |
|---------------------|------------------------------------------------|------------------------------------------------|
| 1. Benali           | fraude=true 0.8899 ref=c149cbdd (495 ms)       | fraude=true 0.8899 ref=509ee940 (1169 ms)      |
| 2. montant -5       | Donnees saisies invalides. (16 ms)             | Donnees saisies invalides. (36 ms)             |
| 3. mauvaise cle     | Application non autorisee. (6 ms)              | Application non autorisee. (21 ms)             |
| 4. API arretee      | Pas de connexion au service. (4 ms)            | Pas de connexion au service. (2074 ms)         |
| 5. API muette (3 s) | Le service ne repond pas, reessayez. (3022 ms) | Le service ne repond pas, reessayez. (3012 ms) |

## Plan de tests (etape 17)
| # | Test                  | Message attendu                         | Obtenu                                                          | Capture |
|---|-----------------------|-----------------------------------------|-----------------------------------------------------------------|---------|
| 1 | Mme Benali            | verdict, 0.8899, version, reference     | Fraude probable, 0.8899, modele 1.0.0, ref. a0c6344a            | etape16_rn_conteneur_ref.jpg |
| 2 | montant = -5          | Donnees saisies invalides.              | Donnees saisies invalides.                                      | etape17_test2_moins5.jpg |
| 3 | mauvaise cle          | Application non autorisee.              | Application non autorisee.                                      | etape17_test3_mauvaise_cle.jpg |
| 4 | conteneur arrete      | Pas de connexion / Service indisponible | App : Pas de connexion au service. / Django : Service de prediction indisponible, reessayez plus tard. | etape17_test4_*.jpg |
| 5 | API muette            | Le service ne repond pas, reessayez.    | bouton grise ~8 s puis Le service ne repond pas, reessayez.     | etape17_test5_*.jpg |
| 6 | sans CORS (web)       | Pas de connexion au service.            | Pas de connexion au service. + console : blocked by CORS policy | etape17_test6_sans_cors.jpg |
| 7 | Django, montant -5    | refuse, aucune ligne dans le journal    | refuse par le formulaire, aucune ligne dans docker logs         | etape17_test7_django_moins5.jpg |
| 8 | mode avion (tel.)     | Pas de connexion au service.            | non joue : pas de telephone avec Expo Go pendant la seance       | - |

Remarque test 6 : le navigateur avait garde en cache la pre-verification CORS reussie juste avant
(Access-Control-Max-Age de 600 s envoye par l'API) ; il n'a donc pas refait d'OPTIONS et le
journal montre un POST 200 dont la reponse a ete bloquee par le navigateur (pas d'en-tete
Access-Control-Allow-Origin). Sans ce cache, le journal montre OPTIONS 400.

## Trace (etape 16)
Reference application : a0c6344a   Reference Django : 4fbce751
Lignes du journal (docker logs fraude-tp11) :
    prediction id=a0c6344a version=1.0.0 proba=0.8899 duree_ms=81.8
    prediction id=4fbce751 version=1.0.0 proba=0.8899 duree_ms=30.3
