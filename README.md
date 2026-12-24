# Comparateur financier : les ratios d'une entreprise face à son secteur

[![tests](https://github.com/PA-TechWorks/comparateur-financier/actions/workflows/tests.yml/badge.svg)](https://github.com/PA-TechWorks/comparateur-financier/actions/workflows/tests.yml)

Outil gratuit et open source d'**analyse financière** pour les entreprises françaises. À partir d'un **nom**, d'un **SIREN** ou de vos **fichiers FEC** (fichier des écritures comptables), il compare les **ratios financiers** à ceux du même **secteur d'activité (code NAF)** et de la même taille, puis signale les écarts à examiner.

![Comparaison des ratios d'une boulangerie fictive avec son secteur](docs/capture.png)

*Exemple fictif : entreprise et chiffres inventés.*

## Pour qui ?

- **Collaborateurs comptables et experts-comptables** : préparer un rendez-vous bilan avec des repères sectoriels.
- **Auditeurs et commissaires aux comptes** : repérer des ratios atypiques lors d'une première prise de connaissance.
- **Contrôleurs de gestion, DAF et dirigeants** : situer la marge, le BFR ou l'endettement face aux concurrents.
- **Étudiants en DCG, DSCG ou master CCA** : s'entraîner à l'analyse financière sur des comptes publics.

## Démarrer

1. Installez [Python](https://www.python.org/downloads/) 3.11 ou plus récent. Sous Windows, cochez « Add python.exe to PATH ».
2. Sur cette page, cliquez sur **Code**, puis **Download ZIP**, et décompressez le dossier.
3. Double-cliquez sur le lanceur :
   - Windows : `lancer-windows.bat`
   - Mac : `lancer-mac-linux.command` (si le système le bloque : clic droit, puis Ouvrir)

L'application s'ouvre dans le navigateur. Trois choix :

- **Une entreprise** : ses comptes publics, par nom, SIREN ou numéro de TVA.
- **Mes fichiers FEC** : un ou plusieurs FEC, pour plusieurs exercices ou plusieurs dossiers.
- **Exemple fictif** : pour découvrir l'outil sans internet.

<details>
<summary>En ligne de commande</summary>

```sh
pip install -r requirements.txt
streamlit run app.py
```
</details>

## Ce que vous obtenez

- Le CA, l'EBE et le résultat net, avec leur **variation sur un an**.
- Les **points à surveiller** et les **points favorables**, en phrases.
- La **place de chaque ratio dans le secteur**, sur un seul graphique, et le détail en tableau.
- L'**évolution sur plusieurs exercices**, quand les comptes sont disponibles.
- Des alertes de lecture : CAF négative, capitaux propres négatifs, holding, comptes consolidés, données confidentielles.
- La **comparaison de plusieurs dossiers** côte à côte, à partir de leurs FEC.
- Un **export pour Excel** (CSV).

## Ratios comparés

| Thème | Ratios |
|---|---|
| Rentabilité | Marge d'EBE, résultat courant / CA, CAF / CA |
| Structure financière | Autonomie financière, taux d'endettement, capacité de remboursement |
| Liquidité et cycle d'exploitation | Liquidité, BFR en jours de CA, crédit clients, rotation des stocks |
| Investissement | Vétusté des immobilisations |

## Fichiers FEC et données confidentielles

- Les FEC sont lus en mémoire, sur votre ordinateur. L'application ne les envoie pas et ne les enregistre pas.
- Les noms de tiers, les comptes auxiliaires et les libellés ne sont pas chargés dans les calculs. Seuls des totaux par compte sont gardés, jusqu'à ce que vous quittiez la page.
- Le SIREN du dossier est masqué par défaut et n'est transmis à aucun service. Vous saisissez vous-même le code NAF.
- L'analyse des FEC est refusée si l'application est ouverte depuis un site internet.
- L'export Excel contient les ratios du dossier : rangez-le comme tout document de travail.
- Respectez les règles de votre cabinet et le secret professionnel avant d'utiliser le FEC d'un client.

Contrôles faits à la lecture : équilibre débit et crédit, écritures déséquilibrées, montants et dates illisibles, dates hors exercice, à-nouveaux absents. Pour un exercice qui ne dure pas 12 mois, les ratios en jours et la capacité de remboursement sont ramenés à 12 mois. Ce n'est pas un test de conformité fiscale du FEC.

Les ratios suivent les définitions INPI/BCE, à partir des soldes des comptes. Sur une liasse fictive, les 11 ratios sont identiques à ceux calculés case par case. De légers écarts avec la liasse sont normaux : compensations entre tiers, comptes 16 et 45 classés en dettes financières, retraitements de fin d'exercice.

## Questions fréquentes

**D'où viennent les données ?**
De l'open data public : [ratios financiers BCE/INPI](https://www.data.gouv.fr/datasets/ratios-financiers-bce-inpi), [indicateurs sectoriels](https://www.data.gouv.fr/datasets/indicateurs-sectoriels-financiers-bce-inpi) et [API Recherche d'entreprises](https://recherche-entreprises.api.gouv.fr/docs/). Aucun compte ni clé n'est nécessaire.

**Comment le groupe de comparaison est-il choisi ?**
Code NAF le plus précis disponible, même tranche de chiffre d'affaires (toutes tailles si le CA est confidentiel), exercice le plus proche. Chaque groupe de la source compte au moins 50 bilans. Le groupe retenu est toujours affiché.

**Que devient le code NAF avec la NAF 2025 ?**
Toutes les entreprises changent de code au 1er janvier 2027, mais les données sectorielles utilisent l'ancienne nomenclature. L'application ramène le nouveau code à l'ancien et l'indique. Quand un nouveau code regroupe plusieurs anciennes activités, elle compare à un secteur plus large et le signale.

**Que veut dire « à surveiller » ?**
Le ratio sort de la moitié centrale du secteur, du côté généralement défavorable. Le BFR, les stocks et la vétusté ne sont pas jugés, car leur lecture dépend de l'activité.

**Et « non interprétable » ?**
Le calcul existe, mais n'a pas de sens économique : endettement avec des capitaux propres négatifs, capacité de remboursement avec une CAF négative, ratio sur un CA nul, résultat supérieur au CA (holding). « À vérifier » signale un zéro qui peut cacher une donnée manquante.

**Mes recherches sont-elles envoyées quelque part ?**
L'application tourne sur votre ordinateur. Pour une entreprise, seuls le nom ou le SIREN recherchés sont transmis aux API publiques citées ci-dessus. Pour un FEC, rien n'est transmis.

**D'où viennent les formules ?**
De la [documentation officielle du jeu de données](https://data.economie.gouv.fr/explore/dataset/ratios_inpi_bce/information/), qui les donne case par case de la liasse fiscale. Deux pièges : la « vétusté » y mesure la part *non* amortie des immobilisations, et l'« autonomie financière » des comptes simplifiés y est calculée avec les dettes. L'application ne juge donc pas ce second ratio, et indique l'autonomie habituelle quand elle peut la recalculer.

**Une entreprise est introuvable, pourquoi ?**
Ses comptes ne sont pas déposés, ou ils sont confidentiels.

**Les données sectorielles ne se chargent pas, que faire ?**
Les ratios de l'entreprise restent affichés. Vous pouvez aussi importer vous-même le fichier CSV téléchargé depuis data.gouv.fr. En temps normal, l'application le télécharge seule (environ 12 Mo) et le garde six mois dans le dossier `data`.

## Limites

- Projet étudiant, en version initiale. Les tests automatiques utilisent des données fictives, et l'application a été essayée sur quelques vraies sociétés : recoupez les résultats avec les comptes déposés.
- La lecture des FEC n'a été testée que sur des fichiers fictifs : comparez les premiers résultats avec la liasse.
- Les données sectorielles peuvent être plus anciennes que les comptes. L'écart est affiché.
- Dans la source, un zéro peut cacher une donnée manquante. L'application le signale.
- La comparaison est peu pertinente pour une holding ou des comptes consolidés.
- L'outil aide à se poser des questions. Il ne remplace ni une revue analytique documentée, ni l'avis d'un professionnel, et ne constitue pas un conseil d'investissement.

## Pour les développeurs

| Fichier | Rôle |
|---|---|
| `app.py` | Interface Streamlit : choix et saisies |
| `comparateur/affichage.py` | Affichage d'une analyse, graphiques |
| `comparateur/fec.py` | Lecture des FEC en mémoire, ratios depuis les soldes |
| `comparateur/analyse.py` | Calculs, positions, alertes, export |
| `comparateur/donnees.py` | API, cache et requêtes SQL (DuckDB) |
| `comparateur/ratios.py` | Ratios suivis et sens de lecture |
| `comparateur/naf2025.json` | Correspondance indicative entre NAF 2025 et ancienne NAF |
| `demo/` | Génération des données et des FEC fictifs |

Pour contribuer, voir [CONTRIBUTING.md](CONTRIBUTING.md). Historique : [CHANGELOG.md](CHANGELOG.md).

## Rôle de l'IA

Le code et la documentation de la première version ont été écrits par un assistant IA (Claude) à la demande de PA-TechWorks.

## Licence

Code sous [licence MIT](LICENSE). Données INPI/BCE sous Licence Ouverte 2.0.
