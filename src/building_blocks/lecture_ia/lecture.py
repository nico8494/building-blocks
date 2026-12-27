"""Lecture d'un document par un modèle de vision (REQ-LIA-002, REQ-LIA-003, REQ-LIA-004)."""

import base64
import contextlib
import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .configuration import Configuration
from .transport import ErreurHTTP, Transport, transport_urllib

TYPES_ACCEPTES = frozenset({"image/jpeg", "image/png", "image/webp", "application/pdf"})
MOTIF_ILLISIBLE = "Réponse du service d'IA absente ou illisible"


@dataclass(frozen=True)
class Document:
    """Document à lire : nom, type MIME, contenu binaire (REQ-LIA-002)."""

    nom: str
    type: str
    contenu: bytes


@dataclass(frozen=True)
class Resultat:
    """Résultat d'une lecture, jamais d'exception (REQ-LIA-003)."""

    reussi: bool
    valeur: Any
    motif: str | None
    duree_ms: int
    modele: str


class _Echec(Exception):
    """Échec interne porteur du motif (REQ-LIA-003)."""

    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif


def _requete(
    configuration: Configuration,
    consigne: str,
    donnees: Mapping[str, Any],
    documents: Sequence[Document],
) -> tuple[str, dict[str, str], bytes]:
    """Construit l'adresse, les en-têtes et le corps de la requête (REQ-LIA-002)."""
    contenu: list[dict[str, Any]] = [
        {"type": "text", "text": json.dumps(dict(donnees), ensure_ascii=False)}
    ]
    for document in documents:
        donnees_b64 = base64.b64encode(document.contenu).decode("ascii")
        contenu.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{document.type};base64,{donnees_b64}"},
            }
        )
    corps = {
        "model": configuration.modele,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": consigne},
            {"role": "user", "content": contenu},
        ],
    }
    url = configuration.url.rstrip("/") + "/chat/completions"
    entetes = {
        "Authorization": f"Bearer {configuration.cle}",
        "Content-Type": "application/json",
    }
    return url, entetes, json.dumps(corps, ensure_ascii=False).encode("utf-8")


def _reponse(corps: bytes) -> dict[str, Any]:
    """Lit `choices[0].message.content` comme un objet JSON (REQ-LIA-002, REQ-LIA-003)."""
    try:
        contenu = json.loads(corps)["choices"][0]["message"]["content"]
        reponse = json.loads(contenu)
    except (ValueError, KeyError, IndexError, TypeError) as erreur:
        raise _Echec(MOTIF_ILLISIBLE) from erreur
    if not isinstance(reponse, dict):
        raise _Echec(MOTIF_ILLISIBLE)
    return reponse


def _delai(delai: float) -> str:
    return str(int(delai)) if float(delai).is_integer() else str(delai)


def _lire(
    configuration: Configuration,
    consigne: str,
    donnees: Mapping[str, Any],
    documents: Sequence[Document],
    controle: Callable[[dict[str, Any]], Any] | None,
    transport: Transport,
) -> Any:
    """Vérifie les documents, appelle le service une fois et contrôle la réponse."""
    if not documents:
        raise _Echec("aucun document à lire")
    for document in documents:
        if document.type not in TYPES_ACCEPTES:
            raise _Echec(f"type de document non pris en charge : {document.type}")
    url, entetes, corps = _requete(configuration, consigne, donnees, documents)
    try:
        brut = transport(url, entetes, corps, configuration.delai)
    except ErreurHTTP as erreur:
        raise _Echec(f"Le service d'IA a répondu {erreur.code}") from None
    except TimeoutError:
        raise _Echec(f"délai de {_delai(configuration.delai)} s dépassé") from None
    if not brut:
        raise _Echec(MOTIF_ILLISIBLE)
    reponse = _reponse(brut)
    if controle is None:
        return reponse
    try:
        return controle(reponse)
    except ValueError as erreur:
        raise _Echec(f"réponse refusée : {erreur}") from None


def lire(
    configuration: Configuration,
    consigne: str,
    donnees: Mapping[str, Any],
    documents: Sequence[Document],
    *,
    controle: Callable[[dict[str, Any]], Any] | None = None,
    trace: Callable[..., Any] | None = None,
    usage: str = "",
    transport: Transport | None = None,
) -> Resultat:
    """Lit des documents avec le modèle de vision et rend un résultat contrôlé.

    REQ-LIA-002 (requête), REQ-LIA-003 (résultat sans exception, contrôle de l'application),
    REQ-LIA-004 (trace appelée une fois par lecture), REQ-LIA-005 (transport remplaçable).
    """
    debut = time.monotonic()
    valeur: Any = None
    motif: str | None = None
    try:
        valeur = _lire(
            configuration, consigne, donnees, documents, controle, transport or transport_urllib
        )
    except _Echec as echec:
        motif = echec.motif
    except Exception as erreur:  # noqa: BLE001 - une lecture ne fait jamais planter l'application
        motif = f"erreur du service ({type(erreur).__name__})"
    if motif is not None:
        valeur = None
        if configuration.cle:
            motif = motif.replace(configuration.cle, "***")
    resultat = Resultat(
        reussi=motif is None,
        valeur=valeur,
        motif=motif,
        duree_ms=max(0, int((time.monotonic() - debut) * 1000)),
        modele=configuration.modele,
    )
    if trace is not None:
        # Une erreur de la trace n'interrompt jamais la lecture (REQ-LIA-004).
        with contextlib.suppress(Exception):
            trace(
                usage=usage,
                modele=resultat.modele,
                duree_ms=resultat.duree_ms,
                reussi=resultat.reussi,
                motif=resultat.motif,
            )
    return resultat
