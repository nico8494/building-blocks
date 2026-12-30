"""Redressement d'une photo (REQ-RED-*).

Propose les 4 coins d'un cadre contenant un objet à quatre côtés, puis rend l'image redressée
et recadrée selon 4 coins, avec une vignette, en WebP. Traitement local, sans IA ni réseau ;
ne lève jamais d'erreur : un résultat ou un motif d'échec explicite. Extra
``redressement-photo`` (numpy, OpenCV, Pillow).
"""

from .photo import (
    MOTIF_CADRE,
    MOTIF_FORMAT,
    MOTIF_GRANDE,
    MOTIF_ILLISIBLE,
    MOTIF_LOURDE,
    MOTIF_PARAMETRE,
    PIXELS_MAX,
    POIDS_MAX,
)
from .proposition import CADRE_DEFAUT, SEUIL_DEFAUT, Coins, Proposition, proposer_coins
from .redressement import (
    PLUS_GRAND_COTE_DEFAUT,
    PLUS_GRAND_COTE_VIGNETTE_DEFAUT,
    POIDS_VISE_DEFAUT,
    QUALITE_VIGNETTE,
    Redressement,
    redresser,
)

__all__ = [
    "CADRE_DEFAUT",
    "MOTIF_CADRE",
    "MOTIF_FORMAT",
    "MOTIF_GRANDE",
    "MOTIF_ILLISIBLE",
    "MOTIF_LOURDE",
    "MOTIF_PARAMETRE",
    "PIXELS_MAX",
    "PLUS_GRAND_COTE_DEFAUT",
    "PLUS_GRAND_COTE_VIGNETTE_DEFAUT",
    "POIDS_MAX",
    "POIDS_VISE_DEFAUT",
    "QUALITE_VIGNETTE",
    "SEUIL_DEFAUT",
    "Coins",
    "Proposition",
    "Redressement",
    "proposer_coins",
    "redresser",
]
