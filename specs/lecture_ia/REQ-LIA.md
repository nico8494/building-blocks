# Lecture de documents par IA — exigences

Décision de Nicolas du 27/12/2026 (REQ-USINE-017 de l'usine) : la partie générique de la
lecture des pièces de Nexio Compta (`affectation/ia.py`) devient un building block, utilisé
d'abord par la cave à vin pour les étiquettes. Le building block ne fait que lire : consigne,
champs attendus et contrôles sont fournis par l'application appelante ; il ne calcule aucune
valeur métier et n'accède à aucune base. Bibliothèque standard seulement (aucun extra).

## REQ-LIA-001 — Configuration du service

- **Statut** : validée
- **Contexte** : chaque application a sa propre clé Scaleway et ses propres variables
  d'environnement ; la clé est un secret.

### Règle

| Élément | Valeur |
|---|---|
| Configuration | adresse du service, modèle, clé, délai maximal en secondes |
| Valeurs par défaut | adresse `https://api.scaleway.ai/v1`, modèle `mistral-small-3.2-24b-instruct-2506`, délai 30 s |
| Lecture depuis l'environnement | fonction qui reçoit l'environnement et un préfixe propre à l'application, et lit `<PRÉFIXE>_IA_CLE`, `<PRÉFIXE>_IA_URL`, `<PRÉFIXE>_IA_MODELE` ; adresse ou modèle absents ou vides : valeur par défaut |
| Clé absente ou vide | aucune configuration (valeur nulle) : la lecture est indisponible, sans erreur |
| Secret | la clé n'apparaît ni dans la représentation textuelle de la configuration, ni dans un message d'erreur ou de trace |

### Critères d'acceptation

- Environnement `{"CAVE_IA_CLE": "cle-fictive"}`, préfixe `CAVE` : adresse
  `https://api.scaleway.ai/v1`, modèle `mistral-small-3.2-24b-instruct-2506`, délai 30, clé
  `cle-fictive`.
- Environnement `{"CAVE_IA_CLE": "k", "CAVE_IA_URL": "https://exemple.test/v1",
  "CAVE_IA_MODELE": "modele-test"}` : adresse `https://exemple.test/v1`, modèle `modele-test`.
- Environnement sans `CAVE_IA_CLE`, ou avec `CAVE_IA_CLE` vide : aucune configuration.
- La représentation textuelle d'une configuration de clé `cle-fictive` ne contient pas
  `cle-fictive`.

## REQ-LIA-002 — Envoi d'un document au modèle de vision

- **Statut** : validée
- **Contexte** : même requête que Nexio Compta aujourd'hui (point d'accès compatible OpenAI de
  Scaleway Generative APIs).

### Règle

| Élément | Valeur |
|---|---|
| Entrées fournies par l'application | consigne (texte), données d'accompagnement (objet JSON, éventuellement vide), un ou plusieurs documents (nom, type, contenu binaire) |
| Types de document acceptés | `image/jpeg`, `image/png`, `image/webp`, `application/pdf` ; tout autre type : échec « type de document non pris en charge : <type> », sans appel au service |
| Aucun document | échec « aucun document à lire », sans appel au service |
| Requête | une seule, `POST <adresse>/chat/completions` (une barre finale de l'adresse est ignorée), en-tête `Authorization: Bearer <clé>`, corps JSON : `model`, `temperature` 0, `response_format` `{"type": "json_object"}`, message système = la consigne, message utilisateur = les données d'accompagnement en texte JSON (caractères non ASCII conservés), puis chaque document en `image_url` `data:<type>;base64,<contenu>`, dans l'ordre fourni |
| Délai | celui de la configuration |
| Nouvelle tentative | aucune |
| Réponse attendue | le contenu du premier choix (`choices[0].message.content`), lu comme un objet JSON |

### Critères d'acceptation

- Avec un transport simulé, la consigne « Lis l'étiquette. », les données `{"langue": "fr"}`
  et un document PNG de contenu `b"\x89PNG"` : une seule requête vers
  `https://api.scaleway.ai/v1/chat/completions`, `temperature` 0, `response_format`
  `{"type": "json_object"}`, deux messages ; le second contient d'abord le texte
  `{"langue": "fr"}`, puis l'URL `data:image/png;base64,iVBORw==`.
- Adresse configurée `https://exemple.test/v1/` : requête vers
  `https://exemple.test/v1/chat/completions`.
- Document de type `text/plain` : échec « type de document non pris en charge : text/plain »,
  aucun appel au transport.

## REQ-LIA-003 — Résultat de la lecture et contrôle par l'application

- **Statut** : validée
- **Contexte** : l'IA ne fait que lire ; ce qu'elle rend n'est utilisable qu'après les contrôles
  codés de l'application (chez Nexio Compta, HT + TVA = TTC ; chez la cave à vin, par exemple,
  un millésime plausible). Une lecture ne fait jamais planter l'application.

### Règle

| Élément | Valeur |
|---|---|
| Résultat | toujours rendu, jamais d'exception : réussite (oui/non), valeur (réponse contrôlée, ou nulle en cas d'échec), motif d'échec (ou nul), durée en millisecondes (entier), modèle utilisé |
| Contrôle | fonction facultative fournie par l'application, appelée avec la réponse lue ; ce qu'elle renvoie devient la valeur ; si elle lève `ValueError`, la lecture échoue ; sans contrôle, la valeur est la réponse lue |
| Motifs d'échec | réponse HTTP d'erreur : « Le service d'IA a répondu <code> » ; délai dépassé : « délai de <n> s dépassé » ; réponse absente, non JSON, sans `choices` ou dont le contenu n'est pas un objet JSON : « Réponse du service d'IA absente ou illisible » ; contrôle refusé : « réponse refusée : <message du contrôle> » ; toute autre erreur : « erreur du service (<nom du type d'erreur>) » ; plus les deux échecs de REQ-LIA-002 |
| Secret | aucun motif ne contient la clé, même si le service la renvoie dans sa réponse |

### Critères d'acceptation

- Transport simulé qui renvoie le contenu `{"millesime": 2019}` et aucun contrôle : réussite,
  valeur `{"millesime": 2019}`, motif nul, modèle `mistral-small-3.2-24b-instruct-2506`.
- Même réponse, contrôle qui lève `ValueError("millésime hors plage")` : échec, valeur nulle,
  motif « réponse refusée : millésime hors plage ».
- Même réponse, contrôle qui renvoie `2019` : réussite, valeur `2019`.
- Transport simulé qui répond HTTP 503 : motif « Le service d'IA a répondu 503 ».
- Transport simulé qui dépasse le délai (configuration à 30 s) : motif « délai de 30 s
  dépassé ».
- Contenu `pas du json` : motif « Réponse du service d'IA absente ou illisible ».
- Transport simulé qui lève `RuntimeError` : motif « erreur du service (RuntimeError) ».
- Configuration de clé `cle-fictive`, transport qui répond HTTP 401 avec un corps contenant
  `cle-fictive` : le motif ne contient pas `cle-fictive`.

## REQ-LIA-004 — Trace de chaque appel

- **Statut** : validée
- **Contexte** : Nexio Compta trace chaque appel à l'IA (REQ-AFF-014) ; le building block ne
  connaît pas la base de l'application, qui fournit la fonction de trace.

### Règle

| Élément | Valeur |
|---|---|
| Fonction de trace | facultative, fournie par l'application avec un libellé d'usage (texte libre, par exemple « étiquette ») |
| Appel | exactement une fois par lecture, réussie ou en échec, y compris pour les échecs sans appel au service (REQ-LIA-002) |
| Contenu transmis | usage, modèle, durée en millisecondes, réussite, motif d'échec ; jamais le document, la consigne, les données d'accompagnement ni la valeur lue |
| Erreur de la fonction de trace | n'interrompt pas la lecture : le résultat est rendu tel quel |

### Critères d'acceptation

- Lecture réussie, usage « étiquette », trace fournie : la trace est appelée une fois avec usage
  « étiquette », réussite oui, motif nul, une durée entière positive ou nulle et le modèle ; ses
  arguments ne contiennent ni le contenu du document ni `{"millesime": 2019}`.
- Lecture en échec (HTTP 503) : la trace est appelée une fois, réussite non, motif « Le
  service d'IA a répondu 503 ».
- Document de type `text/plain` : la trace est appelée une fois, réussite non.
- Fonction de trace qui lève `RuntimeError` sur une lecture réussie : le résultat reste une
  réussite.

## REQ-LIA-005 — Tests sans réseau

- **Statut** : validée
- **Contexte** : le dépôt est public et les tests tournent dans la CI de l'usine sans clé : aucun
  appel réel, ici comme dans les applications qui utilisent le building block.

### Règle

| Élément | Valeur |
|---|---|
| Transport | remplaçable : fonction fournie à la lecture qui reçoit l'adresse complète, les en-têtes, le corps et le délai, et rend le corps de la réponse ou lève l'erreur correspondante ; par défaut, client HTTP de la bibliothèque standard |
| Simulateur | fourni par le building block pour les tests des applications : renvoie un contenu JSON donné, ou simule une réponse HTTP d'erreur, un délai dépassé ou une erreur quelconque, et garde les requêtes reçues |
| Tests du building block | aucun accès réseau |

### Critères d'acceptation

- Le simulateur réglé sur le contenu `{"domaine": "Exemple"}` fait réussir une lecture avec cette
  valeur et garde une requête dont l'adresse se termine par `/chat/completions`.
- Le simulateur réglé sur HTTP 503, sur délai dépassé ou sur `RuntimeError` produit les motifs
  de REQ-LIA-003.
- Toute la suite de tests passe sans réseau.
