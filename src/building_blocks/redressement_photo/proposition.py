"""Proposition des 4 coins d'un cadre contenant l'objet photographié (REQ-RED-002)."""

import math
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

SEUIL_DEFAUT = 0.30
CADRE_DEFAUT = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))

Coins = tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]

_COTE_TRAVAIL = 640
_NIVEAUX = 12
_SEUILS_CONTRASTE = (8, 14, 22)
_ZONE_MIN, _ZONE_MAX, _CONTOUR_MIN = 0.04, 0.90, 0.06
_SIMPLIFICATION = 0.004
_CONTRASTE_BORD, _RAYON_BORD, _BORD_IMAGE = 12, 3, 2
_PROPORTION_MIN = 0.6
_VOISINAGE, _VOISINS = 0.03, 12
_MARGE = 1.03


@dataclass(frozen=True)
class Proposition:
    """Proposition des 4 coins (REQ-RED-002) ; en cas d'échec, motif de REQ-RED-001."""

    reussi: bool
    trouve: bool
    coins: Coins
    certitude: float
    motif: str | None


def proposer_coins(photo: bytes, seuil: float = SEUIL_DEFAUT) -> Proposition:
    """Propose les 4 coins d'un cadre contenant l'objet ; ne lève jamais (REQ-RED-002).

    Les coins (haut gauche, haut droit, bas droit, bas gauche) sont en proportion de la
    largeur et de la hauteur de la photo remise dans le bon sens (REQ-RED-001).
    """
    try:
        if not est_nombre(seuil) or not 0 <= seuil <= 1:
            raise Echec(MOTIF_PARAMETRE)
        image = ouvrir(photo)
        reduction = min(1.0, _COTE_TRAVAIL / max(image.largeur, image.hauteur))
        pixels = orienter(decoder(image, reduction), image.orientation)
        taille = (
            max(1, round(image.largeur * reduction)),
            max(1, round(image.hauteur * reduction)),
        )
        if (pixels.shape[1], pixels.shape[0]) != taille:
            pixels = cv2.resize(pixels, taille, interpolation=cv2.INTER_AREA)
        meilleur = _meilleur_cadre(np.ascontiguousarray(pixels))
    except Echec as echec:
        return Proposition(False, False, CADRE_DEFAUT, 0.0, echec.motif)
    except Exception:
        return Proposition(False, False, CADRE_DEFAUT, 0.0, MOTIF_ILLISIBLE)
    if meilleur is None:
        return Proposition(True, False, CADRE_DEFAUT, 0.0, None)
    coins, certitude = meilleur
    if certitude >= seuil:
        return Proposition(True, True, coins, certitude, None)
    return Proposition(True, False, CADRE_DEFAUT, certitude, None)


def _meilleur_cadre(rvb: np.ndarray) -> tuple[Coins, float] | None:
    """Cadre de plus forte certitude, agrandi de la marge, en proportions (REQ-RED-002)."""
    hauteur, largeur = rvb.shape[:2]
    lab = cv2.cvtColor(cv2.bilateralFilter(rvb, 7, 30, 7), cv2.COLOR_RGB2LAB)
    contraste = _contraste(lab)
    contraste_proche = cv2.dilate(
        contraste, np.ones((2 * _RAYON_BORD + 1, 2 * _RAYON_BORD + 1), np.uint8)
    )
    candidats: list[tuple[np.ndarray, float]] = []
    for masque in _masques(lab, contraste):
        for zone, aire_zone in _zones(masque):
            candidat = _candidat(zone, aire_zone, contraste_proche)
            if candidat is not None:
                candidats.append(candidat)
    if not candidats:
        return None
    cadres = np.array([cadre for cadre, _ in candidats])
    voisins = _voisins(cadres, _VOISINAGE * math.hypot(largeur, hauteur))
    certitudes = np.array([certitude for _, certitude in candidats])
    certitudes = certitudes * np.minimum(1.0, voisins / _VOISINS) ** 0.3
    rang = int(np.argmax(certitudes))
    cadre = cadres[rang] + 0.5  # centres des pixels → coordonnées continues
    centre = cadre.mean(axis=0)
    cadre = centre + _MARGE * (cadre - centre)
    cadre[:, 0] = np.clip(cadre[:, 0], 0, largeur) / largeur
    cadre[:, 1] = np.clip(cadre[:, 1], 0, hauteur) / hauteur
    coins = tuple((float(x), float(y)) for x, y in cadre)
    return coins, float(np.clip(certitudes[rang], 0.0, 1.0))  # type: ignore[return-value]


def _contraste(lab: np.ndarray) -> np.ndarray:
    """Plus grande norme du gradient de Sobel des trois canaux, divisée par 4 (REQ-RED-002)."""
    contraste = None
    for canal in cv2.split(lab):
        valeurs = canal.astype(np.float32)
        norme = cv2.magnitude(
            cv2.Sobel(valeurs, cv2.CV_32F, 1, 0, ksize=3),
            cv2.Sobel(valeurs, cv2.CV_32F, 0, 1, ksize=3),
        )
        contraste = norme if contraste is None else np.maximum(contraste, norme)
    return contraste / 4


def _masques(lab: np.ndarray, contraste: np.ndarray):
    """Masques des zones candidates : niveaux des canaux, puis faible contraste (REQ-RED-002)."""
    fermeture = np.ones((5, 5), np.uint8)
    ouvertures = [
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (taille, taille)) for taille in (3, 9)
    ]
    for canal in cv2.split(lab):
        bas, haut = np.percentile(canal, [2, 98])
        if haut <= bas:
            continue
        for rang in range(1, _NIVEAUX + 1):
            niveau = bas + (haut - bas) * rang / (_NIVEAUX + 1)
            for masque in (canal > niveau, canal < niveau):
                ferme = cv2.morphologyEx(masque.astype(np.uint8), cv2.MORPH_CLOSE, fermeture)
                for ouverture in ouvertures:
                    yield cv2.morphologyEx(ferme, cv2.MORPH_OPEN, ouverture)
    erosion = np.ones((3, 3), np.uint8)
    for seuil in _SEUILS_CONTRASTE:
        yield cv2.erode((contraste < seuil).astype(np.uint8), erosion)


def _zones(masque: np.ndarray):
    """Contours extérieurs des zones connexes (4 voisins) retenues, avec leur aire (REQ-RED-002)."""
    total = masque.shape[0] * masque.shape[1]
    nombre, etiquettes, stats, _ = cv2.connectedComponentsWithStats(masque, connectivity=4)
    for etiquette in range(1, nombre):
        aire = int(stats[etiquette, cv2.CC_STAT_AREA])
        if not _ZONE_MIN * total <= aire <= _ZONE_MAX * total:
            continue
        x, y, largeur, hauteur = (int(v) for v in stats[etiquette, :4])
        zone = (etiquettes[y : y + hauteur, x : x + largeur] == etiquette).astype(np.uint8)
        contours, _ = cv2.findContours(
            zone, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE, offset=(x, y)
        )
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        if cv2.contourArea(contour) < _CONTOUR_MIN * total:
            continue
        yield contour, aire


def _candidat(
    contour: np.ndarray, aire_zone: int, contraste_proche: np.ndarray
) -> tuple[np.ndarray, float] | None:
    """Cadre à 4 côtés d'une zone et sa certitude, hors nombre de voisins (REQ-RED-002)."""
    enveloppe = cv2.convexHull(contour)
    enveloppe = cv2.approxPolyDP(
        enveloppe, _SIMPLIFICATION * cv2.arcLength(enveloppe, True), True
    ).reshape(-1, 2)
    points = enveloppe.astype(np.float64)
    if _aire_signee(points) < 0:
        points = points[::-1]
    cadre = _quatre_cotes(points)
    if cadre is None:
        return None
    hauteur, largeur = contraste_proche.shape
    aire_enveloppe = _aire_signee(points)
    aire_cadre = _aire_signee(cadre)
    if aire_enveloppe <= 0 or aire_cadre <= 0:
        return None
    facteurs = (
        min(1.0, aire_zone / aire_enveloppe),
        min(1.0, aire_enveloppe / aire_cadre),
        _part_contrastee(points, contraste_proche),
        _proportion(cadre),
        _angles(cadre),
        max(0.0, 1 - _ecart_centre(cadre, largeur, hauteur)),
        (aire_cadre / (largeur * hauteur)) ** 0.3,
    )
    return _ordonner(cadre), float(np.prod(facteurs))


def _aire_signee(points: np.ndarray) -> float:
    """Aire signée d'un polygone, positive dans le sens haut gauche → haut droit (REQ-RED-002)."""
    x, y = points[:, 0], points[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)) / 2


def _quatre_cotes(points: np.ndarray) -> np.ndarray | None:
    """Réduit l'enveloppe à 4 côtés en ajoutant le moins d'aire ; sinon None (REQ-RED-002)."""
    sommets = list(points)
    if len(sommets) < 4:
        return None
    while len(sommets) > 4:
        n = len(sommets)
        meilleur: tuple[float, int, np.ndarray] | None = None
        for i in range(n):
            a, b, c, d = sommets[i - 1], sommets[i], sommets[(i + 1) % n], sommets[(i + 2) % n]
            sommet = _prolongement(a, b, c, d)
            if sommet is None:
                continue
            ajout = abs(_aire_signee(np.array([b, sommet, c])))
            if meilleur is None or ajout < meilleur[0]:
                meilleur = (ajout, i, sommet)
        if meilleur is None:
            return None
        _, i, sommet = meilleur
        suivant = (i + 1) % n
        sommets[i] = sommet
        del sommets[suivant]
    return np.array(sommets)


def _prolongement(a, b, c, d) -> np.ndarray | None:
    """Point où se croisent les côtés (a, b) et (d, c) prolongés au-delà de b et c (REQ-RED-002)."""
    u, v = b - a, c - d
    determinant = u[0] * (-v[1]) - u[1] * (-v[0])
    if abs(determinant) < 1e-12:
        return None
    ecart = c - b
    t = (ecart[0] * (-v[1]) - ecart[1] * (-v[0])) / determinant
    s = (u[0] * ecart[1] - u[1] * ecart[0]) / determinant
    if t < 0 or s < 0:
        return None
    return b + t * u


def _part_contrastee(points: np.ndarray, contraste_proche: np.ndarray) -> float:
    """Part du tour de l'enveloppe bordée d'un contraste supérieur à 12 (REQ-RED-002)."""
    hauteur, largeur = contraste_proche.shape
    echantillons = []
    for depart, arrivee in zip(points, np.roll(points, -1, axis=0), strict=True):
        pas = max(1, math.ceil(float(np.hypot(*(arrivee - depart)))))
        t = (np.arange(pas) + 0.5) / pas
        echantillons.append(depart + t[:, None] * (arrivee - depart))
    tour = np.concatenate(echantillons)
    x = np.clip(np.round(tour[:, 0]).astype(int), 0, largeur - 1)
    y = np.clip(np.round(tour[:, 1]).astype(int), 0, hauteur - 1)
    interieur = (
        (x >= _BORD_IMAGE)
        & (y >= _BORD_IMAGE)
        & (x <= largeur - 1 - _BORD_IMAGE)
        & (y <= hauteur - 1 - _BORD_IMAGE)
    )
    contraste = interieur & (contraste_proche[y, x] > _CONTRASTE_BORD)
    return float(contraste.mean())


def _cotes(cadre: np.ndarray) -> np.ndarray:
    return np.hypot(*(np.roll(cadre, -1, axis=0) - cadre).T)


def _proportion(cadre: np.ndarray) -> float:
    """min(1, rapport ÷ 0,6) des paires de côtés opposés (REQ-RED-002)."""
    cotes = _cotes(cadre)
    rapport = min(
        min(cotes[0], cotes[2]) / max(cotes[0], cotes[2]),
        min(cotes[1], cotes[3]) / max(cotes[1], cotes[3]),
    )
    return min(1.0, rapport / _PROPORTION_MIN)


def _angles(cadre: np.ndarray) -> float:
    """Racine de (1,15 − 1,1 × plus grand |cosinus| des angles), bornée à [0, 1] (REQ-RED-002)."""
    cosinus = []
    for i in range(4):
        avant, apres = cadre[i - 1] - cadre[i], cadre[(i + 1) % 4] - cadre[i]
        cosinus.append(abs(np.dot(avant, apres)) / (np.linalg.norm(avant) * np.linalg.norm(apres)))
    return math.sqrt(min(1.0, max(0.0, 1.15 - 1.1 * max(cosinus))))


def _ecart_centre(cadre: np.ndarray, largeur: int, hauteur: int) -> float:
    """Distance du centre du cadre au centre de l'image, en proportions (REQ-RED-002)."""
    centre = cadre.mean(axis=0)
    return math.hypot(centre[0] / largeur - 0.5, centre[1] / hauteur - 0.5)


def _ordonner(cadre: np.ndarray) -> np.ndarray:
    """Coins dans l'ordre haut gauche, haut droit, bas droit, bas gauche (REQ-RED-002)."""
    depart = int(np.argmin(cadre.sum(axis=1)))
    return np.roll(cadre, -depart, axis=0)


def _voisins(cadres: np.ndarray, distance: float) -> np.ndarray:
    """Nombre de cadres, lui compris, dont chaque coin est à moins de la distance (REQ-RED-002)."""
    ecarts = np.linalg.norm(cadres[:, None, :, :] - cadres[None, :, :, :], axis=3).max(axis=2)
    return (ecarts < distance).sum(axis=1).astype(np.float64)
