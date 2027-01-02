"""Images fabriquées pour REQ-RED-006 : cylindre projeté, objet portant du texte, contour exact.

Données fictives uniquement ; chaque tirage vient d'un générateur local à graine fixe.
"""

import cv2
import numpy as np

LARGEUR, HAUTEUR = 900, 1600
MOTS = [
    "MODELE",
    "Atelier",
    "GRAND FORMAT",
    "Reserve",
    "FABRICATION",
    "2015",
    "Produit en serie",
    "ESSAI",
    "Numero",
    "75 cm",
]
FONDS = ["casier", "mur", "bois", "sombre", "clair"]


def texte(largeur, hauteur, tirage, densite=1.0):
    """Calque alpha des lignes de texte de l'objet."""
    calque = np.zeros((hauteur, largeur), np.uint8)
    y = int(hauteur * 0.14)
    while y < hauteur * 0.92:
        mot = MOTS[tirage.integers(len(MOTS))]
        echelle = tirage.uniform(0.6, 1.9) * largeur / 520
        (tw, th), _ = cv2.getTextSize(mot, 2, echelle, 2)
        if tw > largeur * 0.9:
            echelle *= largeur * 0.9 / tw
            (tw, th), _ = cv2.getTextSize(mot, 2, echelle, 2)
        if tirage.random() < densite:
            epaisseur = max(1, round(2 * echelle))
            cv2.putText(
                calque, mot, ((largeur - tw) // 2, y + th), 2, echelle, 255, epaisseur, cv2.LINE_AA
            )
        y += int(th * tirage.uniform(1.7, 2.6))
    return calque


def fond(hauteur, largeur, genre, tirage):
    """Fond : ronds sombres (casier), grenu (mur), rayures (bois), uni sombre, uni clair."""
    if genre == "mur":
        grain = tirage.normal(0, 9, (hauteur // 8, largeur // 8, 1)).astype(np.float32)
        image = np.full((hauteur, largeur, 3), (170, 165, 155), np.float32)
        return image + cv2.resize(grain, (largeur, hauteur))[..., None]
    if genre == "casier":
        image = np.full((hauteur, largeur, 3), (150, 146, 138), np.float32)
        for y in range(0, hauteur, 330):
            for x in range(-60, largeur + 200, 330):
                centre = (x + (y // 330 % 2) * 160, y + 100)
                cv2.circle(image, centre, 125, (28, 26, 26), -1)
        image[int(hauteur * 0.72) :] = (62, 46, 36)
        return image
    if genre == "bois":
        x = np.arange(largeur)
        ligne = np.array([120, 84, 56]) * (1 + 0.18 * np.sign(np.sin(x / 22)))[:, None]
        return np.repeat(ligne[None], hauteur, 0).astype(np.float32)
    if genre == "sombre":
        return np.full((hauteur, largeur, 3), (38, 34, 32), np.float32)
    return np.full((hauteur, largeur, 3), (205, 205, 205), np.float32)


def image(
    seed=0,
    W=LARGEUR,
    H=HAUTEUR,
    genre="casier",
    papier=(238, 230, 205),
    encre=(60, 30, 25),
    support=(20, 22, 20),
    R=330,
    cx=None,
    y0=650,
    y1=1200,
    angle=75,
    incl=0.16,
    roulis=0.0,
    conic=0.0,
    objet=True,
    bande=None,
    autocollant=None,
    main=None,
    seconde=None,
    reflet=0.0,
    ombre=0.0,
    bruit=3.0,
    dens=1.0,
    centre=0.0,
    flou=0.0,
):
    """Cylindre (verre) vu légèrement de dessus, portant un objet ; rend (rvb, masques).

    ``incl`` : flèche ÷ rayon des cercles vus du dessus ; ``angle`` : demi-ouverture visible de
    l'objet en degrés. ``masques`` : objet principal, et réunion avec la bande s'il y en a une.
    """
    tirage = np.random.default_rng(seed)
    cx = W / 2 if cx is None else cx
    pied = H * 0.93 - R * incl * 0.83 / 0.5
    im = fond(H, W, genre, tirage)
    X, Y = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
    ca, sa = np.cos(roulis), np.sin(roulis)
    x = (X - cx) * ca + (Y - H / 2) * sa
    y = -(X - cx) * sa + (Y - H / 2) * ca + H / 2
    Ry = R * (1 + conic * (H / 2 - y) / H)
    r = x / Ry
    dedans = (np.abs(r) < 1) & (
        y - Ry * incl * 0.83 / 0.5 * np.sqrt(np.clip(1 - r * r, 0, 1)) < pied
    )
    col = y < H * 0.2
    goulot = np.where(col, 0.42 + 0.58 * np.clip((y - H * 0.02) / (H * 0.18), 0, 1) ** 2, 1)
    dedans &= np.abs(r) < goulot
    th = np.arcsin(np.clip(r, -1, 1))
    cosr = np.cos(th)
    prof = incl * (y - H * 0.1) / (H * 0.5)
    yy = y - Ry * prof * cosr
    lum = 0.55 + 0.45 * cosr
    v = np.array(support, np.float32) * lum[..., None]
    v += 90 * np.exp(-(((r + 0.62) / 0.05) ** 2))[..., None]
    v += 45 * np.exp(-(((r - 0.7) / 0.03) ** 2))[..., None]
    im = np.where(dedans[..., None], v, im)

    def coller(a0, a1, h0, h1, pap, enc, graine):
        nonlocal im
        tirage_texte = np.random.default_rng(graine)
        tw = 900
        thh = max(40, int(900 * (h1 - h0) / (R * np.radians(a1 - a0))))
        calque = texte(tw, thh, tirage_texte, densite=dens)
        u = (np.degrees(th) - a0) / (a1 - a0)
        w_ = (yy - h0) / (h1 - h0)
        m = dedans & (u >= 0) & (u <= 1) & (w_ >= 0) & (w_ <= 1)
        alpha = (
            cv2.remap(
                calque, (u * tw).astype(np.float32), (w_ * thh).astype(np.float32), cv2.INTER_LINEAR
            )[..., None]
            / 255.0
        )
        couleur = np.array(pap, np.float32) * (1 - alpha) + np.array(enc, np.float32) * alpha
        im = np.where(m[..., None], couleur * (0.62 + 0.38 * cosr)[..., None], im)
        return m

    def ref(ym):
        return ym - R * incl * (ym - H * 0.1) / (H * 0.5)

    h0, h1 = ref(y0), ref(y1)
    masque = np.zeros((H, W), bool)
    if objet:
        masque = coller(centre - angle, centre + angle, h0, h1, papier, encre, seed + 1)
    reunion = masque
    if bande:
        haut_bande = h1 + bande[0]
        bas_bande = haut_bande + bande[1]
        m = coller(centre - angle, centre + angle, haut_bande, bas_bande, papier, encre, seed + 2)
        reunion = masque | m
    if autocollant:
        bas_a = h0 - autocollant[0]
        coller(-35, 25, bas_a - autocollant[1], bas_a, (235, 235, 238), (40, 60, 120), seed + 3)
    if seconde:
        coller(*seconde, papier, encre, seed + 4)
    if reflet:
        eclat = reflet * 170 * np.exp(-(((r - 0.25) / 0.07) ** 2))
        im = np.where(dedans[..., None], im + eclat[..., None], im)
    if ombre:
        im = im * np.where((X * 0.6 + Y * 0.8) > H * 0.72, 1 - ombre, 1)[..., None]
    for px, py, longueur, epaisseur, inclinaison in main or ():
        ellipse = ((int(px), int(py)), (int(2 * longueur), int(2 * epaisseur)), inclinaison)
        mm = np.zeros((H, W), np.uint8)
        cv2.ellipse(mm, ellipse, 255, -1)
        mm = cv2.GaussianBlur(mm, (0, 0), 2)[..., None] / 255.0
        relief = cv2.GaussianBlur(mm, (0, 0), epaisseur * 0.35)
        relief = relief[..., None] if relief.ndim == 2 else relief
        im = im * (1 - mm) + np.array((205, 150, 125), np.float32) * (0.6 + 0.4 * relief) * mm
    if flou:
        im = cv2.GaussianBlur(im.astype(np.float32), (0, 0), flou)
    im = im + tirage.normal(0, bruit, im.shape)
    return np.clip(im, 0, 255).astype(np.uint8), (masque, reunion)


def recouvrement(masque, points):
    """(aire commune ÷ aire réunie, part de l'objet à l'intérieur du contour)."""
    rempli = np.zeros(masque.shape, np.uint8)
    cv2.fillPoly(rempli, [np.int32(np.round(points))], 1)
    rempli = rempli > 0
    commun = (rempli & masque).sum()
    return commun / max(1, (rempli | masque).sum()), commun / max(1, masque.sum())


def points_du_contour(coins, courbure_haut, courbure_bas, largeur, hauteur, n=41):
    """Tour du contour en pixels, d'après les coins en proportions et les courbures."""
    hg, hd, bd, bg = (np.array(c, float) * (largeur, hauteur) for c in coins)
    fleche_haut = courbure_haut * np.linalg.norm(hd - hg)
    fleche_bas = courbure_bas * np.linalg.norm(bd - bg)
    t = np.linspace(-1, 1, n)[:, None]
    zero = np.zeros_like(t)
    poids = 1 - t * t
    haut = hg + (hd - hg) * (t + 1) / 2 + np.hstack([zero, poids * fleche_haut])
    bas = bg + (bd - bg) * (t + 1) / 2 + np.hstack([zero, poids * fleche_bas])
    return np.vstack([haut, bas[::-1]])


def courbures_exactes(masque):
    """Courbures vraies des bords haut et bas de l'objet, lues sur son masque."""
    colonnes = np.where(masque.any(0))[0]
    gauche, droite = colonnes[0] + 2, colonnes[-1] - 2
    milieu = (gauche + droite) // 2
    resultat = []
    for cherche in (np.argmax, lambda c: len(c) - 1 - np.argmax(c[::-1])):
        y = {x: float(cherche(masque[:, x])) for x in (gauche, milieu, droite)}
        corde = float(np.hypot(droite - gauche, y[droite] - y[gauche]))
        resultat.append((y[milieu] - (y[gauche] + y[droite]) / 2) / corde)
    return tuple(resultat)


def encoder_png(rvb, exif=None):
    """PNG de l'image, avec son bloc EXIF éventuel."""
    import io

    from PIL import Image

    tampon = io.BytesIO()
    options = {"exif": exif} if exif else {}
    Image.fromarray(rvb).save(tampon, "PNG", compress_level=1, **options)
    return tampon.getvalue()


def _tourner(rvb, orientation):
    """Photo brute qu'un appareil enregistrerait avec l'orientation EXIF donnée."""
    inverses = {
        1: lambda p: p,
        2: lambda p: p[:, ::-1],
        3: lambda p: p[::-1, ::-1],
        4: lambda p: p[::-1],
        5: lambda p: p.transpose(1, 0, 2),
        6: lambda p: np.rot90(p, 1),
        7: lambda p: p[::-1, ::-1].transpose(1, 0, 2),
        8: lambda p: np.rot90(p, -1),
    }
    return np.ascontiguousarray(inverses[orientation](rvb))


def evaluer(tache):
    """Fabrique l'image d'une tâche et propose son contour (seuil 0) ; résumé sans tableau.

    ``tache`` : (parametres, taille, orientation) ; taille (largeur, hauteur) ou None.
    """
    import time

    from PIL import Image

    from building_blocks.redressement_photo import proposer_contour

    cv2.setNumThreads(1)
    parametres, taille, orientation = tache
    if isinstance(parametres, str):
        rvb = scenes_sans_objet()[parametres]
        masques = (np.zeros(rvb.shape[:2], bool),) * 2
    else:
        rvb, masques = image(**parametres)
    if taille:
        rvb = cv2.resize(rvb, taille, interpolation=cv2.INTER_AREA)
        masques = tuple(cv2.resize(m.astype(np.uint8), taille) > 0 for m in masques)
    contenu = encoder_png(rvb)
    if orientation:
        exif = Image.Exif()
        exif[0x0112] = orientation
        contenu = encoder_png(_tourner(rvb, orientation), exif.tobytes())
    debut = time.perf_counter()
    r = proposer_contour(contenu, 0.0)
    duree = time.perf_counter() - debut
    hauteur, largeur = rvb.shape[:2]
    points = points_du_contour(r.coins, r.courbure_haut, r.courbure_bas, largeur, hauteur)
    recouvrements = [
        tuple(float(x) for x in recouvrement(m, points)) if m.any() else (0.0, 0.0) for m in masques
    ]
    return {
        "reussi": r.reussi,
        "motif": r.motif,
        "certitude": r.certitude,
        "coins": r.coins,
        "courbures": (r.courbure_haut, r.courbure_bas),
        "exactes": courbures_exactes(masques[0]) if masques[0].any() else None,
        "recouvrements": recouvrements,
        "diagonale": float(np.hypot(largeur, hauteur)),
        "duree": duree,
    }


# --- Cas des critères d'acceptation ----------------------------------------------------------


def cas_criteres():
    """Nom → (attendu, paramètres) ; attendu : oui, libre (non trouvé ou bon), non, doute."""
    cas = {}

    def ajouter(nom, attendu="oui", **parametres):
        cas[nom] = (attendu, parametres)

    for i, genre in enumerate(FONDS):
        ajouter(f"claire-{genre}", genre=genre, seed=i)
        ajouter(f"claire-etroite-{genre}", genre=genre, seed=10 + i, angle=48)
        ajouter(f"sombre-{genre}", "libre", genre=genre, seed=20 + i, papier=(30, 28, 34),
                encre=(190, 165, 90))  # fmt: skip
        ajouter(f"doree-{genre}", genre=genre, seed=30 + i, papier=(176, 136, 80),
                encre=(50, 35, 50))  # fmt: skip
    ajouter("roulis+6", roulis=0.1047, seed=52)
    ajouter("roulis-6", roulis=-0.1047, seed=53)
    for i in range(3):
        ajouter(f"bande-{i}", "bande", bande=(8 + 6 * i, 70 + 25 * i), seed=70 + i, y1=1100)
        ajouter(f"autocollant-{i}", autocollant=(15 + 15 * i, 110 + 15 * i), seed=80 + i)
    ajouter("deux-egales-hb", "non", y0=420, y1=740, seconde=(-75, 75, 790, 1110), seed=90)
    ajouter("deux-cote", "non", angle=32, centre=-38, seconde=(6, 70, 560, 1030), seed=92)
    ajouter("doigts-derriere", main=[(70, 900, 60, 38, 5), (70, 990, 60, 38, 5)], seed=106)
    ajouter("doigt-bord-g", main=[(150, 900, 150, 38, 5)], seed=100)
    ajouter("main-haut", "libre", main=[(500, 660, 320, 90, -5)], seed=105)
    ajouter("pouce-coin-bas", "libre", main=[(200, 1190, 170, 60, -25)], seed=102)
    ajouter("main-moitie", "libre", main=[(230, 1000, 300, 130, 10), (230, 1180, 300, 110, 5)],
            seed=104)  # fmt: skip
    ajouter("noire-sur-noir", "libre", papier=(25, 25, 28), encre=(60, 60, 62),
            support=(20, 22, 20), genre="sombre", seed=64)  # fmt: skip
    ajouter("reflet", "libre", reflet=1, seed=59)
    for i, genre in enumerate(FONDS):
        ajouter(f"nue-{genre}", "non", genre=genre, objet=False, seed=110 + i, reflet=i % 2)
    return cas


def tirage(i, base=11000):
    """Paramètres du i-ème tirage à graine fixe : (genre du tirage, paramètres)."""
    r = np.random.default_rng(base + i)
    u = r.uniform

    def choix(*valeurs):
        return valeurs[r.integers(len(valeurs))]

    k = dict(
        seed=int(9000 + i),
        genre=choix("casier", "mur", "bois", "sombre", "clair"),
        papier=choix(
            (238, 230, 205),
            (245, 245, 245),
            (225, 215, 190),
            (176, 136, 80),
            (200, 205, 205),
            (120, 25, 35),
            (40, 60, 45),
            (30, 28, 34),
        ),
        encre=(60, 30, 25),
        support=choix((20, 22, 20), (20, 22, 20), (95, 110, 30), (60, 70, 25), (120, 120, 110)),
        R=u(230, 440),
        angle=u(42, 90),
        incl=u(0, 0.3),
        roulis=u(-0.08, 0.08),
        conic=u(0, 0.3),
        y0=u(520, 800),
        centre=u(-15, 15),
        reflet=choix(0, 0, 0, 0.5, 1),
        ombre=choix(0, 0, 0.3, 0.5),
        bruit=u(1, 7),
        flou=choix(0, 0, 1.5, 3),
        dens=u(0.5, 1),
    )
    k["cx"] = 450 + u(-60, 60)
    k["y1"] = min(1420, k["y0"] + k["R"] * u(0.9, 2.1))
    if sum(k["papier"]) < 350:
        k["encre"] = (215, 195, 130)
    genre = choix("rien", "rien", "rien", "bande", "autocollant", "doigt", "main")
    if genre == "bande":
        k["bande"] = (u(5, 22), u(50, 110))
    if genre == "autocollant":
        k["autocollant"] = (u(8, 60), u(80, 150))
    if genre == "doigt":
        k["main"] = [(k["cx"] - k["R"] * 0.95, u(k["y0"] + 60, k["y1"] - 60), u(70, 140), 34,
                      u(-10, 10))]  # fmt: skip
    if genre == "main":
        k["main"] = [(k["cx"] + u(-200, 200), u(k["y0"], k["y1"]), u(150, 320), u(60, 130),
                      u(-40, 40))]  # fmt: skip
    if r.random() < 0.12:
        k["objet"] = False
        k.pop("bande", None)
        genre = "nue"
    return genre, k


# --- Scènes sans cylindre ---------------------------------------------------------------------


def scenes_sans_objet():
    """Image unie, dégradé, bruit, taches floues, briques, livres, page de texte, étagères."""
    t = np.random.default_rng(7)
    H, W = HAUTEUR, LARGEUR
    scenes = {"unie": np.full((H, W, 3), (120, 110, 95), np.uint8)}
    degrade = np.linspace(40, 200, W, dtype=np.float32)
    scenes["degrade"] = np.repeat(np.repeat(degrade[None, :, None], H, 0), 3, 2).astype(np.uint8)
    scenes["bruit"] = t.integers(0, 256, (H, W, 3), dtype=np.uint8)
    taches = np.zeros((H // 40, W // 40, 3), np.float32)
    taches[:] = t.uniform(30, 220, taches.shape)
    scenes["taches"] = cv2.GaussianBlur(
        cv2.resize(taches, (W, H), interpolation=cv2.INTER_CUBIC), (0, 0), 25
    ).astype(np.uint8)
    briques = np.full((H, W, 3), (190, 190, 185), np.uint8)
    for rangee, y in enumerate(range(0, H, 60)):
        for x in range(-((rangee % 2) * 70), W, 140):
            teinte = (150 + t.integers(-20, 20), 70 + t.integers(-10, 10), 50)
            cv2.rectangle(briques, (x + 4, y + 4), (x + 136, y + 56), tuple(map(int, teinte)), -1)
    scenes["briques"] = briques
    livres = np.full((H, W, 3), (60, 50, 40), np.uint8)
    x = 0
    while x < W:
        largeur = int(t.integers(30, 80))
        couleur = tuple(int(c) for c in t.integers(30, 220, 3))
        cv2.rectangle(livres, (x, int(H * 0.1)), (x + largeur - 3, int(H * 0.9)), couleur, -1)
        x += largeur
    scenes["livres"] = livres
    page = np.full((H, W, 3), (245, 245, 240), np.uint8)
    for y in range(60, H - 40, 46):
        cv2.putText(page, "Lorem ipsum dolor sit amet", (20, y), 2, 1.2, (30, 30, 30), 2)
    scenes["page"] = page
    etageres = np.full((H, W, 3), (170, 150, 120), np.uint8)
    for y in range(120, H, 300):
        cv2.rectangle(etageres, (0, y), (W, y + 30), (90, 60, 40), -1)
    scenes["etageres"] = etageres
    return scenes
