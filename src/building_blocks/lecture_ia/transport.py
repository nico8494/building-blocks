"""Transport HTTP remplaçable et simulateur pour les tests (REQ-LIA-005)."""

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

Transport = Callable[[str, Mapping[str, str], bytes, float], bytes]
"""Reçoit l'adresse complète, les en-têtes, le corps et le délai ; rend le corps de la réponse
ou lève `ErreurHTTP`, `TimeoutError` ou toute autre erreur (REQ-LIA-005)."""


class ErreurHTTP(Exception):
    """Réponse HTTP d'erreur du service (REQ-LIA-003, REQ-LIA-005)."""

    def __init__(self, code: int, corps: bytes = b"") -> None:
        super().__init__(f"HTTP {code}")
        self.code = code
        self.corps = corps


def transport_urllib(url: str, entetes: Mapping[str, str], corps: bytes, delai: float) -> bytes:
    """Transport par défaut : client HTTP de la bibliothèque standard (REQ-LIA-005)."""
    requete = urllib.request.Request(url, data=corps, headers=dict(entetes), method="POST")  # noqa: S310
    try:
        with urllib.request.urlopen(requete, timeout=delai) as reponse:  # noqa: S310
            return reponse.read()
    except urllib.error.HTTPError as erreur:
        raise ErreurHTTP(erreur.code) from None
    except urllib.error.URLError as erreur:
        if isinstance(erreur.reason, TimeoutError):
            raise TimeoutError from None
        raise


@dataclass(frozen=True)
class RequeteRecue:
    """Requête gardée par le simulateur (REQ-LIA-005)."""

    url: str
    entetes: Mapping[str, str] = field(repr=False)
    corps: bytes = field(repr=False)
    delai: float


class TransportSimule:
    """Simulateur de transport pour les tests, sans réseau (REQ-LIA-005).

    - `contenu` : objet JSON (ou texte brut) renvoyé comme `choices[0].message.content` ;
    - `statut` : simule une réponse HTTP d'erreur de ce code ;
    - `delai_depasse` : simule un délai dépassé ;
    - `erreur` : exception quelconque levée.
    Les requêtes reçues sont gardées dans `requetes`.
    """

    def __init__(
        self,
        contenu: Any = None,
        *,
        statut: int | None = None,
        delai_depasse: bool = False,
        erreur: BaseException | None = None,
    ) -> None:
        self.contenu = contenu
        self.statut = statut
        self.delai_depasse = delai_depasse
        self.erreur = erreur
        self.requetes: list[RequeteRecue] = []

    def __call__(self, url: str, entetes: Mapping[str, str], corps: bytes, delai: float) -> bytes:
        """Simule un appel au service (REQ-LIA-005)."""
        self.requetes.append(RequeteRecue(url, dict(entetes), corps, delai))
        if self.erreur is not None:
            raise self.erreur
        if self.delai_depasse:
            raise TimeoutError
        if self.statut is not None:
            raise ErreurHTTP(self.statut)
        contenu = (
            self.contenu
            if isinstance(self.contenu, str)
            else json.dumps(self.contenu, ensure_ascii=False)
        )
        reponse = {"choices": [{"message": {"role": "assistant", "content": contenu}}]}
        return json.dumps(reponse, ensure_ascii=False).encode("utf-8")
