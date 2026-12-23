Déploiement d'applications intelligentes · MLOps

# Compte rendu — TP de synthèse 2

## Projet « Remboursement » : de la donnée versionnée au modèle expliqué

| | |
|---|---|
| **Nom** | Moumen Doae Malak |
| **Groupe** | 5IASDR G4 |
| **Matricule** | **R-2023-000316** |
| **Graine G** | **316** (les 4 derniers chiffres du matricule, 0316) |
| **Médicament personnel** | ZINOXIME 1.5 G IV — CODE 6118010121968 (rang G mod 1977 = 316) |
| **Dépôt** | `synthese2-R-2023-000316/` |
| **Expérience MLflow** | `medicaments-R-2023-000316` |
| **Date** | 5 novembre 2026 |

**Aide utilisée.** Ce projet a été réalisé avec l'aide d'une IA (Claude), que l'enseignant a autorisée. Le code, les exécutions et ce compte rendu ont été produits avec elle ; les commits portent la mention `Co-Authored-By`.

<div style="page-break-after: always"></div>

## Synthèse des résultats

| Mesure | Valeur |
|---|---|
| Fichier brut (v1) | 5 917 lignes, 12 colonnes, 1 977 non remboursées (33,41 %) |
| Forêt de référence, données v1 | **F1 0,7727**, précision 0,8322, rappel 0,7212 |
| Forêt de référence, données v2 | F1 0,7330, précision 0,8184, rappel 0,6637 |
| Médicament personnel | **P = 0,5622** sur le modèle v1, classe 1 : correct, mais fragile (voir F3) |
| FLAML 60 s / 120 s (v2) | F1 0,7829 (LightGBM) / 0,8135 (XGBoost) |
| H2O AutoML (v2) | F1 0,8237 (Stacked Ensemble) |
| Latence médiane | Forêt 59,2 ms ; Stacked Ensemble H2O 627,8 ms |
| Modèle avec la fuite `decision_cnops` | F1 0,9544, **refusé** par le contrôle d'explicabilité |

> **La principale découverte : des doublons entre entraînement et test.** 351 lignes de test sur 1 480 ont un jumeau exact dans l'entraînement (mêmes 9 variables, CODE différent). Le F1 vaut 0,9385 sur ces lignes et **0,7329** sur les autres. Le médicament personnel en fait partie : sans son jumeau, sa probabilité tombe de 0,56 à **0,22**, et il serait mal classé. Le découpage imposé est respecté, mais le F1 de 0,7727 est donc optimiste.

**Choix d'organisation, signalés une fois pour toutes :**

- **Données par phase.** L'énoncé impose les données v2 en C1 et les données v1 en phase F. Les phases B à E sont sur la v2, sauf indication ; l'état final du dépôt est la **v1**, celle du modèle de production.
- **Serveur MLflow.** Le serveur local (base SQLite, port 5000) est celui déjà en marche sur le poste depuis le TP 4. Il est partagé, mais l'expérience et les modèles de ce projet ont leurs propres noms.
- **Services.** Tous écoutent sur `127.0.0.1` uniquement. H2O tourne avec le JDK 11.

---

# Phase A — Projet, Git et données

**A1.** La commande est `git check-ignore -v`. Elle doit afficher, pour chaque chemin, la règle de `.gitignore` qui l'exclut.

![A1](captures/s_A1.png)

*Figure 1 — Chaque chemin est couvert par une règle de `.gitignore`, et `git status` ne les propose pas.*

**A2.**

| Élément | Valeur | Source |
|---|---|---|
| Taille | **530 243 octets** | fichier téléchargé |
| Empreinte MD5 | **68a57c72d5eeb4c5256fba3322393d32** | fichier téléchargé |
| Licence | **Open Data Commons Open Database License (ODbL)** | fiche du portail |
| Dernière modification | **13 décembre 2021, 17:26** (UTC+01:00) | fiche du portail |

La fiche n'indique ni la taille ni l'empreinte : je les ai mesurées sur le fichier téléchargé depuis `data.gov.ma/data/fr/dataset/referentiel-des-medicaments`.

![Fiche du portail](captures/a2_fiche_portail.png)

*Figure 2 — Fiche « Réferentiel des médicaments » sur data.gov.ma : licence ODbL, dernière modification le 13 décembre 2021.*

![Phase A](captures/s_phase_a.png)

*Figure 3 — `python src/explorer.py` : tous les chiffres des questions A2 à A6, et le médicament personnel.*

**A3.** 5 917 lignes, 12 colonnes, **1 977 présentations non remboursées, soit 33,41 %**.

**A4.** **181** valeurs de `DOSAGE1` sont vides, et **946** ne sont pas convertibles en nombre, vides compris. Trois valeurs non numériques : `600 / 5`, `0.625 / 2`, `240 / 3.2`. Elles représentent des **associations de deux molécules**, avec un dosage pour chacune : `INDAPAMIDE / PERINDOPRIL` en `0.625 / 2` par exemple, avec une unité double (`MG / MG`).

En les remplaçant par 0, on perd la dose de 16 % des présentations (946 sur 5 917). On confond aussi deux situations différentes : « dosage inconnu » et « association ». Enfin, 0 n'est pas une dose réelle : la forêt peut s'en servir pour repérer les associations, sans lien avec la quantité de principe actif.

**A5.** **AMOXICILLINE**, avec 157 présentations (puis AMOXICILLINE / ACIDE CLAVULANIQUE, 119). `nb_meme_dci` peut être utile parce qu'une molécule présente dans beaucoup de présentations est ancienne, courante et souvent couverte par plusieurs génériques. La mesure le confirme : le taux de non-remboursement passe de 60 % pour les DCI à 3 présentations ou moins, à 6,5 % pour celles à plus de 44 (voir F10).

**A6.** Avec G = 316 : **4 437 lignes d'entraînement, 1 480 de test**. Le taux de classe 1 est de **33,45 %** dans le test, contre 33,41 % au global. Il est presque identique parce que le découpage est **stratifié** : la proportion de chaque classe est conservée dans les deux parties. L'écart restant vient de l'arrondi à un nombre entier de lignes.

La préparation est **une seule fonction**, `construire_variables` dans `src/preparation.py`, réutilisée par le pipeline, le flux Prefect et les explications.

---

# Phase B — Versionner les données et le pipeline

**B1.** Git suit `data/brut/ref-des-medicaments-cnops-2014.xlsx.dvc` et `data/brut/.gitignore`, pas le fichier lui-même. Le fichier `.dvc` contient **md5 68a57c72d5eeb4c5256fba3322393d32** : c'est exactement l'empreinte de A2.

![B1](captures/s_B1.png)

*Figure 4 — `dvc add`, contenu du pointeur, et `git ls-files` : seul le pointeur est dans Git.*

**B2.** Après `dvc push`, le stockage `../stockage-dvc` contient `files/md5/68/a57c72d5eeb4c5256fba3322393d32`, soit une copie du fichier. Les noms sont illisibles parce que DVC **adresse par le contenu** : le nom est l'empreinte du fichier. Deux contenus identiques ne sont donc stockés qu'une fois, et l'intégrité se vérifie d'elle-même.

![B2](captures/s_B2.png)

*Figure 5 — Configuration du stockage local et contenu après l'envoi.*

**B3.** La v2 compte **5 709 lignes** (208 présentations à PPV nul retirées). Deux commandes ramènent exactement la v1 :

```powershell
git checkout donnees-v1 -- data/brut/ref-des-medicaments-cnops-2014.xlsx.dvc
dvc checkout data/brut/ref-des-medicaments-cnops-2014.xlsx.dvc
```

**Preuve :** `md5sum` redonne 68a57c72…, soit l'empreinte de A2, et le fichier compte de nouveau 5 917 lignes.

![B3](captures/s_B3.png)

*Figure 6 — Création de la v2, puis aller-retour v2 → v1 → v2, avec l'empreinte et le nombre de lignes à chaque fois.*

**B4.** Le graphe de `dvc dag` :

```text
+---------------------------------------------------+
| data\brut\ref-des-medicaments-cnops-2014.xlsx.dvc |
+---------------------------------------------------+
                          *
                          *
                          *
                    +----------+
                    | preparer |
                    +----------+
                   ***         ***
                  *               *
                **                 ***
        +-----------+                 *
        | entrainer |              ***
        +-----------+             *
                   ***         ***
                      *       *
                       **   **
                     +---------+
                     | evaluer |
                     +---------+
```

| Étape | Dépendances | Paramètres | Sorties |
|---|---|---|---|
| `preparer` | XLSX brut, `preparer.py`, `preparation.py`, `validation.py`, `commun.py` | `graine`, `preparation`, `validation.colonnes`, `.taux_admis`, `.statuts_admis`, `.lignes_min` | `train.csv`, `test.csv` |
| `entrainer` | `train.csv`, `entrainer.py` | `graine`, `entrainement` | `models/model.pkl` |
| `evaluer` | `test.csv`, `model.pkl`, `evaluer.py` | `validation.seuil_f1` | `reports/metrics.json` |

![B4](captures/s_B4.png)

*Figure 7 — Première exécution de `dvc repro` (données v2).*

**B5.** La seconde exécution répond « **Data and pipelines are up to date** » : DVC compare les empreintes des dépendances et des paramètres à celles de `dvc.lock`, et rien n'a changé. Après avoir changé seulement la profondeur, **`entrainer` et `evaluer` sont relancées, mais pas `preparer`**. `entrainement.max_depth` n'est pas un paramètre de `preparer`, et ses dépendances n'ont pas bougé. `evaluer` est relancée parce que `model.pkl`, l'une de ses dépendances, a changé. Au retour à 12, le modèle est repris du cache, sans réentraîner.

![B5](captures/s_B5.png)

*Figure 8 — Seconde exécution, changement de profondeur, retour à 12 (« is cached »).*

**B6.** Avec `dvc exp run -S entrainement.max_depth=…`. C'est DVC qui écrit la valeur dans `params.yaml`, pas moi à la main, et `git checkout` la rétablit.

| Profondeur | F1 (v1) | F1 (v2) | F1 v1, test sans jumeau | F1 v1, entraînement |
|---|---|---|---|---|
| 8 | 0,6760 | 0,6718 | 0,6570 | 0,7506 |
| 12 | 0,7727 | 0,7330 | 0,7329 | 0,9212 |
| **16** | **0,7991** | **0,7746** | **0,7497** | 0,9939 |

**Je retiens 16.** C'est le meilleur F1 sur les deux versions, et il le reste sur les lignes de test sans jumeau, ce qui écarte la simple mémorisation des doublons. L'écart avec l'entraînement (0,99) montre que le modèle apprend presque par cœur : c'est à surveiller. **Le modèle de référence reste à 12**, comme l'impose l'énoncé.

![B6](captures/s_B6.png)

*Figure 9 — `dvc exp show` et le complément sur les lignes sans jumeau.*

**B7.** `src/validation.py` vérifie cinq règles avant toute préparation. Trois d'entre elles : **toutes les colonnes attendues sont présentes** ; **les prix sont numériques, renseignés et positifs** ; **le taux vaut « 0% » ou « 70% »** (la cible en dépend). Message sur la copie sans `PPV` :

```text
FICHIER REFUSE : colonnes manquantes : ['PPV']
```

![B7](captures/s_B7.png)

*Figure 10 — Fichier conforme, copie sans PPV, puis copie avec un taux inconnu et un prix négatif. Code de sortie 1.*

**B8.** `preparer` n'est pas relancée, `entrainer` produit le modèle, puis `evaluer` s'arrête : **F1 = 0,3409**, sous le seuil 0,65, « MODELE REFUSE ». `dvc repro` échoue, et le seuil a été lu dans **`params.yaml`, clé `validation.seuil_f1`**. Rien ne part au registre, et `dvc status` signale `evaluer` comme non à jour.

![B8](captures/s_B8.png)

*Figure 11 — Le pipeline avec une profondeur de 2.*

---

# Phase C — Suivre, enregistrer, promouvoir, servir

**C1.** Données v2 :

| Exécution | F1 | Précision | Rappel |
|---|---|---|---|
| Forêt, profondeur 8 | 0,6718 | 0,7976 | 0,5802 |
| Forêt, profondeur 12 | 0,7330 | 0,8184 | 0,6637 |
| Forêt, profondeur 16 | 0,7746 | 0,8312 | 0,7253 |
| Régression logistique | 0,4811 | 0,6246 | 0,3912 |

![C1](captures/s_C1.png)

*Figure 12 — `python src/experiences_mlflow.py`.*

![Expérience MLflow](captures/m1_experience.png)

*Figure 13 — Expérience `medicaments-R-2023-000316` dans MLflow.*

**C2.** **`max_depth`** est le réglage qui influence le plus le F1 des forêts (de 0,67 à 0,77). Le choix de l'algorithme pèse encore davantage : la logistique est à 0,48. C'est le graphique **Parallel Coordinates Plot** de la vue de comparaison qui permet de l'affirmer : les lignes colorées par F1 montent avec `max_depth`.

![Comparaison](captures/m2_comparaison.png)

*Figure 14 — Vue de comparaison des 4 exécutions : graphique Parallel Coordinates.*

**C3.** La signature compte **9 entrées**. **`ppv` est de type `double`, `generique` de type `long`.** Quand le modèle est servi, MLflow s'en sert pour **vérifier chaque requête** : une colonne manquante ou un type incompatible est refusé avec un message clair (voir C6), avant même d'atteindre le modèle.

![C3](captures/s_C3.png)

*Figure 15 — Signature du modèle de référence.*

**C4.** `remboursement-rf` version 1 (données v1, F1 0,7727), version 2 (données v2, F1 0,7330). `production` sur la v2, `staging` sur la v1. Chargé par `models:/remboursement-rf@production`, le modèle donne au **médicament personnel, ZINOXIME 1.5 G IV (CODE 6118010121968), la probabilité 0,8277**.

![C4](captures/s_C4.png)

*Figure 16 — Enregistrement des deux versions, alias, et prédictions de production et de staging.*

**C5.** **Rien à modifier dans le code.** L'application charge `models:/remboursement-rf@production`, c'est-à-dire un **nom d'alias**, pas un numéro de version. Il suffit de déplacer l'alias : la même commande renvoie alors 0,5622 au lieu de 0,8277. Seule précaution : un service déjà lancé garde en mémoire le modèle chargé à son démarrage, il faut donc le relancer.

![C5](captures/s_C5.png)

*Figure 17 — Même commande avant et après le déplacement de l'alias.*

![Registre](captures/m3_registre_rf.png)

*Figure 18 — État final du registre : `production` sur la version 1. `staging` a suivi les réentraînements du flux Prefect (phase E).*

**C6.**

| Requête | Code HTTP | Réponse |
|---|---|---|
| Valide, médicament personnel | **200** | `{"predictions": [1]}` |
| Sans la variable `dosage` | **400** | `INVALID_PARAMETER_VALUE`, `SCHEMA_ENFORCEMENT_FAILED` : « Model is missing inputs ['dosage'] » |

![C6](captures/s_C6.png)

*Figure 19 — Les deux requêtes sur le port 8000. Le service renvoie la classe, pas la probabilité.*

**C7.** Le problème : le service attend `ecart_br`, `nb_meme_dci`, `injectable`… qu'une application métier ne possède pas. Elle ne connaît que `PPV`, `DCI1`, `FORME`, etc. Lui demander de recalculer ces variables dupliquerait la préparation, avec un risque d'écart silencieux entre l'entraînement et le service.

**Solution proposée :** placer la préparation côté service. Une API (ou un modèle `pyfunc` MLflow) reçoit les colonnes du référentiel, appelle `construire_variables`, puis le modèle. Il faut y joindre une **table des comptes par DCI**, versionnée avec le modèle, car `nb_meme_dci` a besoin de tout le fichier et non d'une ligne.

**Pour un médicament nouveau,** `nb_meme_dci` serait mal calculé : appliquée à une ligne isolée, la fonction renvoie **1**, au lieu de 14 pour ZINOXIME, et la probabilité passe de 0,5622 à **0,6399**. Avec la table, on compterait les présentations existantes + 1. Pour une DCI vraiment nouvelle, la valeur 1 serait alors correcte.

![C7](captures/s_C7.png)

*Figure 20 — Effet de `nb_meme_dci` sur la prédiction du médicament personnel.*

**C8.** `mlflow run .` rend l'exécution **standardisée et traçable**. Le `MLproject` déclare le point d'entrée et ses paramètres typés (`-P profondeur=12`). MLflow crée le run et enregistre de lui-même `source.type = PROJECT`, le point d'entrée (`main`), le backend et le paramètre `profondeur`, qu'une exécution directe n'a pas. Le même projet peut aussi se lancer depuis un dépôt distant.

**Piège rencontré :** sans `MLFLOW_TRACKING_URI`, `mlflow run` a créé son run dans une base locale, puis le script, connecté au serveur, ne le trouvait plus (`Run … not found`). Il faut définir cette variable.

![C8](captures/s_C8.png)

*Figure 21 — Même F1, mais une traçabilité différente.*

---

# Phase D — AutoML et low-code

**D1.** FLAML, 60 s, métrique F1, graine 316 : **LightGBM retenu, F1 de test 0,7829**, contre 0,7330 pour la référence (+0,05), sur les mêmes données v2 et le même découpage.

![D1](captures/s_D1.png)

*Figure 22 — FLAML, budget de 60 s (9 essais).*

**D2.** Avec 120 s : **XGBoost, F1 de test 0,8135**. Il s'améliore ici, mais **un budget plus grand ne le garantit pas**, pour trois raisons. FLAML optimise le score de **sa validation interne**, pas celui du test, et un modèle peut mieux coller à cette validation sans mieux généraliser. La recherche suit un chemin qui dépend de la **vitesse de la machine**, un budget en secondes n'est donc pas reproductible. Enfin, plus d'essais, c'est aussi plus de risque de surapprendre la validation.

![D2](captures/s_D2.png)

*Figure 23 — FLAML, budget de 120 s (12 essais).*

**D3.** H2O AutoML, 10 modèles au plus, graine 316, DeepLearning exclu : en tête, **StackedEnsemble_AllModels**, classé par **AUC** (0,9403). **F1 sur mon jeu de test : 0,8237.** Un second lancement a donné exactement le même classement et le même F1.

![D3](captures/s_D3.png)

*Figure 24 — Classement H2O et F1 de test.*

![H2O Flow](captures/h1_flow_leaderboard.png)

*Figure 25 — H2O Flow : classement du projet nommé d'après le matricule (`Project: R-2023-000316`).*

**D4.** Le meilleur modèle AutoML est le Stacked Ensemble d'H2O (0,8237, devant 0,8135). Il est enregistré sous `remboursement-automl` (alias `production`) et servi sur le port 8100.

| Service | Port | Latence médiane (50 requêtes) | Min / max |
|---|---|---|---|
| `remboursement-rf` | 8000 | **59,2 ms** | 19,6 / 95,0 ms |
| `remboursement-automl` | 8100 | **627,8 ms** | 463,1 / 949,9 ms |

Le service AutoML est **plus de 10 fois plus lent** : chaque requête passe par le serveur Java d'H2O et par tous les modèles de l'ensemble. Il renvoie en revanche la probabilité (`p1` = 0,927).

![D4](captures/s_D4.png)

*Figure 26 — Enregistrement et mesure de latence.*

![Registre AutoML](captures/m4_registre_automl.png)

*Figure 27 — `remboursement-automl`, alias `production`.*

**D5.** Dans Orange, sur le XLSX brut (v2) :

| Colonnes | Rôle | Pourquoi |
|---|---|---|
| `CODE`, `NOM`, `PRESENTATION` | méta | identifiants : le modèle apprendrait des noms, pas une règle |
| `DCI1`, `DOSAGE1`, `UNITE_DOSAGE1` | méta | texte ou trop de valeurs distinctes |
| `TAUX_REMBOURSEMENT` | méta, puis écartée | **elle contient la réponse** : elle sert seulement à construire la cible |
| `PPV`, `PH`, `PRIX_BR`, `PRINCEPS_GENERIQUE`, `FORME` | variables | connues et interprétables |

La cible vient de **Feature Constructor** : `"1" if TAUX_REMBOURSEMENT == "0%" else "0"`. L'échantillon de 75 % est reproductible et stratifié (4 282 lignes, 1 427 restantes).

| Apprenant | AUC | F1 |
|---|---|---|
| **Forêt aléatoire** | **0,879** | **0,714** |
| Régression logistique | 0,831 | 0,566 |
| Naive Bayes | 0,762 | 0,542 |

![Workflow Orange](captures/orange_workflow.png)

*Figure 28 — Workflow `orange/remboursement-R-2023-000316.ows`.*

![Test and Score](captures/orange_test_and_score.png)

*Figure 29 — Test and Score, test sur les données restantes, classe cible 1.*

**D6.** Sur 455 présentations non remboursées, la forêt en a détecté 299 et **en a manqué 156** (34 %).

![Matrice](captures/orange_confusion.png)

*Figure 30 — Matrice de confusion de la forêt.*

**D7.**

| Critère | Code (forêt) | AutoML (H2O / FLAML) | Low-code (Orange) |
|---|---|---|---|
| Performance (F1) | 0,7330 | **0,8237** / 0,8135 | 0,714 (5 colonnes brutes) |
| Reproductibilité | exacte : `dvc repro` + graine (vérifiée sur un clone) | H2O : identique sur 2 lancements ; FLAML : dépend de la machine | `.ows` reproductible, mais découpage propre |
| Traçabilité | Git + DVC + MLflow | par mon script ; le modèle H2O vit dans le serveur | `.ows` versionné, pas de suivi des essais |
| Latence | 59 ms | 628 ms et une JVM | non servi |

**En production, je mettrais le code**, en utilisant l'AutoML pour explorer. Pour un outil d'aide à la décision, reproduire exactement un modèle et l'expliquer compte davantage qu'un gain de F1. L'AutoML montre toutefois qu'il reste de la marge (+0,09) : la bonne suite serait de reprendre le type de modèle trouvé par FLAML (XGBoost) dans le pipeline versionné.

---

# Phase E — Automatiser le réentraînement

**E1.** Le flux `reentrainement-medicaments` enchaîne : `lire_donnees` → `preparer` → `entrainer` → `evaluer` → `controler_qualite` → `enregistrer` (alias `staging`).

- **Exécution normale :** état final **Completed**, version 3 enregistrée avec l'alias `staging`.
- **Profondeur 2 :** la tâche **`controler_qualite`** échoue, avec le message **« F1 0.3409 < seuil 0.65 : modele refuse (validation.seuil_f1, params.yaml) »**. L'état final du flux est **Failed**, et `enregistrer` ne s'exécute jamais.

![Flux normal](captures/p1_flux_normal.png)

*Figure 31 — Graphe de l'exécution normale dans Prefect : le matricule est dans le nom de l'exécution.*

![Flux profondeur 2](captures/p2_flux_profondeur2.png)

*Figure 32 — Profondeur 2 : `controler_qualite` en rouge, exécution Failed.*

![E1](captures/s_E1.png)

*Figure 33 — Journaux des deux exécutions.*

**E2.** Expression cron : **`15 3 1 * *`** (fuseau Africa/Casablanca). Prochaine exécution affichée par l'interface : **2026/12/01 03:15:00 AM**. Le déploiement est « Not Ready » parce qu'aucun worker ne tourne : il en faudra un en marche à cette date pour que l'exécution parte.

![Planification](captures/p4_deploiement_upcoming.png)

*Figure 34 — Déploiement `mensuel` : « At 03:15 AM on day 1 of the month », prochaines exécutions.*

**E3.** Fichier renommé : **3 tentatives** dans les journaux (la première, puis `Retry 1/2` et `Retry 2/2`), puis « Retries are exhausted ». **État final : Failed**. Le fichier a ensuite été remis, et son empreinte vérifiée.

![E3](captures/s_E3.png)

*Figure 35 — Les trois tentatives de `lire_donnees`.*

**E4.** Dans cet ordre : **inject** (toutes les minutes, avec le médicament personnel en JSON) → **http request** (POST sur `http://127.0.0.1:8000/invocations`) → **switch** (`payload.predictions[0]` vaut 1 ?) → **change** (message d'alerte) → **debug** (l'alerte). Une seconde branche traite la valeur 0, et un nœud **catch** signale un service injoignable, pour ne pas confondre « aucune alerte » et « panne ».

![Node-RED](captures/n1_nodered_surveillance.png)

*Figure 36 — Flux `Surveillance R-2023-000316` : deux alertes à une minute d'intervalle (16:01:49, 16:02:49).*

---

# Phase F — Expliquer et auditer le modèle

Modèle de référence, données v1, F1 0,7727.

**F1.**

| Rang | Permutation (F1, test) | MDI (forêt) |
|---|---|---|
| 1 | `nb_meme_dci` 0,2527 | `nb_meme_dci` 0,2773 |
| 2 | `dosage` 0,1599 | `dosage` 0,1582 |
| 3 | `ph` 0,0789 | `ppv` 0,1403 |

Les classements diffèrent à partir du 3e rang. `ppv` et `prix_br` ont une forte MDI (0,1403, 0,1169) mais une faible permutation (0,0589, 0,0397). Deux raisons :

- **La redondance.** `ppv`, `prix_br`, `ph` et `ecart_br` portent presque la même information. Si l'on en mélange une, la forêt s'appuie sur les autres, et le F1 bouge peu.
- **Ce qui est mesuré.** La MDI additionne les baisses d'impureté **sur l'entraînement** et favorise les variables continues, qui offrent beaucoup de seuils. La permutation mesure la perte réelle **sur le test**.

![F1](captures/s_F1.png)

*Figure 37 — `src/xp_importance.py`.*

**F2.** `nb_meme_dci` : un effet **fortement décroissant**, de 0,54 pour une présentation à 0,41 pour 10, 0,14 pour 50, puis un plateau vers 0,13 au-delà de 100. `ppv` : une baisse **sur les petits prix** (0,45 au plus bas, 0,33 à 100 MAD), puis un plateau vers 0,32 dès 200 MAD.

**Les courbes ICE ne sont pas parallèles.** Pour `nb_meme_dci`, certaines présentations perdent jusqu'à 0,91 alors que d'autres gagnent 0,27. **J'en conclus que l'effet dépend des autres variables** : il y a des interactions, et la courbe moyenne cache des comportements très différents.

![PDP et ICE](reports/pdp_ice.png)

*Figure 38 — PDP (pointillés) et ICE (60 présentations). Axe du `ppv` limité à 95 % des valeurs.*

![F2](captures/s_F2.png)

*Figure 39 — Valeurs repères.*

**F3.**

| Élément | Valeur |
|---|---|
| Nom, DCI, CODE | **ZINOXIME 1.5 G IV**, **CEFUROXIME**, **6118010121968** |
| `ppv`, `ph`, `prix_br`, `ecart_br` | 58,1 ; 38,4 ; 58,1 ; 0 |
| `dosage`, `generique`, `nb_meme_dci` | 1,5 ; 1 ; 14 |
| `injectable`, `comprime` | 1 ; 0 |
| Probabilité prédite | **0,5622** |
| Classe | **1 au seuil 0,5 : correctement classé** (taux réel 0 %) |

**Ce résultat est fragile.** Le médicament est dans le test, mais une ligne strictement identique (CODE 6118001271139) est dans l'entraînement. **Sans ce jumeau, P tombe à 0,2219, et le médicament serait mal classé.** Seuls 107 arbres sur 200 votent la classe 1.

**F4.** Valeur de base : **0,3336**. Les trois contributions les plus fortes : **`nb_meme_dci` +0,0823**, **`dosage` +0,0733**, **`ph` +0,0455**.

**Vérification :** 0,3336 + 0,0823 + 0,0733 + 0,0455 − 0,0432 + 0,0303 − 0,0264 + 0,0255 + 0,0235 + 0,0177 = 0,3336 + 0,2286 = **0,5622**, soit exactement la prédiction.

![F3 et F4](captures/s_F3F4.png)

*Figure 40 — Médicament personnel et contributions SHAP.*

![SHAP](reports/shap_medicament.png)

*Figure 41 — Waterfall SHAP, de la moyenne du modèle à 0,562.*

**F5.** Pour le gestionnaire :

> « Le modèle signale ce dossier (ZINOXIME 1,5 G IV) comme probablement non remboursé, surtout parce que cette molécule existe en peu de présentations et que ce dosage de 1,5 g est inhabituel, mais le signal reste faible (56 %, un peu plus de la moitié des arbres). Avant toute décision, comparez-le au ZINOXIME 750 mg, de la même marque, qui est remboursé à 70 %. »

**F6.** En inversant seulement le statut (générique → princeps) : **P = 0,4474**, la classe passe à 0. **Ce contrefactuel n'est pas réaliste.** Le statut princeps ou générique est un fait : un médicament ne devient pas le produit d'origine. Il est aussi **trompeur** : SHAP (−0,0264) et la logistique (F10) disent qu'être générique *réduit* le risque, donc passer à princeps devrait l'augmenter. Si P baisse ici, c'est surtout que le dossier s'éloigne de son jumeau d'entraînement (voir ci-dessous).

**Second contrefactuel, plausible : le même produit au dosage de 750 mg.** Ce dosage existe réellement : **ZINOXIME 750 MG IM/IV est remboursé à 70 %**, et le modèle le voit bien (P = 0,091). En changeant seulement le dosage du médicament personnel (0,75 g) : **P = 0,4109, classe 0**.

**Prudence :** la probabilité fait un **pic exactement sur les valeurs du dossier** (0,56 à 58,1 MAD, 0,43 à 50 MAD, 0,40 à 70 MAD), à cause du jumeau. Beaucoup de petits changements font donc passer sous 0,5. Autre limite : `dosage` ignore l'unité (1,5 G, mais 750 MG pour la même molécule).

![F6](captures/s_F6.png)

*Figure 42 — Contrefactuels et mesure de l'effet du jumeau.*

![Voisins](captures/s_F6b.png)

*Figure 43 — Les 14 présentations de céfuroxime : seule ZINOXIME 1.5 G IV (2 lignes) n'est pas remboursée.*

**F7.** Sur cinq graines, **huit variables gardent leur signe** : `ecart_br` (+0,34), `nb_meme_dci` (−0,06), `injectable`, `ph`, `comprime`, `ppv`, `generique`, `prix_br`. **`dosage` change de signe** (de −0,0012 à +0,0077).

**Pour l'explication finale, je retiens SHAP et non LIME.** Un signe stable ne veut pas dire un signe juste : LIME donne `nb_meme_dci` **négatif** alors que SHAP le donne positif, et attribue +0,34 à `ecart_br` contre +0,02 pour SHAP. LIME approche localement le modèle avec des **tranches** (`ecart_br <= 0`, qui regroupe la grande majorité des lignes), alors que TreeSHAP calcule sur le modèle lui-même. Les deux s'accordent sur le signe de `injectable` (négatif) mais pas sur l'essentiel : je ne communiquerais rien à partir de LIME seul.

![F7](captures/s_F7.png)

*Figure 44 — LIME sur cinq graines.*

**F8.**

| Modèle | Groupe | Prédit 1 | Fausses alertes | Rappel |
|---|---|---|---|---|
| Référence (F1 0,7727) | Princeps | 42,37 % | **13,87 %** | 83,07 % |
| | Générique | 14,86 % | **1,86 %** | 53,30 % |
| Sans `generique` (F1 0,7241) | Princeps | 36,18 % | **10,29 %** | 73,16 % |
| | Générique | 13,89 % | **2,60 %** | 47,25 % |

**L'écart de fausses alertes diminue (12,01 → 7,69 points) mais ne disparaît pas**, et le F1 perd 0,05. D'abord, les taux réels diffèrent (41,18 % de non-remboursement chez les princeps, 25,28 % chez les génériques). Ensuite, d'autres variables portent la même information : `nb_meme_dci` (médiane 6 pour les princeps, 24 pour les génériques, corrélation 0,32) et les prix. Retirer une colonne ne retire pas ce qu'elle représente.

**Qui serait pénalisé ?**
- Les **laboratoires de princeps et leurs patients** : un princeps remboursable a sept fois plus de risque d'être signalé à tort, donc examiné et retardé.
- Les **gestionnaires et la CNOPS** : côté génériques, près d'une présentation non remboursée sur deux échappe au signalement (rappel 53 %). Les génériques sont donc moins bien contrôlés.

![F8](captures/s_F8.png)

*Figure 45 — Fairlearn, avec et sans la variable `generique`.*

**F9.** **Non, PRIX_BR ne serait pas connue** pour un médicament nouveau au moment voulu, puisqu'elle est fixée pendant la procédure de remboursement. **Pour cet usage, c'est une fuite de données temporelle.** Sans `prix_br` ni `ecart_br`, le F1 passe de **0,7727 à 0,7616**, soit −0,0111.

Un indice confirme la fuite : quand `prix_br < ppv`, le taux de non-remboursement est de **0 %** sur l'entraînement. **Je conclus** que la perte est faible : pour un médicament nouveau, il faut utiliser le modèle à 7 variables. Le modèle à 9 variables n'a de sens que pour contrôler des dossiers existants, dont la base de remboursement est connue.

![F9](captures/s_F9.png)

*Figure 46 — Effet du retrait de `prix_br` et `ecart_br`.*

**F10.** Logistique standardisée : **F1 0,4994 contre 0,7727** pour la forêt. Le coefficient de `generique` est **négatif (−0,201)** : être générique réduit le risque. Son rapport de cotes est de **0,818 par écart-type**, soit **0,668 entre générique et princeps** (cote multipliée par 0,67, toutes choses égales).

Règles de l'arbre de profondeur 2 (F1 0,6122) :

1. **SI** `nb_meme_dci` ≤ 15,5 **ET** `ecart_br` ≤ 0,1 **ALORS** non remboursé (1 207 lignes contre 1 104 : majorité faible) ;
2. **SINON** remboursé.

Le médicament personnel (14 ; 0) suit la règle 1.

**L'écart de F1 (0,27) révèle une relation non linéaire, avec des interactions.** Le taux de non-remboursement chute par paliers avec `nb_meme_dci` (60 %, 46 %, 34 %, 19 %, 6,5 %), n'est pas monotone avec le prix (50 %, 35 %, 27 %, 25 %, 31 %), et l'effet d'une variable dépend des autres (ICE de F2). Une somme pondérée de variables ne peut pas représenter cela.

![F10](captures/s_F10.png)

*Figure 47 — Logistique et règles de l'arbre.*

**F11.** Orange (add-on Explain, mêmes 9 variables, même `train.csv`) : prédiction **0,5154**, base 0,3902.

| Cause | Orange | SHAP en Python |
|---|---|---|
| `dosage` | **+0,0666** | **+0,0733** |
| `nb_meme_dci` | +0,0344 | **+0,0823** |
| `ph` | **+0,0430** | +0,0455 |
| `injectable` | −0,0843 (−0,0480 et −0,0363) | −0,0432 |

**En additionnant les colonnes d'une même variable, les deux premières causes qui poussent vers la classe 1 ne sont pas les mêmes :** `dosage` et `ph` pour Orange, `nb_meme_dci` et `dosage` pour SHAP. Seul `dosage` est commun, mais les signes concordent et les trois mêmes variables reviennent. Deux raisons possibles de l'écart :

1. **Ce n'est pas le même modèle.** Orange applique sa propre forêt (`min_samples_split` 5, autre graine) et traite `generique`, `injectable`, `comprime` en catégories, découpées en deux colonnes. D'où P = 0,52 au lieu de 0,56.
2. **Ce n'est pas le même calcul.** Orange estime SHAP avec un échantillon de fond (base 0,39 contre 0,33), là où `TreeExplainer` calcule exactement.

**Piège évité :** ma première exécution donnait P = 0,61 et plaçait `ecart_br` en tête. La capture affichait `ecart_br = -167.42` au lieu de 0 : avec un CSV d'une seule ligne, Orange avait mal typé cette colonne et l'avait remplacée par une moyenne. Le script force désormais les types et vérifie les valeurs reçues par le modèle.

![Explain Prediction](captures/orange_explain_prediction.png)

*Figure 48 — Explain Prediction pour le médicament personnel, classe cible 1.*

![Workflow Explain](captures/orange_explain_workflow.png)

*Figure 49 — Workflow `orange/explication-R-2023-000316.ows`.*

![F11](captures/s_F11.png)

*Figure 50 — Valeurs relevées dans le widget.*

**F12.** Graphiques et `MODEL_CARD.md` sont joints au run du modèle de production (version 1, `4110b73b…`), dossier `explications/`. **La rubrique la plus difficile a été « Limites connues »**, parce qu'elle ne se remplit pas en lisant une sortie : il a fallu chercher ce qui ne va pas. C'est en essayant d'expliquer un pic de probabilité que j'ai trouvé les doublons, et leur effet sur le F1 n'apparaissait dans aucune métrique.

![Artefacts](captures/m5_production_artefacts.png)

*Figure 51 — Run de production : explications et fiche modèle dans MLflow.*

**F13.** La tâche `controler_explicabilite` s'ajoute au flux, entre le contrôle de qualité et l'enregistrement. **Critères :** (1) liste blanche des 9 variables imposées ; (2) aucune variable au-delà de 60 % de l'importance par permutation (`explications.part_max`).

| Modèle | F1 | Variable en tête | Résultat |
|---|---|---|---|
| Référence | 0,7727 | `nb_meme_dci`, 32,0 % | accepté, version 4 enregistrée |
| Avec `decision_cnops` (3 % inversés) | **0,9544** | `decision_cnops`, **91,8 %** | **refusé** : « variables non autorisees ['decision_cnops'] » |

Le modèle refusé passe le contrôle de qualité (F1 0,9544 ≥ 0,65) : **seule l'explication permet de l'arrêter**. Il serait aussi tombé sur le critère 2, même sous un nom anodin.

![F13](captures/s_F13.png)

*Figure 52 — Les deux exécutions du flux.*

![Fuite refusée](captures/p6_flux_fuite_refusee.png)

*Figure 53 — Exécution refusée : `controler_explicabilite` en rouge, `enregistrer` absent.*

---

# Reproductibilité

**Sur un clone neuf** (`git clone`, `dvc pull`, `dvc repro --force`), on retrouve le **même modèle, à l'octet près** (MD5 3a182034) et le même F1. Sur une autre machine, il faudrait aussi copier le stockage `../stockage-dvc`, qui reste local.

![Clone neuf](captures/s_portabilite.png)

*Figure 54 — Rejeu complet depuis un clone.*

**`run_synthese2.ps1`** rejoue et vérifie la partie déterministe : données, pipeline v1 et v2, règles, registre, service, explications, et les deux refus du flux. **20 vérifications, toutes passées, en 368 s.** FLAML, H2O, Orange, Node-RED et les captures ne sont pas rejoués par ce script (voir `README.md`) : leurs sorties sont celles de ce compte rendu.

![Rejeu](captures/s_run.png)

*Figure 55 — Rejeu vérifié.*

Les sorties de `git log --oneline`, `dvc exp show` et `dvc dag` sont dans `reports/`.

---

# Difficultés rencontrées

| Problème | Cause | Solution |
|---|---|---|
| F1 trompeur, pic de probabilité sur le médicament personnel | Doublons stricts entre entraînement et test | Mesuré (0,9385 / 0,7329) et signalé dans la fiche modèle ; le découpage imposé reste celui de l'énoncé |
| `mlflow run` : « Run not found » | Sans `MLFLOW_TRACKING_URI`, le run est créé dans une base locale | Variable définie avant `mlflow run` |
| Commits « B6 » et « B8 » à corriger | Un remplacement `sed` avait inséré un saut de ligne dans `preparer.py` et `evaluer.py`, et rendu la sortie de B8 invalide | Code corrigé, B8 rejouée, nouveaux commits : l'historique n'a pas été réécrit |
| `dvc status` signale `metrics.json` | Fins de ligne CRLF sous Windows, LF dans Git | Sorties écrites en LF ; mêmes empreintes sur toute machine |
| Capture H2O à refaire | Le classement vit dans la mémoire du serveur, déjà arrêté | H2O relancé : résultats identiques |
| Orange expliquait un dossier faux (`ecart_br = -167.42`) | CSV d'une ligne : type mal deviné, valeur remplacée | Types forcés, valeurs reçues vérifiées ; seule la capture a révélé l'erreur |
| DLL bloquées par Smart App Control (numba 0.68.1, matplotlib 3.11.2) | Réglage de sécurité de Windows, laissé intact | numba 0.67.0, matplotlib 3.11.1 |
