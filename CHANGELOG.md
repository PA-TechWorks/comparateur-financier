# Historique

## 1.5.1 (2026-12-24)

- Correction : un séparateur en trop en fin de ligne décalait les colonnes du FEC et faussait les ratios.
- Correction : afficher les SIREN ou changer de dossier n'efface plus le dossier choisi ni le code NAF saisi.
- Correction : une date fausse dans le nom du fichier ou dans une écriture ne fausse plus la durée de l'exercice.
- Exercice qui ne dure pas 12 mois : ratios en jours et capacité de remboursement ramenés à 12 mois.
- Dates JJ/MM/AAAA ou AAAA-MM-JJ et montants « 1.234,56 » acceptés ; les anomalies indiquent la ligne à vérifier.
- Nouveau plan comptable appliqué selon la date d'ouverture de l'exercice.

## 1.5.0 (2026-12-24)

- Nouveau : analyse d'un ou plusieurs FEC, par exercice et par entreprise, avec comparaison des dossiers côte à côte.
- Confidentialité : FEC lus en mémoire, sans envoi ni enregistrement, SIREN masqué, tiers et libellés ignorés.
- Interface revue : trois choix au départ, onglets Synthèse, Tous les ratios et Évolution, points de vigilance regroupés.
- Un seul graphique situe tous les ratios dans le secteur.

## 1.4.0 (2026-12-24)

Évaluation sur 800 vrais bilans.

- NAF 2025, en vigueur le 1er janvier 2027 : les nouveaux codes sont ramenés aux anciens, ceux des données sectorielles.
- Correction : un résultat, une CAF ou un EBE supérieurs au CA (holding) ne sont plus jugés favorables.
- Correction : une rotation des stocks à zéro est signalée « à vérifier » pour les comptes consolidés.
- Une réponse abîmée du service public donne un message clair au lieu d'une erreur technique.
- Recherche par numéro de TVA, et SIREN avec points ou tirets.

## 1.3.0 (2026-12-24)

- Recherche par nom d'entreprise, SIREN ou SIRET.
- Variation sur un an du CA, de l'EBE et du résultat net.
- Signaux en couleur dans le tableau.
- Autonomie financière habituelle recalculée pour les comptes simplifiés.

## 1.2.1 (2026-12-23)

- Correction : la position dans le secteur n'est plus affichée pour un ratio non interprétable ou à vérifier.
- Sécurité : l'export Excel neutralise aussi les formules déguisées en nombre négatif.
- Sécurité : nom d'entreprise affiché en texte brut et taille du téléchargement limitée.

## 1.2.0 (2026-12-23)

Premiers essais sur de vraies entreprises.

- Correction : connexion impossible avec un antivirus ou un réseau d'entreprise qui contrôle les connexions sécurisées.
- Correction : la vétusté est la part non amortie des immobilisations, et non le degré d'amortissement.
- Correction : l'autonomie financière des comptes simplifiés n'est plus jugée, car la source la calcule avec les dettes.
- Correction : une capacité de remboursement à zéro est signalée « à vérifier ».
- Correction : un CA confidentiel n'est plus assimilé à un CA inférieur à 2 M€.
- Unités de la liquidité et de la capacité de remboursement, nombre de bilans du groupe affiché.

## 1.1.0 (2026-12-23)

- Correction : une capacité de remboursement ou un endettement négatifs ne sont plus jugés favorables.
- Correction : un zéro douteux est signalé « à vérifier » au lieu d'être interprété.
- « Dans la moyenne » devient « Dans la moitié centrale », plus exact pour un intervalle interquartile.
- Noms de colonnes protégés dans les requêtes SQL, contrôle du code et versions encadrées.

## 1.0.0 (2026-12-23)

- Première version.
