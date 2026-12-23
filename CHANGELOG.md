# Historique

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
