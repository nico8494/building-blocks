# Redressement d'une photo — exigences

Décision de Nicolas du 30/12/2026 : nouveau building block, utilisé d'abord par la cave à vin
pour ses étiquettes, mais réutilisable pour tout objet à quatre côtés ; aucun vocabulaire ni
réglage propre à une application. Dépendances : extra `redressement-photo`. Depuis le
01/01/2027, un objet posé sur une surface courbe est aussi pris en charge (REQ-RED-006 à 008).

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

## REQ-RED-006 — Proposition d'un contour courbe

- **Statut** : validée
- **Contexte** : décisions de Nicolas du 01/01/2027 : trouver un objet posé sur une surface
  courbe (cylindre) ; un mauvais contour est plus gênant qu'un « non trouvé », car l'application
  peut l'appliquer sans le faire valider. Méthode essayée le 01/01/2027 sur 13 photos réelles
  (non versées au dépôt public) et sur des images fabriquées. Précisions du 02/01/2027 (points de
  recherche, affinage, deux matières, contour hors de la photo, cumul de doutes) : la règle décrit la méthode mesurée,
  avant toute utilisation par une application. Recherche nouvelle et séparée :
  `proposer_coins` (REQ-RED-002) ne change pas et n'est jamais appelée à sa place.

### Règle

| Élément | Valeur |
|---|---|
| Fonction | `proposer_contour(photo, seuil)` ; photo et échecs de REQ-RED-001 |
| Résultat | trouvé (oui ou non), 4 coins (ordre et proportions de REQ-RED-002), courbure du bord haut, courbure du bord bas, certitude de 0 à 1 ; ou motif d'échec |
| Courbure d'un bord | écart vertical, sur la photo droite, entre le milieu du bord et le milieu du segment qui joint ses deux coins, divisé par la longueur de ce segment ; positive vers le bas ; le bord suit une parabole ; les côtés gauche et droit sont droits |
| Seuil de certitude | paramètre de l'application, 0,65 par défaut ; trouvé si la certitude est supérieure ou égale au seuil |
| Non trouvé | cadre par défaut de REQ-RED-002, courbures 0 ; la certitude reste rendue ; aucune autre recherche n'est tentée |
| Contraste orienté | photo réduite à 224, 320, 448 ou 640 pixels au plus grand côté (jamais agrandie), filtre bilatéral (7, 30, 5), Lab, flou 0,8 ; différences à 2 pixels en x et en y, norme ramenée à 30 au plus puis divisée par 30 |
| Cohérence d'un bord | sur 33 points (17 pour les bords courbes pendant la recherche à 224 pixels), projection du contraste sur la normale du bord, comparée à sa direction moyenne : moitié moyenne des projections positives, moitié part des projections supérieures à 0,25 ; un vrai bord garde le même sens de contraste sur toute sa longueur |
| Recherche | à 224 pixels : 11 côtés gauches et 11 côtés droits les plus cohérents (pente jusqu'à 0,33), plus les deux bords de la photo ; pour chaque paire, 9 bords courbes les plus cohérents (courbure de −0,08 à 0,20) ; hauteur de 15 à 80 % de la photo, largeur d'au moins 30 %, courbure du bas jamais négative ni inférieure de plus de 0,03 à celle du haut ; les 6 meilleurs contours distincts sont affinés à 320 pixels, puis les 5 meilleurs à 640 pixels, par tirages à graine fixe |
| Côté hors de la photo | le bord de la photo peut servir de côté gauche ou droit (cohérence 0,5), jamais des deux |
| Certitude | produit de : racine des cohérences haut × bas ; 0,25 + 0,75 × min(1, racine des cohérences gauche × droite ÷ 0,7) ; (aire ÷ aire de la photo) puissance 0,2 ; min(1, 0,15 + part de l'intérieur dessinée ÷ 0,19) ; 0,8 si les contrastes du haut et du bas ne sont pas opposés |
| Côté trop court | repoussé par pas de 1 % de la largeur, 10 % au plus, tant que la même matière continue au-delà et qu'un des deux bords courbes s'y prolonge : l'objet n'est pas coupé |
| Doute | certitude ramenée à 0,30 au plus dans chacun des cas suivants |
| — objet coupé | les bords haut et bas se prolongent tous deux au-delà d'un même côté |
| — deux matières | teintes différentes juste sous le bord haut et juste au-dessus du bord bas ; ou l'une des deux est nettement plus proche de l'extérieur opposé que de l'autre (distance inférieure à 60 % de leur écart) ; ou un côté est bordé, à l'intérieur, d'une bande unie d'une autre matière |
| — surface nue | presque aucun dessin à l'intérieur, reflets verticaux non comptés |
| — deux objets comparables | le contour en contient deux, séparés entre 30 et 70 % de sa hauteur par une bande de la matière extérieure ; ou un autre contour disjoint, de même matière, atteint la moitié de son aire et 80 % de sa note |
| — objet sombre sur fond sombre | intérieur sombre et même couleur juste dehors, en haut ou en bas |
| — contour mal placé | centre à plus de 18 % de la largeur du milieu de la photo, ou les deux côtés sur les bords de la photo, ou bord haut ou bas hors de la photo |
| Contour suivant | si le meilleur contour contient deux matières ou une surface nue, les suivants (5 au total) sont examinés ; pour tout autre doute, non, même s'il se cumule avec l'un de ces deux |
| Objet plus petit à côté | n'empêche pas de trouver le principal ; une petite bande juste sous l'objet principal peut être laissée dehors ou prise avec lui, jamais coupée |
| Objet caché en partie | accepté si les bords visibles suffisent à prolonger le contour |
| Durée visée | 2 secondes au plus par photo |

### Critères d'acceptation

Images fabriquées de 900 × 1 600 pixels : cylindre vu légèrement de dessus, objet portant du texte,
contour exact connu. « Bon contour » : recouvrement d'au moins 0,90 (aire commune ÷ aire réunie) et
au moins 96 % de l'objet à l'intérieur. « Mauvais contour » : trouvé, mais pas bon.

- Objet clair de demi-ouverture 75° puis 48°, et objet doré de 75°, sur cinq fonds (uni clair, uni
  sombre, grenu, rayures, ronds sombres) : au seuil 0,60, au moins 13 bons contours sur 15, aucun
  mauvais ; courbures à 0,05 près.
- Objet penché de 6° à gauche, puis à droite ; photo de 450 × 800 pixels : bon contour.
- Petit objet clair au-dessus du principal (3 images) : bon contour du principal. Bande de même
  matière collée dessous, 8 à 20 pixels plus bas (3 images) : bon contour du principal seul, ou des
  deux ensemble.
- Deux objets de même taille l'un sous l'autre, puis côte à côte : non trouvé.
- Doigts derrière le cylindre, puis sur un côté de l'objet : bon contour. Main couvrant le bord haut,
  un coin ou la moitié de l'objet : non trouvé ou bon contour.
- Objet noir sur cylindre noir, et reflet vertical très clair qui traverse l'objet : non trouvé ou
  bon contour.
- Cylindre sans objet sur les cinq fonds ; image unie, dégradé, bruit, taches floues, briques,
  rangée de livres, page de texte, étagères : non trouvé, cadre par défaut, courbures 0.
- 100 images tirées à graine fixe (papier, verre, fond, taille, inclinaison, ombre, reflet, flou,
  petit objet, bande, main, avec ou sans objet) : au plus 2 mauvais contours au seuil par défaut, et
  au moins 15 bons.
- Mêmes résultats pour deux appels sur la même photo, et après 100 tirages aléatoires faits par
  l'application. Seuil 1 : non trouvé partout.
- Les 8 orientations EXIF d'une même scène : mêmes coins à 1 % de la diagonale près, mêmes courbures
  à 0,01 près.
- Photo de 900 × 1 600 : moins de 5 secondes dans la CI ; durée médiane affichée par le test.

## REQ-RED-007 — Aplatissement d'un contour courbe

- **Statut** : validée
- **Contexte** : décision de Nicolas du 01/01/2027. Complète REQ-RED-003 quand une courbure est
  fournie ; sans courbure, REQ-RED-003 s'applique telle quelle. L'arrondi réel de l'objet ne se
  déduit pas d'une seule photo : la correction de largeur est une estimation.

### Règle

| Élément | Valeur |
|---|---|
| Entrée | `redresser`, avec un paramètre facultatif de plus : les courbures haut et bas de REQ-RED-006, proposées ou gardées après un déplacement des coins |
| Sans courbure, ou deux courbures nulles | même résultat qu'avant cette exigence, à l'octet près |
| Courbure invalide | pas exactement 2 valeurs, valeur non numérique ou infinie, supérieure à 0,5 en valeur absolue, ou bords haut et bas qui se touchent : échec « cadre invalide » |
| Bords haut et bas | remis droits ; entre les deux, la courbure varie régulièrement de l'une à l'autre |
| Angle de l'arrondi | a = 1,15 radian × min(1, plus grande courbure en valeur absolue ÷ 0,08) |
| Largeur | point situé à t (de −1 à 1) sur l'image rendue, lu à sin(a × t) ÷ sin(a) sur le contour ; largeur de REQ-RED-003 multipliée par a ÷ sin(a) |
| Hauteur | distance entre les milieux des deux bords courbes |
| Point hors de la photo | couleur du bord le plus proche |
| Images rendues | REQ-RED-004, netteté comprise ; aucun agrandissement au-delà de la correction de largeur |

### Critères d'acceptation

- Coins de REQ-RED-003, sans courbure puis avec (0 ; 0) : image et vignette identiques, à l'octet
  près, à celles de la version précédente.
- Objet fabriqué sur cylindre (demi-ouvertures 48°, 75° et 90°), contour de REQ-RED-006 : sur les 80 %
  centraux, bords haut et bas droits à 2 % de la hauteur près.
- Mire de 10 colonnes égales sur un cylindre, demi-ouverture 66° : colonnes rendues égales à 10 %
  près ; sans correction, celles des côtés sont au moins 30 % plus étroites que celles du centre.
- Trois valeurs, texte, infini, courbure 0,6 : « cadre invalide ».
- Coin déplacé de 2 %, courbures gardées : image rendue.

## REQ-RED-008 — Rendu net

- **Statut** : validée
- **Contexte** : décision de Nicolas du 01/01/2027 : image plus lisible, sans papier blanchi.

### Règle

| Élément | Valeur |
|---|---|
| Option | « rendu net » de `redresser`, désactivée par défaut ; désactivée : rien ne change |
| Moment | après le redressement et la mise à la taille, avant l'encodage ; s'applique à l'image et à la vignette |
| Lumière du papier | fond estimé en effaçant le dessin, puis lissé ; niveau de référence : centile 70 de sa clarté (0 à 255) |
| Égalisation | clarté rapprochée de la référence, de 85 % ; facteur entre 0,75 et 1,9 |
| Papier sombre ou doré | référence d'au plus 140 : égalisation de 45 %, clarté du papier inchangée |
| Texte | noirs renforcés à partir du centile 1 de la clarté, puis légère accentuation |
| Couleur | seule la clarté est corrigée, jamais la teinte ; papier clair éclairci de 8 % au plus et jamais au-delà de 235, ou de sa clarté d'origine si elle est plus haute |

### Critères d'acceptation

- Option absente ou désactivée : image identique à l'octet près à celle sans l'option.
- Avant encodage, papier crème (238, 230, 205), doré (176, 136, 80) et sombre (40, 38, 44) : teinte du
  papier (a et b de Lab) inchangée à 2 près. Papier crème : clarté d'au plus 240 et moins de 1 % de
  pixels blancs (les trois canaux à 250 ou plus).
- Papier crème dont une moitié est dans l'ombre (30 % de lumière en moins) : écart de clarté entre les
  deux moitiés réduit d'au moins 60 %. Papier sombre : clarté du papier inchangée à 5 près.
- Papier crème à texte brun : écart de clarté entre papier et texte au moins égal à celui d'avant.
- Deux appels : images identiques.
- REQ-RED-005 reste vraie avec REQ-RED-006, 007 et 008 : réseau et écriture bloqués, tout réussit ;
  contour, aplatissement et rendu net d'un JPEG de 8 000 × 6 000 pixels : 600 Mo au plus.
