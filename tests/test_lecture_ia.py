"""Tests d'acceptation du building block lecture_ia (REQ-LIA-001 à REQ-LIA-005).

Aucun appel réseau : le transport est toujours simulé. Données fictives uniquement.
"""

import base64
import json
import socket

import pytest

from building_blocks.lecture_ia import (
    Configuration,
    Document,
    ErreurHTTP,
    TransportSimule,
    configuration_depuis_environnement,
    lire,
)

MODELE_DEFAUT = "mistral-small-3.2-24b-instruct-2506"
PNG = Document(nom="etiquette.png", type="image/png", contenu=b"\x89PNG")


def _config(**kwargs):
    return Configuration(cle=kwargs.pop("cle", "cle-fictive"), **kwargs)


# --- REQ-LIA-001 -------------------------------------------------------------------------


@pytest.mark.req("REQ-LIA-001")
def test_configuration_par_defaut_depuis_environnement():
    config = configuration_depuis_environnement({"CAVE_IA_CLE": "cle-fictive"}, "CAVE")
    assert config is not None
    assert config.url == "https://api.scaleway.ai/v1"
    assert config.modele == MODELE_DEFAUT
    assert config.delai == 30
    assert config.cle == "cle-fictive"


@pytest.mark.req("REQ-LIA-001")
def test_configuration_adresse_et_modele_depuis_environnement():
    env = {
        "CAVE_IA_CLE": "k",
        "CAVE_IA_URL": "https://exemple.test/v1",
        "CAVE_IA_MODELE": "modele-test",
    }
    config = configuration_depuis_environnement(env, "CAVE")
    assert config.url == "https://exemple.test/v1"
    assert config.modele == "modele-test"


@pytest.mark.req("REQ-LIA-001")
def test_configuration_adresse_et_modele_vides_valeurs_par_defaut():
    env = {"CAVE_IA_CLE": "k", "CAVE_IA_URL": "", "CAVE_IA_MODELE": ""}
    config = configuration_depuis_environnement(env, "CAVE")
    assert config.url == "https://api.scaleway.ai/v1"
    assert config.modele == MODELE_DEFAUT


@pytest.mark.req("REQ-LIA-001")
@pytest.mark.parametrize("env", [{}, {"CAVE_IA_CLE": ""}, {"AUTRE_IA_CLE": "k"}])
def test_configuration_sans_cle_aucune_configuration(env):
    assert configuration_depuis_environnement(env, "CAVE") is None


@pytest.mark.req("REQ-LIA-001")
def test_representation_sans_la_cle():
    config = _config()
    assert "cle-fictive" not in repr(config)
    assert "cle-fictive" not in str(config)


# --- REQ-LIA-002 -------------------------------------------------------------------------


@pytest.mark.req("REQ-LIA-002")
def test_requete_envoyee_au_modele():
    transport = TransportSimule(contenu={"domaine": "Exemple"})
    lire(_config(), "Lis l'étiquette.", {"langue": "fr"}, [PNG], transport=transport)
    assert len(transport.requetes) == 1
    requete = transport.requetes[0]
    assert requete.url == "https://api.scaleway.ai/v1/chat/completions"
    assert requete.entetes["Authorization"] == "Bearer cle-fictive"
    assert requete.delai == 30
    corps = json.loads(requete.corps)
    assert corps["model"] == MODELE_DEFAUT
    assert corps["temperature"] == 0
    assert corps["response_format"] == {"type": "json_object"}
    messages = corps["messages"]
    assert len(messages) == 2
    assert messages[0] == {"role": "system", "content": "Lis l'étiquette."}
    assert messages[1]["role"] == "user"
    contenu = messages[1]["content"]
    assert contenu[0] == {"type": "text", "text": '{"langue": "fr"}'}
    assert contenu[1] == {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,iVBORw=="},
    }


@pytest.mark.req("REQ-LIA-002")
def test_requete_plusieurs_documents_dans_l_ordre_et_non_ascii_conserve():
    pdf = Document(nom="b.pdf", type="application/pdf", contenu=b"%PDF")
    transport = TransportSimule(contenu={})
    lire(_config(), "c", {"région": "Côte"}, [pdf, PNG], transport=transport)
    contenu = json.loads(transport.requetes[0].corps)["messages"][1]["content"]
    assert contenu[0]["text"] == '{"région": "Côte"}'
    assert contenu[1]["image_url"]["url"] == "data:application/pdf;base64," + (
        base64.b64encode(b"%PDF").decode()
    )
    assert contenu[2]["image_url"]["url"] == "data:image/png;base64,iVBORw=="


@pytest.mark.req("REQ-LIA-002")
def test_barre_finale_de_l_adresse_ignoree():
    transport = TransportSimule(contenu={})
    lire(_config(url="https://exemple.test/v1/"), "c", {}, [PNG], transport=transport)
    assert transport.requetes[0].url == "https://exemple.test/v1/chat/completions"


@pytest.mark.req("REQ-LIA-002")
def test_type_non_pris_en_charge_sans_appel():
    transport = TransportSimule(contenu={})
    doc = Document(nom="a.txt", type="text/plain", contenu=b"x")
    resultat = lire(_config(), "c", {}, [doc], transport=transport)
    assert not resultat.reussi
    assert resultat.motif == "type de document non pris en charge : text/plain"
    assert transport.requetes == []


@pytest.mark.req("REQ-LIA-002")
def test_aucun_document_sans_appel():
    transport = TransportSimule(contenu={})
    resultat = lire(_config(), "c", {}, [], transport=transport)
    assert not resultat.reussi
    assert resultat.motif == "aucun document à lire"
    assert transport.requetes == []


@pytest.mark.req("REQ-LIA-002")
@pytest.mark.parametrize("type_", ["image/jpeg", "image/png", "image/webp", "application/pdf"])
def test_types_acceptes(type_):
    transport = TransportSimule(contenu={"a": 1})
    doc = Document(nom="d", type=type_, contenu=b"x")
    assert lire(_config(), "c", {}, [doc], transport=transport).reussi


# --- REQ-LIA-003 -------------------------------------------------------------------------


@pytest.mark.req("REQ-LIA-003")
def test_reussite_sans_controle():
    transport = TransportSimule(contenu={"millesime": 2019})
    resultat = lire(_config(), "c", {}, [PNG], transport=transport)
    assert resultat.reussi is True
    assert resultat.valeur == {"millesime": 2019}
    assert resultat.motif is None
    assert resultat.modele == MODELE_DEFAUT
    assert isinstance(resultat.duree_ms, int)
    assert resultat.duree_ms >= 0


@pytest.mark.req("REQ-LIA-003")
def test_controle_qui_refuse():
    def controle(reponse):
        raise ValueError("millésime hors plage")

    transport = TransportSimule(contenu={"millesime": 2019})
    resultat = lire(_config(), "c", {}, [PNG], controle=controle, transport=transport)
    assert resultat.reussi is False
    assert resultat.valeur is None
    assert resultat.motif == "réponse refusée : millésime hors plage"


@pytest.mark.req("REQ-LIA-003")
def test_controle_dont_le_retour_devient_la_valeur():
    transport = TransportSimule(contenu={"millesime": 2019})
    resultat = lire(
        _config(), "c", {}, [PNG], controle=lambda r: r["millesime"], transport=transport
    )
    assert resultat.reussi is True
    assert resultat.valeur == 2019


@pytest.mark.req("REQ-LIA-003")
def test_http_503():
    resultat = lire(_config(), "c", {}, [PNG], transport=TransportSimule(statut=503))
    assert resultat.reussi is False
    assert resultat.valeur is None
    assert resultat.motif == "Le service d'IA a répondu 503"


@pytest.mark.req("REQ-LIA-003")
def test_delai_depasse():
    transport = TransportSimule(delai_depasse=True)
    resultat = lire(_config(delai=30), "c", {}, [PNG], transport=transport)
    assert resultat.motif == "délai de 30 s dépassé"


@pytest.mark.req("REQ-LIA-003")
def test_delai_depasse_socket_timeout():
    def transport(url, entetes, corps, delai):
        raise TimeoutError("timed out")

    resultat = lire(_config(delai=30), "c", {}, [PNG], transport=transport)
    assert resultat.motif == "délai de 30 s dépassé"


@pytest.mark.req("REQ-LIA-003")
def test_contenu_non_json():
    resultat = lire(_config(), "c", {}, [PNG], transport=TransportSimule(contenu="pas du json"))
    assert resultat.reussi is False
    assert resultat.motif == "Réponse du service d'IA absente ou illisible"


@pytest.mark.req("REQ-LIA-003")
@pytest.mark.parametrize(
    "corps",
    [
        b"",
        b"pas du json",
        b"{}",
        b'{"choices": []}',
        b'{"choices": [{"message": {"content": null}}]}',
        json.dumps({"choices": [{"message": {"content": "[1, 2]"}}]}).encode(),
    ],
)
def test_reponse_absente_ou_illisible(corps):
    resultat = lire(_config(), "c", {}, [PNG], transport=lambda u, e, c, d: corps)
    assert resultat.motif == "Réponse du service d'IA absente ou illisible"


@pytest.mark.req("REQ-LIA-003")
def test_erreur_quelconque():
    resultat = lire(
        _config(), "c", {}, [PNG], transport=TransportSimule(erreur=RuntimeError("boom"))
    )
    assert resultat.reussi is False
    assert resultat.motif == "erreur du service (RuntimeError)"


@pytest.mark.req("REQ-LIA-003")
def test_controle_qui_leve_autre_erreur_ne_fait_pas_planter():
    def controle(reponse):
        raise KeyError("x")

    transport = TransportSimule(contenu={"a": 1})
    resultat = lire(_config(), "c", {}, [PNG], controle=controle, transport=transport)
    assert resultat.reussi is False
    assert resultat.valeur is None


@pytest.mark.req("REQ-LIA-003")
def test_motif_sans_la_cle_meme_si_le_service_la_renvoie():
    def transport(url, entetes, corps, delai):
        raise ErreurHTTP(401, b'{"error": "cle invalide : cle-fictive"}')

    resultat = lire(_config(cle="cle-fictive"), "c", {}, [PNG], transport=transport)
    assert resultat.motif == "Le service d'IA a répondu 401"
    assert "cle-fictive" not in resultat.motif
    assert "cle-fictive" not in repr(resultat)


@pytest.mark.req("REQ-LIA-003")
def test_motif_de_controle_sans_la_cle():
    def controle(reponse):
        raise ValueError("contient cle-fictive")

    transport = TransportSimule(contenu={"a": 1})
    resultat = lire(
        _config(cle="cle-fictive"), "c", {}, [PNG], controle=controle, transport=transport
    )
    assert "cle-fictive" not in resultat.motif


# --- REQ-LIA-004 -------------------------------------------------------------------------


class _Trace:
    def __init__(self, erreur=None):
        self.appels = []
        self.erreur = erreur

    def __call__(self, **kwargs):
        self.appels.append(kwargs)
        if self.erreur:
            raise self.erreur


@pytest.mark.req("REQ-LIA-004")
def test_trace_lecture_reussie():
    trace = _Trace()
    transport = TransportSimule(contenu={"millesime": 2019})
    lire(
        _config(),
        "Lis.",
        {"langue": "fr"},
        [PNG],
        trace=trace,
        usage="étiquette",
        transport=transport,
    )
    assert len(trace.appels) == 1
    appel = trace.appels[0]
    assert appel["usage"] == "étiquette"
    assert appel["reussi"] is True
    assert appel["motif"] is None
    assert appel["modele"] == MODELE_DEFAUT
    assert isinstance(appel["duree_ms"], int)
    assert appel["duree_ms"] >= 0
    texte = repr(appel)
    assert "millesime" not in texte
    assert "2019" not in texte
    assert "\\x89PNG" not in texte
    assert "iVBORw" not in texte
    assert "Lis." not in texte
    assert "langue" not in texte
    assert "cle-fictive" not in texte
    assert set(appel) == {"usage", "modele", "duree_ms", "reussi", "motif"}


@pytest.mark.req("REQ-LIA-004")
def test_trace_lecture_en_echec():
    trace = _Trace()
    lire(_config(), "c", {}, [PNG], trace=trace, transport=TransportSimule(statut=503))
    assert len(trace.appels) == 1
    assert trace.appels[0]["reussi"] is False
    assert trace.appels[0]["motif"] == "Le service d'IA a répondu 503"


@pytest.mark.req("REQ-LIA-004")
def test_trace_echec_sans_appel_au_service():
    trace = _Trace()
    doc = Document(nom="a.txt", type="text/plain", contenu=b"x")
    lire(_config(), "c", {}, [doc], trace=trace, transport=TransportSimule(contenu={}))
    assert len(trace.appels) == 1
    assert trace.appels[0]["reussi"] is False


@pytest.mark.req("REQ-LIA-004")
def test_trace_qui_plante_n_interrompt_pas_la_lecture():
    trace = _Trace(erreur=RuntimeError("base indisponible"))
    transport = TransportSimule(contenu={"millesime": 2019})
    resultat = lire(_config(), "c", {}, [PNG], trace=trace, transport=transport)
    assert len(trace.appels) == 1
    assert resultat.reussi is True
    assert resultat.valeur == {"millesime": 2019}


# --- REQ-LIA-005 -------------------------------------------------------------------------


@pytest.mark.req("REQ-LIA-005")
def test_simulateur_contenu():
    transport = TransportSimule(contenu={"domaine": "Exemple"})
    resultat = lire(_config(), "c", {}, [PNG], transport=transport)
    assert resultat.reussi
    assert resultat.valeur == {"domaine": "Exemple"}
    assert len(transport.requetes) == 1
    assert transport.requetes[0].url.endswith("/chat/completions")


@pytest.mark.req("REQ-LIA-005")
@pytest.mark.parametrize(
    ("transport", "motif"),
    [
        (TransportSimule(statut=503), "Le service d'IA a répondu 503"),
        (TransportSimule(delai_depasse=True), "délai de 30 s dépassé"),
        (TransportSimule(erreur=RuntimeError()), "erreur du service (RuntimeError)"),
    ],
)
def test_simulateur_erreurs(transport, motif):
    resultat = lire(_config(), "c", {}, [PNG], transport=transport)
    assert resultat.motif == motif
    assert len(transport.requetes) == 1


@pytest.mark.req("REQ-LIA-005")
def test_aucun_acces_reseau(monkeypatch):
    def interdit(*args, **kwargs):
        raise AssertionError("accès réseau interdit dans les tests")

    monkeypatch.setattr(socket, "create_connection", interdit)
    monkeypatch.setattr(socket.socket, "connect", interdit)
    transport = TransportSimule(contenu={"a": 1})
    assert lire(_config(), "c", {}, [PNG], transport=transport).reussi


@pytest.mark.req("REQ-LIA-005")
def test_transport_par_defaut_traduit_les_erreurs(monkeypatch):
    """Le transport par défaut (urllib) est vérifié sans réseau, urlopen simulé."""
    import io
    import urllib.error

    from building_blocks.lecture_ia import transport as module_transport

    def urlopen_http(requete, timeout):
        raise urllib.error.HTTPError(requete.full_url, 503, "x", {}, io.BytesIO(b""))

    monkeypatch.setattr(module_transport.urllib.request, "urlopen", urlopen_http)
    resultat = lire(_config(), "c", {}, [PNG])
    assert resultat.motif == "Le service d'IA a répondu 503"

    def urlopen_delai(requete, timeout):
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(module_transport.urllib.request, "urlopen", urlopen_delai)
    assert lire(_config(), "c", {}, [PNG]).motif == "délai de 30 s dépassé"

    recu = {}

    class _Reponse(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen_ok(requete, timeout):
        recu["url"] = requete.full_url
        recu["methode"] = requete.get_method()
        recu["timeout"] = timeout
        corps = {"choices": [{"message": {"content": '{"a": 1}'}}]}
        return _Reponse(json.dumps(corps).encode())

    monkeypatch.setattr(module_transport.urllib.request, "urlopen", urlopen_ok)
    resultat = lire(_config(), "c", {}, [PNG])
    assert resultat.valeur == {"a": 1}
    assert recu == {
        "url": "https://api.scaleway.ai/v1/chat/completions",
        "methode": "POST",
        "timeout": 30,
    }
