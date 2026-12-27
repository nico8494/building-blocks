# Lecture de documents par IA

## Responsabilité

Envoie une image ou un PDF, avec une consigne et le schéma de réponse attendu, à un modèle de
vision (Scaleway Generative APIs, point d'accès compatible OpenAI) et rend une réponse JSON
contrôlée : conforme au schéma, dans le délai, avec une erreur explicite sinon. Chaque appel
est tracé par une fonction fournie par l'application.

Ne fait pas : choisir la consigne, les champs attendus ou les contrôles métier (fournis par
l'application), calculer une valeur métier, accéder à la base de l'application.

## Entrées et sorties

| Sens | Contrat | Avec |
|---|---|---|
| Entrée | Document (image ou PDF), consigne, schéma de réponse, configuration (clé, modèle, délai) | application appelante |
| Sortie | Réponse JSON conforme au schéma, ou erreur de lecture | application appelante |

## Invariants

Aucun montant ni aucune valeur métier n'est calculé ici : le building block ne fait que lire
(voir les invariants de chaque application appelante).

## Exigences

Voir `REQ-LIA.md`.
