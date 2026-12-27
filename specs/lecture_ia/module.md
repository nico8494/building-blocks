# Lecture de documents par IA

## Responsabilité

Envoie une image ou un PDF, avec une consigne qui décrit la réponse JSON attendue, à un modèle
de vision (Scaleway Generative APIs, point d'accès compatible OpenAI) et rend un résultat qui
ne lève jamais d'erreur : la réponse, contrôlée par une fonction fournie par l'application, ou
un motif d'échec explicite. Chaque appel est tracé par une fonction fournie par l'application.

Ne fait pas : choisir la consigne, les champs attendus ou les contrôles métier (fournis par
l'application), calculer une valeur métier, accéder à la base de l'application.

## Entrées et sorties

| Sens | Contrat | Avec |
|---|---|---|
| Entrée | Configuration (REQ-LIA-001), consigne, données d'accompagnement, documents (REQ-LIA-002), contrôle, trace et transport facultatifs | application appelante |
| Sortie | Résultat : réussite, valeur contrôlée ou motif d'échec, durée, modèle (REQ-LIA-003) | application appelante |

## Invariants

Aucun montant ni aucune valeur métier n'est calculé ici : le building block ne fait que lire
(voir les invariants de chaque application appelante).

## Exigences

Voir `REQ-LIA.md`.
