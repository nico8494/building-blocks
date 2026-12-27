"""Lecture de documents par IA (REQ-LIA-*).

Envoie des documents et une consigne fournie par l'application à un modèle de vision et rend
un résultat qui ne lève jamais d'erreur. Bibliothèque standard seulement.
"""

from .configuration import (
    DELAI_DEFAUT,
    MODELE_DEFAUT,
    URL_DEFAUT,
    Configuration,
    configuration_depuis_environnement,
)
from .lecture import TYPES_ACCEPTES, Document, Resultat, lire
from .transport import ErreurHTTP, RequeteRecue, Transport, TransportSimule, transport_urllib

__all__ = [
    "DELAI_DEFAUT",
    "MODELE_DEFAUT",
    "TYPES_ACCEPTES",
    "URL_DEFAUT",
    "Configuration",
    "Document",
    "ErreurHTTP",
    "RequeteRecue",
    "Resultat",
    "Transport",
    "TransportSimule",
    "configuration_depuis_environnement",
    "lire",
    "transport_urllib",
]
