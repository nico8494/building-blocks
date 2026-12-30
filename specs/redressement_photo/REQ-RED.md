# Redressement d'une photo — exigences

Décision de Nicolas du 30/12/2026 : nouveau building block, utilisé d'abord par la cave à vin
pour ses étiquettes, mais réutilisable pour tout objet à quatre côtés ; aucun vocabulaire ni
réglage propre à une application. Dépendances : extra `redressement-photo`. Limite acceptée :
l'arrondi d'une surface courbe n'est pas corrigé.

## REQ-RED-001 — Photo reçue

- **Statut** : validée
- **Contexte** : une photo de téléphone peut être lourde, tournée ou abîmée ; elle ne doit
  jamais faire planter l'application (conteneur de 1 Go).

### Règle

| Élément | Valeur |
|---|---|
| Formats acceptés | JPEG, PNG, WebP, reconnus à leur contenu, jamais à leur nom ; autre format (HEIC compris) : échec « format non pris en charge » |
| Poids maximal | 25 Mo (25 000 000 octets) ; au-delà : échec « photo trop lourde » |
| Dimensions maximales | 50 millions de pixels en JPEG, 25 millions en PNG et WebP, lues dans l'en-tête avant de décoder l'image ; au-delà : échec « photo trop grande » |
| Contenu vide, tronqué ou indécodable | échec « photo illisible » |
| Sens | l'orientation EXIF est appliquée avant tout traitement ; toutes les coordonnées portent sur la photo ainsi remise dans le bon sens |
| Transparence | posée sur un fond blanc |
| Image animée | première image seulement |
| Échec | toujours un résultat portant le motif, jamais une exception |

### Critères d'acceptation

- Contenu JPEG fourni sous le nom `photo.png` : accepté. Contenu GIF : « format non pris en
  charge ». Contenu vide, et JPEG coupé à la moitié de ses octets : « photo illisible ».
- 25 000 001 octets : « photo trop lourde ». PNG de 5 001 × 5 000 pixels : « photo trop
  grande » ; PNG de 5 000 × 5 000 pixels : accepté.
- Pour chacune des 8 orientations EXIF d'une même scène : mêmes coins proposés que pour la
  photo déjà droite, à 1 % de la diagonale près, et image rendue dans le même sens.

## REQ-RED-002 — Proposition des 4 coins

- **Statut** : validée
- **Contexte** : décision de Nicolas du 30/12/2026 : en cas de doute, dire « non trouvé »
  plutôt que proposer un mauvais cadre. Méthode essayée le 30/12/2026 sur 12 photos réelles
  (non versées au dépôt public) : 6 bons cadres et aucun mauvais au seuil 0,30 ; 8 bons et
  aucun mauvais au seuil 0,25. Le cadre contient tout l'objet : sur une surface courbe, un
  cadre passant juste par les coins couperait le texte du bord arrondi.

### Règle

| Élément | Valeur |
|---|---|
| Résultat | trouvé (oui ou non), 4 coins, certitude de 0 à 1 ; ou motif d'échec de REQ-RED-001 |
| Coins | haut gauche, haut droit, bas droit, bas gauche, en proportion de la largeur et de la hauteur de la photo (0 à 1) |
| Seuil de certitude | paramètre de l'application, 0,30 par défaut ; trouvé si la certitude est supérieure ou égale au seuil |
| Non trouvé | cadre par défaut : (0,1 ; 0,1), (0,9 ; 0,1), (0,9 ; 0,9), (0,1 ; 0,9) |
| Image de travail | réduite à 640 pixels au plus grand côté (jamais agrandie), filtre bilatéral (7, 30, 7), espace Lab ; contraste d'un pixel = plus grande norme du gradient de Sobel des trois canaux, divisée par 4 |
| Zones candidates | (a) pour chaque canal, 12 niveaux régulièrement espacés strictement entre les centiles 2 et 98 : pixels au-dessus, puis au-dessous, fermeture 5 × 5, puis ouverture elliptique de 3 et de 9 pixels ; (b) pixels de contraste inférieur à 8, 14 et 22, érodés de 3 × 3. Zones connexes (4 voisins) de 4 à 90 % de l'image, dont l'aire du contour extérieur est d'au moins 6 % |
| Cadre d'une zone | enveloppe convexe simplifiée à 0,4 % de son périmètre, puis retrait répété du côté dont la suppression, par prolongement de ses deux voisins, ajoute le moins d'aire, jusqu'à 4 côtés : le cadre contient l'enveloppe simplifiée ; sans cadre possible, zone écartée |
| Certitude d'un cadre | produit de : aire de la zone ÷ aire de l'enveloppe ; aire de l'enveloppe ÷ aire du cadre ; part du tour de l'enveloppe dont le contraste maximal à 3 pixels près dépasse 12 (le tour à moins de 2 pixels du bord de l'image compte comme sans contraste) ; min(1, rapport ÷ 0,6), le rapport étant le plus faible des rapports petit côté ÷ grand côté des deux paires de côtés opposés ; racine carrée de (1,15 − 1,1 × c) borné entre 0 et 1, c étant la plus grande valeur absolue du cosinus des 4 angles ; 1 − distance du centre du cadre au centre de l'image, en proportions ; (aire du cadre ÷ aire de l'image) puissance 0,3 ; min(1, n ÷ 12) puissance 0,3, n étant le nombre de cadres candidats, lui compris, dont chaque coin est à moins de 3 % de la diagonale |
| Choix | le cadre de plus forte certitude |
| Marge | le cadre retenu est agrandi de 3 % autour de son centre, puis ramené aux bords de la photo |

### Critères d'acceptation

- Images fabriquées de 900 × 1 200 pixels, objet de 500 × 700 pixels portant 8 lignes de texte,
  posé par perspective sur les coins (190 ; 240), (690 ; 200), (720 ; 950), (230 ; 990), pour
  trois objets (clair 245, 240, 230 ; sombre 25, 25, 30 ; bleu 30, 70, 150) et quatre fonds
  (uni 110, 90, 70 ; dégradé horizontal de gris de 40 à 200 ; gris grenu ; rayures verticales
  brunes de 30 pixels) : 12 fois sur 12, trouvé au seuil par défaut, cadre contenant au moins
  99 % de l'objet, aire du cadre d'au plus 1,10 fois celle de l'objet, chaque coin à moins de
  2 % de la diagonale.
- Objet clair à bords haut et bas courbes (flèche de 60 pixels) sur une bande verticale sombre :
  trouvé, cadre contenant au moins 99 % de l'objet, aire d'au plus 1,20 fois celle de l'objet.
- Sans objet : image unie, dégradé, bruit, gris grenu, rayures, taches de couleur floues : non
  trouvé, cadre par défaut.
- Seuil 1 : non trouvé pour toutes ces images ; la certitude reste rendue.
- Même photo, deux appels : résultats identiques.

## REQ-RED-003 — Redressement et recadrage

- **Statut** : validée
- **Contexte** : les coins viennent de la proposition ou du doigt de l'utilisateur.

### Règle

| Élément | Valeur |
|---|---|
| Entrée | la photo et 4 coins, dans l'ordre et les proportions de REQ-RED-002 ; le premier coin devient le haut gauche du résultat |
| Coin hors de la photo | ramené au bord |
| Cadre invalide | pas exactement 4 coins, valeur non numérique ou infinie, côtés croisés, cadre non convexe, sens inverse (image en miroir) ou aire inférieure à 1 % de la photo, après retour aux bords : échec « cadre invalide » |
| Redressement | transformation de perspective du cadre vers un rectangle |
| Proportions | largeur = moyenne des côtés haut et bas, hauteur = moyenne des côtés gauche et droit, en pixels de la photo d'origine |
| Surface courbe | non corrigée |

### Critères d'acceptation

- Mire de 800 × 600 pixels à quatre quarts de couleurs différentes, posée par perspective sur
  un fond, redressée avec ses coins exacts : chaque quart retrouve sa couleur et sa place.
- Coins (0 ; 0), (1 ; 0), (1 ; 1), (0 ; 1) d'une photo de 800 × 600 : image de 800 × 600.
- Coin (−0,2 ; 0) : même résultat que (0 ; 0).
- Trois coins, coins croisés, coins en sens inverse, valeur non numérique, cadre de 0,5 % de la
  photo : « cadre invalide ».

## REQ-RED-004 — Images rendues

- **Statut** : validée
- **Contexte** : décisions de Nicolas du 30/12/2026 : lisibilité avant poids ; vignette montrant
  l'objet entier. Position GPS et autres métadonnées ne doivent jamais sortir du bloc.

### Règle

| Élément | Valeur |
|---|---|
| Image | WebP, 1 000 pixels au plus grand côté par défaut, jamais agrandie |
| Poids visé | 100 Ko (100 000 octets) par défaut : la plus haute qualité, de 90 à 70 par pas de 2, qui le respecte ; si la qualité 70 le dépasse, l'image est rendue à 70, dimensions inchangées, et pèse plus |
| Vignette | WebP de qualité 75, objet entier, 300 pixels au plus grand côté par défaut, mêmes proportions, jamais agrandie |
| Paramètres | plus grand côté, poids visé et plus grand côté de la vignette sont fournis par l'application si elle le souhaite |
| Netteté | la photo n'est décodée en taille réduite que si le cadre garde au moins la taille de l'image rendue ; toute réduction moyenne les pixels, sans crénelage |
| Couleurs | converties en sRVB selon le profil de la photo avant son retrait ; profil illisible : ignoré |
| Métadonnées | aucune dans l'image ni dans la vignette : ni EXIF (dont GPS), ni XMP, ni profil de couleur |
| Résultat | image, vignette, dimensions, poids et qualité de l'image |

### Critères d'acceptation

- Cadre de 2 000 × 1 500 pixels : image de 1 000 × 750, vignette de 300 × 225. Cadre de
  600 × 400 : image de 600 × 400, vignette de 300 × 200. Cadre de 200 × 100 : image et vignette
  de 200 × 100.
- Texte sur fond clair : au plus 100 000 octets, qualité entre 70 et 90. Bruit coloré : qualité
  70, plus de 100 000 octets, dimensions inchangées.
- Photo portant EXIF avec position GPS, XMP et profil de couleur : aucun de ces blocs dans les
  deux WebP rendus.
- Photo de 48 millions de pixels dont l'objet occupe 1 200 × 900 pixels : image de 1 000 × 750.

## REQ-RED-005 — Confidentialité et mémoire

- **Statut** : validée
- **Contexte** : photos personnelles, conteneur de 1 Go.

### Règle

| Élément | Valeur |
|---|---|
| IA, réseau | aucun modèle d'IA, aucun appel réseau |
| Conservation | rien n'est écrit sur disque ni gardé en mémoire entre deux appels |
| Journaux | ni contenu, ni nom, ni métadonnée de la photo |
| Mémoire | au plus 600 Mo pour le processus entier pendant un appel, aux dimensions maximales de REQ-RED-001 ; l'application traite une photo à la fois |

### Critères d'acceptation

- Accès réseau et ouverture de fichier en écriture bloqués pendant le test : proposition et
  redressement réussissent.
- Dans un processus séparé, proposition puis redressement d'un JPEG de 8 000 × 6 000 pixels,
  d'un PNG et d'un WebP de 5 000 × 5 000 : mémoire maximale d'au plus 600 Mo pour chacun.
