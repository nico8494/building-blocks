"""Redressement, recadrage et images rendues (REQ-RED-003, 004, 007, 008)."""

import io
import math
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from .photo import (
    MOTIF_CADRE,
    MOTIF_ILLISIBLE,
    MOTIF_PARAMETRE,
    Echec,
    decoder,
    est_nombre,
    ouvrir,
    vers_brut,
)
from .rendu_net import rendre_net

PLUS_GRAND_COTE_DEFAUT = 1_000
POIDS_VISE_DEFAUT = 100_000
PLUS_GRAND_COTE_VIGNETTE_DEFAUT = 300
QUALITES = tuple(range(90, 69, -2))
QUALITE_VIGNETTE = 75
_AIRE_MIN = 0.01
_COURBURE_MAX = 0.5
_ANGLE_MAX = 1.15
_COURBURE_PLEINE = 0.08
_LIGNES = 256


@dataclass(frozen=True)
class Redressement:
    """Image redressée et vignette en WebP, ou motif d'échec (REQ-RED-003, REQ-RED-004)."""

    reussi: bool
    image: bytes
    vignette: bytes
    largeur: int
    hauteur: int
    largeur_vignette: int
    hauteur_vignette: int
    poids: int
    qualite: int
    motif: str | None


def _echec(motif: str) -> Redressement:
    return Redressement(False, b"", b"", 0, 0, 0, 0, 0, 0, motif)


def redresser(
    photo: bytes,
    coins,
    plus_grand_cote: int = PLUS_GRAND_COTE_DEFAUT,
    poids_vise: int = POIDS_VISE_DEFAUT,
    plus_grand_cote_vignette: int = PLUS_GRAND_COTE_VIGNETTE_DEFAUT,
    courbures=None,
    rendu_net: bool = False,
) -> Redressement:
    """Redresse et recadre la photo selon 4 coins ; ne lève jamais (REQ-RED-003, REQ-RED-004).

    Le premier coin devient le haut gauche du résultat ; les coins sont en proportion de la
    photo remise dans le bon sens (REQ-RED-001). ``courbures`` : haut et bas, telles que rendues par
    ``proposer_contour`` (REQ-RED-007). ``rendu_net`` : image plus lisible (REQ-RED-008).
    """
    try:
        for parametre in (plus_grand_cote, poids_vise, plus_grand_cote_vignette):
            if not isinstance(parametre, int) or isinstance(parametre, bool) or parametre < 1:
                raise Echec(MOTIF_PARAMETRE)
        if not isinstance(rendu_net, bool):
            raise Echec(MOTIF_PARAMETRE)
        image_source = ouvrir(photo)
        proportions = _valider_coins(coins)
        points = proportions * (image_source.largeur, image_source.hauteur)
        fleches = _valider_courbures(courbures, points)
        return _rendre(
            image_source,
            proportions,
            fleches,
            plus_grand_cote,
            poids_vise,
            plus_grand_cote_vignette,
            rendu_net,
        )
    except Echec as echec:
        return _echec(echec.motif)
    except Exception:
        return _echec(MOTIF_ILLISIBLE)


def _valider_coins(coins) -> np.ndarray:
    """4 coins numériques ramenés aux bords, cadre convexe dans le bon sens (REQ-RED-003)."""
    try:
        liste = [list(coin) for coin in coins]
    except TypeError as erreur:
        raise Echec(MOTIF_CADRE) from erreur
    if isinstance(coins, str | bytes) or len(liste) != 4:
        raise Echec(MOTIF_CADRE)
    if any(len(coin) != 2 or not all(est_nombre(v) for v in coin) for coin in liste):
        raise Echec(MOTIF_CADRE)
    points = np.clip(np.array(liste, dtype=np.float64), 0.0, 1.0)
    for i in range(4):
        avant, apres = points[i] - points[i - 1], points[(i + 1) % 4] - points[i]
        if avant[0] * apres[1] - avant[1] * apres[0] <= 0:
            raise Echec(MOTIF_CADRE)
    x, y = points[:, 0], points[:, 1]
    aire = (np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)) / 2
    if aire < _AIRE_MIN:
        raise Echec(MOTIF_CADRE)
    return points


def _valider_courbures(courbures, points: np.ndarray) -> tuple[float, float, float] | None:
    """Flèches haut et bas en pixels et angle de l'arrondi ; None sans courbure (REQ-RED-007)."""
    if courbures is None:
        return None
    try:
        valeurs = list(courbures)
    except TypeError as erreur:
        raise Echec(MOTIF_CADRE) from erreur
    if isinstance(courbures, str | bytes) or len(valeurs) != 2:
        raise Echec(MOTIF_CADRE)
    if any(not est_nombre(v) or abs(v) > _COURBURE_MAX for v in valeurs):
        raise Echec(MOTIF_CADRE)
    plus_grande = max(abs(v) for v in valeurs)
    if plus_grande == 0:
        return None
    hg, hd, bd, bg = points
    haut = valeurs[0] * np.hypot(*(hd - hg))
    bas = valeurs[1] * np.hypot(*(bd - bg))
    u = np.linspace(0, 1, 65)
    bombe = 1 - (2 * u - 1) ** 2
    y_haut = hg[1] + (hd[1] - hg[1]) * u + haut * bombe
    y_bas = bg[1] + (bd[1] - bg[1]) * u + bas * bombe
    x_haut, x_bas = hg[0] + (hd[0] - hg[0]) * u, bg[0] + (bd[0] - bg[0]) * u
    # Les bords se touchent si, à une même position, le bas n'est plus du côté du bas.
    sens = (bg - hg + bd - hd) / 2
    if (((x_bas - x_haut) * sens[0] + (y_bas - y_haut) * sens[1]) <= 0).any():
        raise Echec(MOTIF_CADRE)
    return haut, bas, _ANGLE_MAX * min(1.0, plus_grande / _COURBURE_PLEINE)


def _taille(largeur: float, hauteur: float, plus_grand_cote: int) -> tuple[int, int]:
    """Dimensions aux mêmes proportions, jamais agrandies (REQ-RED-004)."""
    facteur = min(1.0, plus_grand_cote / max(largeur, hauteur))
    return max(1, round(largeur * facteur)), max(1, round(hauteur * facteur))


def _rendre(
    source, proportions, fleches, plus_grand_cote, poids_vise, cote_vignette, rendu_net
) -> Redressement:
    """Cadre vers un rectangle, aplati si une courbure est donnée, puis WebP (REQ-RED-003 à 008)."""
    points = proportions * (source.largeur, source.hauteur)
    cotes = np.hypot(*(np.roll(points, -1, axis=0) - points).T)
    largeur_cadre = (cotes[0] + cotes[2]) / 2
    hauteur_cadre = (cotes[3] + cotes[1]) / 2
    if fleches is not None:
        haut, bas, angle = fleches
        largeur_cadre *= angle / math.sin(angle)
        milieu_haut = (points[0] + points[1]) / 2 + (0, haut)
        milieu_bas = (points[2] + points[3]) / 2 + (0, bas)
        hauteur_cadre = float(np.hypot(*(milieu_bas - milieu_haut)))
    taille_finale = _taille(largeur_cadre, hauteur_cadre, plus_grand_cote)
    reduction = min(1.0, plus_grand_cote / max(largeur_cadre, hauteur_cadre))
    pixels = decoder(source, reduction)
    hauteur_decodee, largeur_decodee = pixels.shape[:2]
    echelle = largeur_decodee / source.largeur_brute
    bruts = np.array(
        [vers_brut(u, v, source.orientation) for u, v in proportions], dtype=np.float64
    ) * (largeur_decodee, hauteur_decodee)
    taille_travail = (
        max(taille_finale[0], round(largeur_cadre * echelle)),
        max(taille_finale[1], round(hauteur_cadre * echelle)),
    )
    if fleches is None:
        redressee = _perspective(pixels, bruts, taille_travail)
    else:
        redressee = _aplatir(pixels, source, points, fleches, taille_travail)
    del pixels
    if taille_travail != taille_finale:
        redressee = cv2.resize(redressee, taille_finale, interpolation=cv2.INTER_AREA)
    if rendu_net:
        redressee = rendre_net(redressee)
    image, qualite = _webp_au_poids(redressee, poids_vise)
    taille_vignette = _taille(*taille_finale, cote_vignette)
    vignette = redressee
    if taille_vignette != taille_finale:
        vignette = cv2.resize(redressee, taille_vignette, interpolation=cv2.INTER_AREA)
    return Redressement(
        True,
        image,
        _webp(vignette, QUALITE_VIGNETTE),
        taille_finale[0],
        taille_finale[1],
        taille_vignette[0],
        taille_vignette[1],
        len(image),
        qualite,
        None,
    )


def _perspective(pixels: np.ndarray, coins: np.ndarray, taille: tuple[int, int]) -> np.ndarray:
    """Perspective du cadre vers un rectangle de la taille donnée (REQ-RED-003)."""
    largeur, hauteur = taille
    rectangle = np.float32([[0, 0], [largeur, 0], [largeur, hauteur], [0, hauteur]])
    continue_ = cv2.getPerspectiveTransform(rectangle, coins.astype(np.float32)).astype(np.float64)
    vers_continu = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
    vers_pixel = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])
    matrice = vers_pixel @ continue_ @ vers_continu
    return cv2.warpPerspective(
        pixels,
        matrice,
        taille,
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _aplatir(pixels, source, points, fleches, taille) -> np.ndarray:
    """Bords courbes remis droits et largeur corrigée de l'arrondi (REQ-RED-007)."""
    haut, bas, angle = fleches
    largeur, hauteur = taille
    t = 2 * (np.arange(largeur) + 0.5) / largeur - 1
    u = (np.sin(angle * t) / math.sin(angle) + 1) / 2
    bombe = 1 - (2 * u - 1) ** 2
    carre = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    matrice = cv2.getPerspectiveTransform(carre, points.astype(np.float32))
    hauteur_brute, largeur_brute = pixels.shape[:2]
    resultat = np.empty((hauteur, largeur, 3), np.uint8)
    for debut in range(0, hauteur, _LIGNES):  # par bandes : mémoire bornée (REQ-RED-005)
        v = ((np.arange(debut, min(debut + _LIGNES, hauteur)) + 0.5) / hauteur)[:, None]
        w = matrice[2, 0] * u + matrice[2, 1] * v + matrice[2, 2]
        x = (matrice[0, 0] * u + matrice[0, 1] * v + matrice[0, 2]) / w
        y = (matrice[1, 0] * u + matrice[1, 1] * v + matrice[1, 2]) / w
        y = y + bombe * (haut * (1 - v) + bas * v)
        brut_x, brut_y = vers_brut(x / source.largeur, y / source.hauteur, source.orientation)
        resultat[debut : debut + len(v)] = cv2.remap(
            pixels,
            np.float32(brut_x * largeur_brute - 0.5),
            np.float32(brut_y * hauteur_brute - 0.5),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
    return resultat


def _webp(pixels: np.ndarray, qualite: int) -> bytes:
    """WebP sans aucune métadonnée : ni EXIF, ni XMP, ni profil de couleur (REQ-RED-004)."""
    tampon = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(pixels), "RGB").save(tampon, "WEBP", quality=qualite)
    return tampon.getvalue()


def _webp_au_poids(pixels: np.ndarray, poids_vise: int) -> tuple[bytes, int]:
    """Plus haute qualité, de 90 à 70 par pas de 2, qui respecte le poids visé (REQ-RED-004)."""
    donnees = b""
    for qualite in QUALITES:
        donnees = _webp(pixels, qualite)
        if len(donnees) <= poids_vise:
            return donnees, qualite
    return donnees, QUALITES[-1]
