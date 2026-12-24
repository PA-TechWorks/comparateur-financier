# Sécurité

Signalez une faille en privé, depuis l'onglet **Security** du dépôt, « Report a vulnerability », si l'option est proposée. Sinon, ouvrez une issue demandant un contact, sans donner de détails.

L'application écoute uniquement sur votre ordinateur (`localhost`), ne demande aucun identifiant et n'envoie que le nom ou le SIREN recherché aux API publiques.

Les fichiers FEC sont lus en mémoire, sans envoi ni enregistrement. Un test vérifie que leur lecture n'utilise ni internet ni le disque, et `.gitignore` écarte les noms de FEC habituels. Ne joignez jamais un FEC réel à une issue.
