"""Rendu net : lumière égalisée et texte renforcé, sans toucher à la teinte (REQ-RED-008)."""

import cv2
import numpy as np

_CENTILE_REFERENCE = 70
_REFERENCE_SOMBRE = 140
_DOSE_CLAIR, _DOSE_SOMBRE = 0.85, 0.45
_FACTEUR_MIN, _FACTEUR_MAX = 0.75, 1.9
_ECLAIRCI, _CLARTE_MAX = 1.08, 235
_PART_NOIR, _NOIR_MAX = 0.6, 0.2
_ACCENT = 0.4


def rendre_net(rvb: np.ndarray) -> np.ndarray:
    """Égalise la clarté du papier et renforce le texte ; teinte inchangée (REQ-RED-008)."""
    lab = cv2.cvtColor(rvb, cv2.COLOR_RGB2LAB)
    clarte = lab[..., 0].astype(np.float32)
    fond = _fond(rvb)
    reference = float(np.percentile(fond, _CENTILE_REFERENCE))
    if reference > _REFERENCE_SOMBRE:
        dose = _DOSE_CLAIR
        cible = max(reference, min(_CLARTE_MAX, reference * _ECLAIRCI))
    else:
        dose, cible = _DOSE_SOMBRE, reference
    facteur = np.clip(cible / np.maximum(fond, 1), _FACTEUR_MIN, _FACTEUR_MAX)
    clarte *= 1 + dose * (facteur - 1)
    noir = min(_PART_NOIR * float(np.percentile(clarte, 1)), _NOIR_MAX * cible)
    clarte = (clarte - noir) * (cible / max(cible - noir, 1))
    flou = cv2.GaussianBlur(clarte, (0, 0), 1.1)
    lab[..., 0] = np.clip(clarte + _ACCENT * (clarte - flou), 0, 255).round().astype(np.uint8)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)


def _fond(rvb: np.ndarray) -> np.ndarray:
    """Clarté du papier seul : dessin effacé, puis lissage (REQ-RED-008)."""
    hauteur, largeur = rvb.shape[:2]
    reduite = cv2.resize(
        rvb, (max(1, largeur // 4), max(1, hauteur // 4)), interpolation=cv2.INTER_AREA
    )
    noyau = max(5, int(max(reduite.shape[:2]) * 0.07) | 1)
    # Dessin plus clair que le papier (papier sombre) : on efface les clairs, sinon les foncés.
    clartes = cv2.cvtColor(reduite, cv2.COLOR_RGB2LAB)[..., 0]
    mediane = float(np.median(clartes))
    clair = mediane <= _REFERENCE_SOMBRE and float(clartes.mean()) > mediane
    effacer = cv2.MORPH_OPEN if clair else cv2.MORPH_CLOSE
    fond = cv2.morphologyEx(reduite, effacer, np.ones((noyau, noyau), np.uint8))
    fond = cv2.GaussianBlur(fond, (0, 0), noyau * 0.8)
    clarte = cv2.cvtColor(fond, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    return cv2.resize(clarte, (largeur, hauteur), interpolation=cv2.INTER_LINEAR)
