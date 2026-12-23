# Contribuer

Les retours de comptables et d'auditeurs sont aussi utiles que le code : un ratio mal interprété est un bug.

1. Ouvrez une [issue](https://github.com/PA-TechWorks/comparateur-financier/issues) pour décrire le problème ou l'idée.
2. Installez les outils : `pip install -r requirements-dev.txt`
3. Avant une pull request : `ruff check .` puis `python -m pytest`

Toute règle comptable ajoutée doit avoir son test. N'utilisez que des données publiques ou fictives, jamais un dossier client.
