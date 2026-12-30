# Redressement d'une photo

## Responsabilité

À partir d'une photo d'un objet à quatre côtés (document, carte, plaque, étiquette, tableau…),
propose les 4 coins d'un cadre qui contient l'objet, puis rend l'image redressée et recadrée
selon 4 coins, proposés ou choisis par l'utilisateur, avec une vignette. Traitement local, sans
IA ni réseau ; ne lève jamais d'erreur : un résultat ou un motif d'échec explicite.

Ne fait pas : reconnaître ou lire l'objet, corriger une surface courbe, conserver une photo,
faire déplacer les coins à l'écran (application appelante).

## Entrées et sorties

| Sens | Contrat | Avec |
|---|---|---|
| Entrée | Photo (contenu binaire, REQ-RED-001), seuil de certitude facultatif (REQ-RED-002) | application appelante |
| Sortie | Proposition : trouvé ou non, 4 coins, certitude, ou motif d'échec (REQ-RED-002) | application appelante |
| Entrée | Photo, 4 coins (REQ-RED-003), tailles et poids visé facultatifs (REQ-RED-004) | application appelante |
| Sortie | Image redressée et vignette en WebP, ou motif d'échec (REQ-RED-003, REQ-RED-004) | application appelante |

## Invariants

Aucune photo ni aucune métadonnée n'est conservée, journalisée ou transmise (REQ-RED-005).

## Exigences

Voir `REQ-RED.md`.
