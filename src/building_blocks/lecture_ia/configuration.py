"""Configuration du service de lecture par IA (REQ-LIA-001)."""

from collections.abc import Mapping
from dataclasses import dataclass, field

URL_DEFAUT = "https://api.scaleway.ai/v1"
MODELE_DEFAUT = "mistral-small-3.2-24b-instruct-2506"
DELAI_DEFAUT = 30


@dataclass(frozen=True)
class Configuration:
    """Adresse, modèle, clé et délai du service d'IA (REQ-LIA-001).

    La clé est un secret : elle n'apparaît pas dans la représentation textuelle.
    """

    cle: str = field(repr=False)
    url: str = URL_DEFAUT
    modele: str = MODELE_DEFAUT
    delai: float = DELAI_DEFAUT


def configuration_depuis_environnement(
    environnement: Mapping[str, str], prefixe: str
) -> Configuration | None:
    """Lit `<PRÉFIXE>_IA_CLE`, `_IA_URL`, `_IA_MODELE` (REQ-LIA-001).

    Clé absente ou vide : aucune configuration (None). Adresse ou modèle absents ou vides :
    valeur par défaut.
    """
    cle = environnement.get(f"{prefixe}_IA_CLE") or ""
    if not cle:
        return None
    return Configuration(
        cle=cle,
        url=environnement.get(f"{prefixe}_IA_URL") or URL_DEFAUT,
        modele=environnement.get(f"{prefixe}_IA_MODELE") or MODELE_DEFAUT,
    )
