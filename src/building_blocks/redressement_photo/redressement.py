"""Redressement, recadrage et images rendues (REQ-RED-003, REQ-RED-004)."""

import io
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

PLUS_GRAND_COTE_DEFAUT = 1_000
POIDS_VISE_DEFAUT = 100_000
PLUS_GRAND_COTE_VIGNETTE_DEFAUT = 300
QUALITES = tuple(range(90, 69, -2))
QUALITE_VIGNETTE = 75
_AIRE_MIN = 0.01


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
) -> Redressement:
    """Redresse et recadre la photo selon 4 coins ; ne lève jamais (REQ-RED-003, REQ-RED-004).

    Le premier coin devient le haut gauche du résultat ; les coins sont en proportion de la
    photo remise dans le bon sens (REQ-RED-001).
    """
    try:
        for parametre in (plus_grand_cote, poids_vise, plus_grand_cote_vignette):
            if not isinstance(parametre, int) or isinstance(parametre, bool) or parametre < 1:
                raise Echec(MOTIF_PARAMETRE)
        image_source = ouvrir(photo)
        proportions = _valider_coins(coins)
        return _rendre(
            image_source, proportions, plus_grand_cote, poids_vise, plus_grand_cote_vignette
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


def _taille(largeur: float, hauteur: float, plus_grand_cote: int) -> tuple[int, int]:
    """Dimensions aux mêmes proportions, jamais agrandies (REQ-RED-004)."""
    facteur = min(1.0, plus_grand_cote / max(largeur, hauteur))
    return max(1, round(largeur * facteur)), max(1, round(hauteur * facteur))


def _rendre(source, proportions, plus_grand_cote, poids_vise, cote_vignette) -> Redressement:
    """Transformation de perspective du cadre vers un rectangle, puis WebP (REQ-RED-003/004)."""
    points = proportions * (source.largeur, source.hauteur)
    cotes = np.hypot(*(np.roll(points, -1, axis=0) - points).T)
    largeur_cadre = (cotes[0] + cotes[2]) / 2
    hauteur_cadre = (cotes[3] + cotes[1]) / 2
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
    redressee = _perspective(pixels, bruts, taille_travail)
    del pixels
    if taille_travail != taille_finale:
        redressee = cv2.resize(redressee, taille_finale, interpolation=cv2.INTER_AREA)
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
