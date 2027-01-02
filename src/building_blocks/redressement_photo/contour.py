"""Proposition d'un contour courbe : objet posé sur une surface courbe (REQ-RED-006).

Recherche nouvelle et séparée de ``proposer_coins`` (REQ-RED-002), qui n'est jamais appelée
à sa place. Le contour a 4 coins, des côtés gauche et droit droits, et des bords haut et bas
en parabole. En interne, un contour est un vecteur de 10 nombres en pixels de l'image de
travail : coins haut gauche, haut droit, bas droit, bas gauche (x, y), puis flèche du bord haut
et flèche du bord bas (écart vertical du milieu du bord au milieu de la corde, vers le bas).
"""

from dataclasses import dataclass

import cv2
import numpy as np

from .photo import (
    MOTIF_ILLISIBLE,
    MOTIF_PARAMETRE,
    Echec,
    decoder,
    est_nombre,
    orienter,
    ouvrir,
)
from .proposition import CADRE_DEFAUT, Coins

SEUIL_CONTOUR_DEFAUT = 0.65
CERTITUDE_DOUTE = 0.30

_COTE_DECODAGE = 640
_COTE_RECHERCHE = 224
_AFFINAGES = ((320, 0.018), (640, 0.007))
_COTE_CONTROLE = 448
_POINTS_BORD = 33
_COHERENCE_BORD_PHOTO = 0.5
_CONTOURS_AFFINES = 6
_CONTOURS_EXAMINES = 5
_DESSIN_MIN = 0.03
_GRAINE = 0

_DOUTES_SUIVANT = {"deux matières", "surface nue"}


@dataclass(frozen=True)
class Contour:
    """Contour courbe proposé (REQ-RED-006) ; en cas d'échec, motif de REQ-RED-001."""

    reussi: bool
    trouve: bool
    coins: Coins
    courbure_haut: float
    courbure_bas: float
    certitude: float
    motif: str | None


def proposer_contour(photo: bytes, seuil: float = SEUIL_CONTOUR_DEFAUT) -> Contour:
    """Propose le contour courbe de l'objet ; ne lève jamais (REQ-RED-006).

    Coins dans l'ordre et les proportions de REQ-RED-002 ; courbure d'un bord = flèche ÷
    longueur du segment entre ses deux coins, positive vers le bas. Non trouvé : cadre par
    défaut, courbures 0, certitude rendue.
    """
    try:
        if not est_nombre(seuil) or not 0 <= seuil <= 1:
            raise Echec(MOTIF_PARAMETRE)
        rvb = _image_de_travail(ouvrir(photo))
        meilleur = _chercher(rvb)
    except Echec as echec:
        return Contour(False, False, CADRE_DEFAUT, 0.0, 0.0, 0.0, echec.motif)
    except Exception:
        return Contour(False, False, CADRE_DEFAUT, 0.0, 0.0, 0.0, MOTIF_ILLISIBLE)
    if meilleur is None:
        return Contour(True, False, CADRE_DEFAUT, 0.0, 0.0, 0.0, None)
    certitude, contour = meilleur
    certitude = float(min(1.0, max(0.0, certitude)))
    if certitude < seuil:
        return Contour(True, False, CADRE_DEFAUT, 0.0, 0.0, certitude, None)
    coins, haut, bas = _en_proportions(contour, rvb.shape[1], rvb.shape[0])
    return Contour(True, True, coins, haut, bas, certitude, None)


def _image_de_travail(image) -> np.ndarray:
    """Photo décodée en taille réduite, remise droite (REQ-RED-001, REQ-RED-006).

    Le décodage réduit d'un facteur entier en gardant au moins 640 pixels au plus grand côté ;
    chaque étape réduit ensuite elle-même à sa taille (224 à 640 pixels). L'image n'est pas
    remise à 640 pixels exacts : une double réduction déplace les contours trouvés.
    """
    reduction = min(1.0, _COTE_DECODAGE / max(image.largeur, image.hauteur))
    return np.ascontiguousarray(orienter(decoder(image, reduction), image.orientation))


def _en_proportions(contour: np.ndarray, largeur: int, hauteur: int):
    """Coins en proportions et courbures des bords haut et bas (REQ-RED-006)."""
    points = contour[:8].reshape(4, 2) / (largeur, hauteur)
    points = np.clip(points, 0.0, 1.0)
    coins = tuple((float(x), float(y)) for x, y in points)
    corde_haut = max(1.0, float(np.linalg.norm(contour[2:4] - contour[0:2])))
    corde_bas = max(1.0, float(np.linalg.norm(contour[4:6] - contour[6:8])))
    return coins, float(contour[8] / corde_haut), float(contour[9] / corde_bas)


# --- Contraste orienté et cohérence d'un bord ------------------------------------------------


def _reduire(rvb: np.ndarray, cote: int) -> tuple[np.ndarray, float]:
    """Image réduite à ``cote`` pixels au plus grand côté, jamais agrandie (REQ-RED-006)."""
    hauteur, largeur = rvb.shape[:2]
    facteur = min(1.0, cote / max(hauteur, largeur))
    taille = (round(largeur * facteur), round(hauteur * facteur))
    return cv2.resize(rvb, taille, interpolation=cv2.INTER_AREA), facteur


def _champs(rvb: np.ndarray, cote: int):
    """Contraste orienté (gx, gy bornés à 1), contraste brut et facteur (REQ-RED-006)."""
    image, facteur = _reduire(rvb, cote)
    lab = cv2.cvtColor(cv2.bilateralFilter(image, 7, 30, 5), cv2.COLOR_RGB2LAB)
    lab = cv2.GaussianBlur(lab.astype(np.float32), (0, 0), 0.8)
    d = 2
    bord = cv2.copyMakeBorder(lab, d, d, d, d, cv2.BORDER_REPLICATE)
    gy = bord[2 * d :, d:-d] - bord[: -2 * d, d:-d]
    gx = bord[d:-d, 2 * d :] - bord[d:-d, : -2 * d]
    brut = np.maximum(np.linalg.norm(gx, axis=2), np.linalg.norm(gy, axis=2))
    bornes = []
    for g in (gx, gy):
        norme = np.linalg.norm(g, axis=2, keepdims=True)
        bornes.append(g * np.minimum(1, 30 / np.maximum(norme, 1e-3)) / 30)
    return bornes[0], bornes[1], brut, facteur


def _coherence(projections: np.ndarray, dedans: np.ndarray):
    """Cohérence d'un bord et direction moyenne de son contraste (REQ-RED-006)."""
    projections = projections * dedans[..., None]
    moyenne = projections.mean(-2)
    norme = np.linalg.norm(moyenne, axis=-1)
    direction = moyenne / np.maximum(norme, 1e-6)[..., None]
    accord = np.clip((projections * direction[..., None, :]).sum(-1), 0, 1)
    return 0.5 * accord.mean(-1) + 0.5 * (accord > 0.25).mean(-1), direction


def _le_long(gx, gy, x, y, nx, ny):
    """Cohérence du contraste projeté sur la normale (nx, ny) aux points (x, y) (REQ-RED-006)."""
    hauteur, largeur = gx.shape[:2]
    xi = np.round(x).astype(int)
    yi = np.round(y).astype(int)
    dedans = (xi >= 0) & (xi < largeur) & (yi >= 0) & (yi < hauteur)
    xi = np.clip(xi, 0, largeur - 1)
    yi = np.clip(yi, 0, hauteur - 1)
    return _coherence(gx[yi, xi] * nx[..., None] + gy[yi, xi] * ny[..., None], dedans)


def _parabole(a, b, fleche, t):
    """Points et normales d'un bord en parabole de a à b, aux positions t (REQ-RED-006)."""
    corde = b - a
    x = a[..., 0:1] + corde[..., 0:1] * (t + 1) / 2
    y = a[..., 1:2] + corde[..., 1:2] * (t + 1) / 2 + fleche[..., None] * (1 - t * t)
    pente = (corde[..., 1:2] / 2 - 2 * fleche[..., None] * t) / np.maximum(corde[..., 0:1] / 2, 1)
    norme = np.sqrt(1 + pente * pente)
    return x, y, -pente / norme, 1 / norme


def _arc(gx, gy, a, b, fleche, n=_POINTS_BORD):
    """Cohérence de bords courbes (a, b : n × 2 ; flèche : n) (REQ-RED-006)."""
    t = np.linspace(-1, 1, n) * 0.97
    return _le_long(gx, gy, *_parabole(a, b, fleche, t))


def _cote(gx, gy, a, b, n=_POINTS_BORD):
    """Cohérence de côtés droits ; le bord de la photo compte 0,5 (REQ-RED-006)."""
    t = np.linspace(0.03, 0.97, n)
    d = b - a
    x = a[..., 0:1] + d[..., 0:1] * t
    y = a[..., 1:2] + d[..., 1:2] * t
    norme = np.maximum(np.linalg.norm(d, axis=-1), 1)[..., None]
    nx = np.broadcast_to(d[..., 1:2] / norme, x.shape)
    ny = np.broadcast_to(-d[..., 0:1] / norme, x.shape)
    coherence, _ = _le_long(gx, gy, x, y, nx, ny)
    largeur = gx.shape[1]
    sur_le_bord = ((x <= 2) | (x >= largeur - 3)).mean(-1) > 0.6
    return np.maximum(coherence, _COHERENCE_BORD_PHOTO * sur_le_bord)


def _plein(brut: np.ndarray) -> np.ndarray:
    """Part dessinée autour de chaque pixel (REQ-RED-006)."""
    k = max(3, int(max(brut.shape) * 0.012) | 1)
    return cv2.blur((brut > 22).astype(np.float32), (k, k))


def _densite(plein, contours):
    """Part dessinée de l'intérieur de chaque contour (REQ-RED-006)."""
    hauteur, largeur = plein.shape
    u, v = np.meshgrid(np.linspace(0.12, 0.88, 14), np.linspace(0.12, 0.88, 18))
    u, v = u.ravel(), v.ravel()
    poids = [(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v]
    coins = [contours[:, i : i + 2] for i in (0, 2, 4, 6)]
    x = sum(p[:, 0:1] * q for p, q in zip(coins, poids, strict=True))
    y = sum(p[:, 1:2] * q for p, q in zip(coins, poids, strict=True))
    xi = np.clip(np.round(x).astype(int), 0, largeur - 1)
    yi = np.clip(np.round(y).astype(int), 0, hauteur - 1)
    return plein[yi, xi].mean(1)


def _note(gx, gy, plein, contours: np.ndarray) -> np.ndarray:
    """Certitude de chaque contour (n × 10), produit des facteurs de REQ-RED-006."""
    hauteur, largeur = gx.shape[:2]
    hg, hd, bd, bg = (contours[:, i : i + 2] for i in (0, 2, 4, 6))
    fleche_haut, fleche_bas = contours[:, 8], contours[:, 9]
    haut, sens_haut = _arc(gx, gy, hg, hd, fleche_haut)
    bas, sens_bas = _arc(gx, gy, bg, bd, fleche_bas)
    gauche = _cote(gx, gy, hg, bg)
    droite = _cote(gx, gy, hd, bd)
    milieu_haut = (hg + hd)[:, 1] / 2 + fleche_haut
    milieu_bas = (bg + bd)[:, 1] / 2 + fleche_bas
    largeur_moyenne = (np.linalg.norm(hd - hg, axis=1) + np.linalg.norm(bd - bg, axis=1)) / 2
    aire = np.clip(largeur_moyenne * (milieu_bas - milieu_haut) / (largeur * hauteur), 1e-4, 1)
    cotes = np.sqrt(gauche * droite) / 0.7
    dessin = np.minimum(1, 0.15 + _densite(plein, contours) / 0.19)
    opposes = np.where((sens_haut * sens_bas).sum(1) < -0.2, 1, 0.8)
    return np.sqrt(haut * bas) * (0.25 + 0.75 * np.minimum(1, cotes)) * aire**0.2 * dessin * opposes


# --- Recherche à 224 pixels, puis affinage ---------------------------------------------------


def _chercher(rvb: np.ndarray):
    """Meilleur contour sans doute parmi les 5 affinés, ou premier ramené à 0,30 (REQ-RED-006)."""
    recherche = _rechercher(rvb)
    if recherche is None:
        return None
    affines, tous = recherche
    premier = None
    for note, contour in affines[:_CONTOURS_EXAMINES]:
        contour = _elargir(rvb, contour)
        doutes = _doutes(_mesures(rvb, contour, tous))
        if not doutes:
            return note, contour
        if premier is None:
            premier = (min(note, CERTITUDE_DOUTE), contour)
            if not _examiner_suivant(doutes):
                break
    return premier


def _examiner_suivant(doutes: list[str]) -> bool:
    """Suivant examiné seulement après deux matières ou une surface nue (REQ-RED-006).

    Si le meilleur contour cumule « deux matières » ou « surface nue » avec un autre doute,
    cet autre doute l'emporte (« pour tout autre doute, non ») : les suivants ne sont pas
    examinés.
    """
    return set(doutes) <= _DOUTES_SUIVANT


def _rechercher(rvb: np.ndarray):
    """Contours affinés (note, contour en pixels de rvb) et tous les candidats (REQ-RED-006)."""
    gx, gy, brut, facteur = _champs(rvb, _COTE_RECHERCHE)
    candidats = _candidats(gx, gy)
    if len(candidats) == 0:
        return None
    notes = _note(gx, gy, _plein(brut), candidats)
    tous = (candidats / facteur, notes)
    distincts = _distincts(candidats, notes, 0.04 * gx.shape[0], _CONTOURS_AFFINES)
    return _affiner(rvb, candidats[distincts] / facteur), tous


def _distincts(contours, notes, ecart, nombre):
    """Indices des meilleurs contours dont un coin au moins diffère de ``ecart`` (REQ-RED-006)."""
    gardes: list[int] = []
    for k in np.argsort(-notes):
        if all(np.abs(contours[k] - contours[q])[:8].max() > ecart for q in gardes):
            gardes.append(int(k))
        if len(gardes) >= nombre:
            break
    return gardes


def _cotes_candidats(gx: np.ndarray):
    """11 côtés gauches, 11 côtés droits (x au milieu, pente) et bords de la photo (REQ-RED-006)."""
    hauteur, largeur = gx.shape[:2]
    xs = np.arange(0, largeur, 2)
    pentes = np.linspace(-0.33, 0.33, 23)
    lignes = np.arange(hauteur)
    xi = np.round(xs[:, None, None] + pentes[None, :, None] * (lignes - hauteur / 2)).astype(int)
    dedans = (xi >= 0) & (xi < largeur)
    contraste = gx[lignes[None, None], np.clip(xi, 0, largeur - 1)] * dedans[..., None]
    cumul = np.concatenate(
        [np.zeros((*contraste.shape[:2], 1, 3), np.float32), np.cumsum(contraste, 2)], 2
    )
    meilleur = np.zeros(contraste.shape[:2])
    for longueur in (int(hauteur * 0.25), int(hauteur * 0.4), int(hauteur * 0.52)):
        for debut in range(int(hauteur * 0.05), hauteur - longueur, 6):
            segment = np.linalg.norm(cumul[:, :, debut + longueur] - cumul[:, :, debut], axis=-1)
            meilleur = np.maximum(meilleur, segment / longueur)

    def choisir(cote: np.ndarray, nombre: int):
        restant = np.where(cote[:, None], meilleur, 0)
        choisis = []
        for _ in range(nombre):
            i, j = np.unravel_index(np.argmax(restant), restant.shape)
            if restant[i, j] < 0.1:
                break
            choisis.append((xs[i], pentes[j]))
            restant[max(0, i - 1) : i + 2, max(0, j - 2) : j + 3] = 0
        return choisis

    gauches = choisir(xs < largeur * 0.5, 11) + [(0, 0.0)]
    droites = choisir(xs > largeur * 0.5, 11) + [(largeur - 1, 0.0)]
    return gauches, droites


def _candidats(gx: np.ndarray, gy: np.ndarray) -> np.ndarray:
    """Contours candidats à 224 pixels : paires de côtés et de bords courbes (REQ-RED-006)."""
    hauteur, largeur = gx.shape[:2]
    gauches, droites = _cotes_candidats(gx)
    milieux, inclinaisons, courbures = (
        z.ravel()
        for z in np.meshgrid(
            np.arange(int(hauteur * 0.04), int(hauteur * 0.97), 2),
            np.linspace(-0.08, 0.08, 5),
            np.linspace(-0.08, 0.2, 8),
            indexing="ij",
        )
    )
    candidats = []
    for x_gauche, pente_gauche in gauches:
        for x_droite, pente_droite in droites:
            if (x_gauche, pente_gauche) == (0, 0.0) and (x_droite, pente_droite) == (
                largeur - 1,
                0.0,
            ):
                continue
            xa = x_gauche + pente_gauche * (milieux - hauteur / 2)
            xb = x_droite + pente_droite * (milieux - hauteur / 2)
            corde = xb - xa
            if np.median(corde) < largeur * 0.3:
                continue
            fleche = courbures * corde
            ya = milieux - inclinaisons * corde - fleche * 0.5
            yb = milieux + inclinaisons * corde - fleche * 0.5
            notes, _ = _arc(gx, gy, np.c_[xa, ya], np.c_[xb, yb], fleche, 17)
            bords = _meilleurs_bords(notes, milieux)

            def gauche(y, x0=x_gauche, p=pente_gauche):
                return x0 + p * (y - hauteur / 2)

            def droite(y, x0=x_droite, p=pente_droite):
                return x0 + p * (y - hauteur / 2)

            for p in bords:
                for q in bords:
                    ecart = milieux[q] - milieux[p]
                    if hauteur * 0.15 < ecart < hauteur * 0.8 and courbures[q] >= max(
                        0, courbures[p] - 0.03
                    ):
                        candidats.append(
                            (
                                gauche(ya[p]),
                                ya[p],
                                droite(yb[p]),
                                yb[p],
                                droite(yb[q]),
                                yb[q],
                                gauche(ya[q]),
                                ya[q],
                                fleche[p],
                                fleche[q],
                            )
                        )
    return np.array(candidats, dtype=float).reshape(-1, 10)


def _meilleurs_bords(notes: np.ndarray, milieux: np.ndarray, nombre: int = 9) -> list[int]:
    """9 bords courbes les plus cohérents, à plus de 3 pixels l'un de l'autre (REQ-RED-006)."""
    bords: list[int] = []
    for k in np.argsort(-notes)[:160]:
        if all(abs(milieux[k] - milieux[q]) > 3 for q in bords):
            bords.append(int(k))
        if len(bords) >= nombre:
            break
    return bords


def _affiner(rvb: np.ndarray, contours: np.ndarray):
    """Affinage à 320 puis 640 pixels par tirages à graine fixe (REQ-RED-006)."""
    tirage = np.random.default_rng(_GRAINE)
    resultats = []
    for cote, pas in _AFFINAGES:
        gx, gy, brut, facteur = _champs(rvb, cote)
        plein = _plein(brut)
        ecart_initial = pas * max(gx.shape[:2])
        resultats = [
            _affiner_un(gx, gy, plein, contour * facteur, ecart_initial, tirage)
            for contour in contours
        ]
        resultats.sort(key=lambda r: -r[0])
        resultats = [(note, contour / facteur) for note, contour in resultats]
        contours = np.array([contour for _, contour in resultats[:_CONTOURS_EXAMINES]])
    return resultats


def _admis(contours, hauteur, largeur):
    """Limites de la recherche, gardées pendant l'affinage (REQ-RED-006)."""
    x, y = contours[:, [0, 2, 4, 6]], contours[:, [1, 3, 5, 7]]
    corde_haut = np.maximum(np.hypot(x[:, 1] - x[:, 0], y[:, 1] - y[:, 0]), 1)
    corde_bas = np.maximum(np.hypot(x[:, 2] - x[:, 3], y[:, 2] - y[:, 3]), 1)
    haut, bas = contours[:, 8] / corde_haut, contours[:, 9] / corde_bas
    dessus = (y[:, 0] + y[:, 1]) / 2 + contours[:, 8]
    dessous = (y[:, 2] + y[:, 3]) / 2 + contours[:, 9]
    taille = (dessous - dessus) / hauteur
    large = (corde_haut + corde_bas) / 2 / largeur
    return (bas >= np.maximum(0, haut - 0.03)) & (taille >= 0.15) & (taille <= 0.8) & (large >= 0.3)


def _affiner_un(gx, gy, plein, contour, ecart, tirage):
    """Tirages autour du contour ; garde le meilleur, resserre sinon (REQ-RED-006)."""
    largeur = gx.shape[1]
    meilleur = contour
    note = _note(gx, gy, plein, meilleur[None])[0]
    for _ in range(9):
        essais = meilleur + tirage.normal(0, ecart, (70, 10)) * (tirage.random((70, 10)) < 0.35)
        essais[:, [0, 2, 4, 6]] = np.clip(essais[:, [0, 2, 4, 6]], 0, largeur - 1)
        essais[:, 9] = np.maximum(essais[:, 9], 0)
        notes = np.where(_admis(essais, *gx.shape[:2]), _note(gx, gy, plein, essais), -1.0)
        k = int(np.argmax(notes))
        if notes[k] > note:
            meilleur, note = essais[k], notes[k]
        else:
            ecart *= 0.7
    return float(note), meilleur


# --- Lecture de la matière le long du contour ------------------------------------------------


def _carte(contour, u, v):
    """(u, v) du cadre → pixels : perspective des 4 coins, plus les flèches (REQ-RED-006)."""
    u, v = np.asarray(u, float), np.asarray(v, float)
    unite = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    matrice = cv2.getPerspectiveTransform(unite, np.float32(contour[:8].reshape(4, 2)))
    points = np.float32(np.dstack([u.ravel(), v.ravel()])).reshape(-1, 1, 2)
    points = cv2.perspectiveTransform(points, matrice).reshape(-1, 2)
    poids = 1 - (2 * u.ravel() - 1) ** 2
    points[:, 1] += poids * (contour[8] * (1 - v.ravel()) + contour[9] * v.ravel())
    return points.reshape(*u.shape, 2)


def _lab(rvb: np.ndarray, cote: int = _COTE_CONTROLE):
    """Image Lab réduite et lissée pour lire la matière (REQ-RED-006)."""
    image, facteur = _reduire(rvb, cote)
    return cv2.cvtColor(cv2.medianBlur(image, 5), cv2.COLOR_RGB2LAB).astype(np.float32), facteur


def _lire(image, points):
    """Valeurs de l'image aux points, et points dans l'image (REQ-RED-006)."""
    hauteur, largeur = image.shape[:2]
    x = np.round(points[..., 0]).astype(int)
    y = np.round(points[..., 1]).astype(int)
    dedans = (x >= 0) & (x < largeur) & (y >= 0) & (y < hauteur)
    return image[np.clip(y, 0, hauteur - 1), np.clip(x, 0, largeur - 1)], dedans


def _distance(a, b):
    """Écart de teinte Lab, la clarté comptant 0,3 (REQ-RED-006)."""
    d = a - b
    return np.sqrt((0.3 * d[..., 0]) ** 2 + d[..., 1] ** 2 + d[..., 2] ** 2)


def _bandes(lab, contour, us, vs):
    """Valeurs lues sur la grille (us, vs) du cadre (REQ-RED-006)."""
    u, v = np.meshgrid(us, vs)
    return _lire(lab, _carte(contour, u, v))


def _mediane(lab, contour, us, vs):
    """Teinte médiane sur la grille, ou None si elle sort de la photo (REQ-RED-006)."""
    valeurs, dedans = _bandes(lab, contour, us, vs)
    return np.median(valeurs[dedans], 0) if dedans.sum() > 5 else None


def _suite(gx, gy, a, b, fleche, t, tolerance=2):
    """Cohérence du bord courbe a–b prolongé aux positions t (|t| > 1) (REQ-RED-006)."""
    hauteur, largeur = gx.shape[:2]
    fleche = np.asarray(fleche, float)
    x, y, nx, ny = _parabole(a, b, fleche, np.linspace(-0.97, 0.97, _POINTS_BORD))
    _, direction = _le_long(gx, gy, x, y, nx, ny)
    x, y, nx, ny = _parabole(a, b, fleche, np.asarray(t, float))
    dans = (x > 1) & (x < largeur - 2)
    if dans.sum() < 0.5 * len(t):
        return 0.0
    meilleur = 0.0
    xi = np.round(x).astype(int).clip(0, largeur - 1)
    for dy in range(-tolerance, tolerance + 1):
        yi = np.round(y + dy).astype(int).clip(0, hauteur - 1)
        projection = gx[yi, xi] * nx[:, None] + gy[yi, xi] * ny[:, None]
        accord = np.clip((projection * direction).sum(-1), 0, 1)[dans]
        meilleur = max(meilleur, float(0.5 * accord.mean() + 0.5 * (accord > 0.25).mean()))
    return meilleur


# --- Côté trop court -------------------------------------------------------------------------


def _elargir(rvb, contour0, pas=0.01, maximum=0.10):
    """Côté repoussé tant que la matière et un bord courbe continuent (REQ-RED-006)."""
    gx, gy, _, facteur = _champs(rvb, _COTE_DECODAGE)
    lab, _ = _lab(rvb, _COTE_DECODAGE)
    contour = np.array(contour0) * facteur
    v = np.linspace(0.12, 0.88, 45)
    repousse = [0.0, 0.0]
    for k, sens in ((0, -1), (1, 1)):
        repousse[k] = _repousser(gx, gy, lab, contour, v, sens, pas, maximum)
    if max(repousse) == 0:
        return contour0
    gauche, droite = repousse
    bords = _carte(contour, [[-gauche, 1 + droite], [-gauche, 1 + droite]], [[0, 0], [1, 1]])
    milieux = _carte(contour, [[(1 + droite - gauche) / 2] * 2], [[0, 1]])[0]
    nouveau = np.r_[
        bords[0, 0],
        bords[0, 1],
        bords[1, 1],
        bords[1, 0],
        milieux[0, 1] - (bords[0, 0, 1] + bords[0, 1, 1]) / 2,
        milieux[1, 1] - (bords[1, 0, 1] + bords[1, 1, 1]) / 2,
    ]
    nouveau[[0, 2, 4, 6]] = np.clip(nouveau[[0, 2, 4, 6]], 0, lab.shape[1])
    return nouveau / facteur


def _repousser(gx, gy, lab, contour, v, sens, pas, maximum) -> float:
    """Part de la largeur dont un côté est repoussé (REQ-RED-006)."""
    depart = 0.0 if sens < 0 else 1.0
    precedente = _bandes(lab, contour, [depart - sens * 0.03], v)[0]
    clarte = np.median(precedente[..., 0])
    repousse = 0.0
    for i in range(1, int(maximum / pas) + 1):
        ecart = pas * i
        bande, dedans = _bandes(lab, contour, [depart + sens * (ecart + 0.004)], v)
        if not dedans.mean() > 0.6:
            break
        if (_distance(precedente, bande) < 12)[dedans].mean() < 0.6:
            break
        if np.median(bande[..., 0]) < 0.8 * clarte:
            break
        t = sens * np.linspace(1 + 2 * (ecart - pas), 1 + 2 * ecart + 0.02, 7)
        haut = _suite(gx, gy, contour[0:2], contour[2:4], contour[8], t)
        bas = _suite(gx, gy, contour[6:8], contour[4:6], contour[9], t)
        if max(haut, bas) < 0.3:
            break
        repousse = ecart
        precedente = bande
    return repousse


# --- Doutes ----------------------------------------------------------------------------------


def _prolongement(rvb, contour0, extension=0.16) -> float:
    """Les bords haut et bas se prolongent-ils tous deux au-delà d'un même côté ? (REQ-RED-006)."""
    gx, gy, _, facteur = _champs(rvb, _COTE_CONTROLE)
    contour = np.array(contour0) * facteur
    largeur = gx.shape[1]
    resultat = 0.0
    for sens in (-1, 1):
        suites = []
        for a, b, fleche in (
            (contour[0:2], contour[2:4], contour[8]),
            (contour[6:8], contour[4:6], contour[9]),
        ):
            fleche = np.asarray(fleche, float)
            x, y, nx, ny = _parabole(a, b, fleche, np.linspace(-0.97, 0.97, _POINTS_BORD))
            _, direction = _le_long(gx, gy, x, y, nx, ny)
            t = sens * np.linspace(1.04, 1 + 2 * extension, 14)
            x, y, nx, ny = _parabole(a, b, fleche, t)
            dans = (x > 1) & (x < largeur - 2)
            suites.append(0.0 if dans.sum() < 6 else _accord(gx, gy, x, y, nx, ny, direction, dans))
        resultat = max(resultat, min(round(s, 2) for s in suites))
    return resultat


def _accord(gx, gy, x, y, nx, ny, direction, dans, tolerance=3) -> float:
    """Meilleure cohérence avec la direction donnée, à 3 pixels près en y (REQ-RED-006)."""
    hauteur, largeur = gx.shape[:2]
    xi = np.round(x).astype(int).clip(0, largeur - 1)
    meilleur = 0.0
    for dy in range(-tolerance, tolerance + 1):
        yi = np.round(y + dy).astype(int).clip(0, hauteur - 1)
        projection = gx[yi, xi] * nx[:, None] + gy[yi, xi] * ny[:, None]
        accord = np.clip((projection * direction).sum(-1), 0, 1)[dans]
        meilleur = max(meilleur, float(0.5 * accord.mean() + 0.5 * (accord > 0.25).mean()))
    return meilleur


def _separation(rvb, contour0) -> float:
    """Bande de la matière extérieure qui sépare deux objets, de 30 à 70 % (REQ-RED-006)."""
    lab, facteur = _lab(rvb)
    contour = np.array(contour0) * facteur
    us = np.linspace(0.1, 0.9, 30)
    vs = np.linspace(0.3, 0.7, 61)
    matiere = _mediane(lab, contour, us, [0.03, 0.05, 0.07, 0.93, 0.95, 0.97])
    if matiere is None:
        return 0.0
    lignes, _ = _bandes(lab, contour, us, vs)
    mediane = np.median(lignes, 1, keepdims=True)
    autre = (_distance(lignes, matiere) > 14).mean(1) > 0.85
    unie = (_distance(lignes, mediane) < 9).mean(1) > 0.8
    dehors = np.zeros(len(vs), bool)
    for exterieur in (
        _mediane(lab, contour, us, [-0.06, -0.04]),
        _mediane(lab, contour, us, [1.04, 1.06]),
    ):
        if exterieur is not None:
            dehors |= _distance(mediane[:, 0], exterieur) < 16
    bande = autre & unie & dehors
    return float((bande[:-2] & bande[1:-1] & bande[2:]).any())


def _mesures(rvb, contour, tous) -> dict:
    """Mesures qui portent les motifs de doute d'un contour (REQ-RED-006)."""
    largeur = rvb.shape[1]
    lab, facteur = _lab(rvb)
    reduit = np.array(contour) * facteur
    us = np.linspace(0.08, 0.92, 40)
    haut = _mediane(lab, reduit, us, np.linspace(0.02, 0.11, 7))
    bas = _mediane(lab, reduit, us, np.linspace(0.89, 0.98, 7))
    if haut is None or bas is None:
        return {"hors": 1}
    mesures = {
        "ab": float(np.hypot(*(haut - bas)[1:])),
        "dehors_oppose": _dehors_oppose(lab, reduit, us, haut, bas),
        "cote": _bande_laterale(lab, reduit),
        "prol": _prolongement(rvb, contour),
        "sep": _separation(rvb, contour),
        "dessin": _dessin(rvb, contour),
        "cx": float(abs(np.mean(np.array(contour)[[0, 2, 4, 6]]) / largeur - 0.5)),
        "riv": _rivale(lab, facteur, us, contour, tous, (haut + bas) / 2),
    }
    dessus, _ = _bandes(lab, reduit, us, [-0.06, -0.04])
    dessous, _ = _bandes(lab, reduit, us, [1.04, 1.06])
    mesures["dehors"] = max(
        float((_distance(dessus, haut) < 10).mean()), float((_distance(dessous, bas) < 10).mean())
    )
    mesures["L"] = float(min(haut[0], bas[0]))
    x = np.array(contour)[[0, 6, 2, 4]] / largeur
    mesures["bords"] = int((x[:2] < 0.012).all() and (x[2:] > 0.988).all())
    return mesures


def _dehors_oppose(lab, contour, us, haut, bas) -> float:
    """Ressemblance de la matière du haut (du bas) à l'extérieur opposé (REQ-RED-006)."""
    ecart = float(_distance(haut, bas))
    resultat = 0.0
    for matiere, exterieur in ((bas, [-0.07, -0.04]), (haut, [1.04, 1.07])):
        dehors = _mediane(lab, contour, us, exterieur)
        if dehors is not None and ecart > 7:
            resultat = max(resultat, 1 - float(_distance(matiere, dehors)) / ecart)
    return resultat


def _bande_laterale(lab, contour) -> float:
    """Part d'un côté bordé, à l'intérieur, d'une bande unie d'une autre matière (REQ-RED-006)."""
    v = np.linspace(0.08, 0.92, 50)
    resultat = 0.0
    for bord, interieur in (((0.015, 0.03, 0.045), 0.13), ((0.985, 0.97, 0.955), 0.87)):
        lisiere, _ = _bandes(lab, contour, list(bord), v)
        dedans, _ = _bandes(lab, contour, [interieur], v)
        lisiere = np.median(lisiere, 1)
        dedans = dedans[:, 0]
        unie = _distance(lisiere, np.median(lisiere, 0)) < 12
        resultat = max(resultat, float(((_distance(lisiere, dedans) > 14) & unie).mean()))
    return resultat


def _dessin(rvb, contour) -> float:
    """Part dessinée de l'intérieur, reflets verticaux non comptés (REQ-RED-006)."""
    _, gy, _, facteur = _champs(rvb, _COTE_DECODAGE)
    u, v = np.meshgrid(np.linspace(0.1, 0.9, 60), np.linspace(0.08, 0.92, 70))
    contraste, _ = _lire(gy, _carte(np.array(contour) * facteur, u, v))
    dessine = np.linalg.norm(contraste, axis=2) > 0.45
    return float(np.minimum(dessine.mean(1), 0.3).mean())


def _rivale(lab, facteur, us, contour, tous, matiere) -> float:
    """Note relative d'un contour disjoint de même matière et d'aire comparable (REQ-RED-006)."""
    candidats, notes = tous
    c = np.array(contour)
    haut_c = np.minimum(candidats[:, 1], candidats[:, 3])
    bas_c = np.maximum(candidats[:, 5], candidats[:, 7]) + candidats[:, 9] * 0.5
    haut, bas = min(c[1], c[3]), max(c[5], c[7])
    recouvrement = np.minimum(bas_c, bas) - np.maximum(haut_c, haut)
    hauteur = np.minimum(bas_c - haut_c, bas - haut)
    aires = ((candidats[:, 2] - candidats[:, 0] + candidats[:, 4] - candidats[:, 6]) / 2) * (
        (candidats[:, 7] + candidats[:, 5] - candidats[:, 1] - candidats[:, 3]) / 2
        + candidats[:, 9]
        - candidats[:, 8]
    )
    largeur = (c[2] - c[0] + c[4] - c[6]) / 2
    aire = largeur * ((c[7] + c[5] - c[1] - c[3]) / 2 + c[9] - c[8])
    gauche_c = (candidats[:, 0] + candidats[:, 6]) / 2
    droite_c = (candidats[:, 2] + candidats[:, 4]) / 2
    gauche, droite = (c[0] + c[6]) / 2, (c[2] + c[4]) / 2
    cote_a_cote = np.minimum(droite_c, droite) - np.maximum(gauche_c, gauche)
    etroit = np.minimum(droite_c - gauche_c, droite - gauche)
    separes = (recouvrement < 0.1 * hauteur) | (cote_a_cote < 0.1 * etroit)
    proche = np.abs(candidats[:, :8] - c[:8]).max(1).argmin()
    sa_note = notes[proche]
    disjoints = np.where(separes & (aires > 0.5 * aire))[0]
    for i in disjoints[np.argsort(-notes[disjoints])][:40]:
        if notes[i] < 0.7 * sa_note:
            break
        autre = candidats[i] * facteur
        haut_autre = _mediane(lab, autre, us, [0.05, 0.08])
        bas_autre = _mediane(lab, autre, us, [0.92, 0.95])
        if haut_autre is None or bas_autre is None:
            continue
        if max(float(_distance(haut_autre, matiere)), float(_distance(bas_autre, matiere))) < 16:
            return float(notes[i] / sa_note)
    return 0.0


def _doutes(mesures: dict) -> list[str]:
    """Motifs de doute d'un contour ; chacun ramène la certitude à 0,30 (REQ-RED-006)."""
    if "hors" in mesures:
        return ["mal placé"]
    regles = (
        ("coupé", mesures["prol"] >= 0.55),
        ("deux matières", mesures["ab"] > 7),
        ("deux matières", mesures["dehors_oppose"] > 0.4),
        ("deux matières", mesures["cote"] > 0.6),
        ("surface nue", mesures["dessin"] < _DESSIN_MIN),
        ("deux objets", mesures["sep"] > 0.9),
        ("excentré", mesures["cx"] > 0.18),
        ("rivale", mesures["riv"] > 0.8),
        ("deux bords", bool(mesures["bords"])),
        ("sombre", mesures["L"] < 75 and mesures["dehors"] > 0.25),
    )
    return [motif for motif, vrai in regles if vrai]
