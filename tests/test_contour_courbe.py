"""Tests d'acceptation de la proposition d'un contour courbe (REQ-RED-006).

Images fabriquées (données fictives) : cylindre vu légèrement de dessus, objet portant du texte,
contour exact connu (``fabrique_courbe``). Les propositions sont calculées une fois par session,
dans des processus séparés ; chaque test ne lit que leur résumé.
"""

import os
import random
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import fabrique_courbe as fc
import numpy as np
import pytest

from building_blocks.redressement_photo import (
    CADRE_DEFAUT,
    CERTITUDE_DOUTE,
    MOTIF_FORMAT,
    MOTIF_ILLISIBLE,
    MOTIF_LOURDE,
    MOTIF_PARAMETRE,
    SEUIL_CONTOUR_DEFAUT,
    proposer_contour,
)

CAS = fc.cas_criteres()
TIRAGES = 100
SCENES = ["unie", "degrade", "bruit", "taches", "briques", "livres", "page", "etageres"]
PETITE = ("petite-450x800", (450, 800))


def _taches():
    taches = {nom: (parametres, None, None) for nom, (_, parametres) in CAS.items()}
    taches[PETITE[0]] = (CAS["claire-casier"][1], PETITE[1], None)
    for nom in SCENES:
        taches[f"scene-{nom}"] = (nom, None, None)
    for i in range(TIRAGES):
        taches[f"tirage-{i}"] = (fc.tirage(i)[1], None, None)
    for orientation in range(1, 9):
        taches[f"exif-{orientation}"] = (CAS["claire-mur"][1], None, orientation)
    return taches


@pytest.fixture(scope="session")
def resultats():
    """Propositions (seuil 0) de toutes les images fabriquées, calculées une seule fois."""
    taches = _taches()
    dossier = str(Path(fc.__file__).parent)
    os.environ["PYTHONPATH"] = os.pathsep.join(
        [dossier, *filter(None, [os.environ.get("PYTHONPATH")])]
    )
    processus = max(1, min(8, os.cpu_count() or 1))
    with ProcessPoolExecutor(processus, mp_context=get_context("spawn")) as groupe:
        resumes = groupe.map(fc.evaluer, taches.values(), chunksize=2)
        return dict(zip(taches, resumes, strict=True))


def _trouve(resume, seuil=SEUIL_CONTOUR_DEFAUT):
    return resume["certitude"] >= seuil


def _bon(resume, avec_bande=False):
    masques = resume["recouvrements"] if avec_bande else resume["recouvrements"][:1]
    return any(commun >= 0.90 and dedans >= 0.96 for commun, dedans in masques)


def _verdict(resume, seuil=SEUIL_CONTOUR_DEFAUT, avec_bande=False):
    if not _trouve(resume, seuil):
        return "non trouvé"
    return "bon" if _bon(resume, avec_bande) else "mauvais"


def _png(nom):
    rvb, _ = fc.image(**CAS[nom][1])
    return fc.encoder_png(rvb)


# --- Objets simples, cinq fonds --------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
def test_quinze_objets_sur_cinq_fonds(resultats):
    objets = ("claire", "claire-etroite", "doree")
    noms = [f"{objet}-{fond}" for objet in objets for fond in fc.FONDS]
    verdicts = {nom: _verdict(resultats[nom], 0.60) for nom in noms}
    print("15 objets :", {v: list(verdicts.values()).count(v) for v in set(verdicts.values())})
    assert sum(v == "bon" for v in verdicts.values()) >= 13, verdicts
    assert "mauvais" not in verdicts.values(), verdicts
    for nom in noms:
        if verdicts[nom] == "bon":
            trouvees, exactes = resultats[nom]["courbures"], resultats[nom]["exactes"]
            assert abs(trouvees[0] - exactes[0]) <= 0.05, (nom, trouvees, exactes)
            assert abs(trouvees[1] - exactes[1]) <= 0.05, (nom, trouvees, exactes)


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", ["roulis+6", "roulis-6", PETITE[0]])
def test_objet_penche_et_petite_photo(resultats, nom):
    assert _verdict(resultats[nom]) == "bon"


# --- Objets multiples ------------------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", ["autocollant-0", "autocollant-1", "autocollant-2"])
def test_petit_objet_au_dessus(resultats, nom):
    assert _verdict(resultats[nom]) == "bon"


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", ["bande-0", "bande-1", "bande-2"])
def test_bande_collee_dessous(resultats, nom):
    assert _verdict(resultats[nom], avec_bande=True) == "bon"


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", ["deux-egales-hb", "deux-cote"])
def test_deux_objets_de_meme_taille(resultats, nom):
    assert _verdict(resultats[nom]) == "non trouvé"


# --- Main, objet sombre, reflet --------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", ["doigts-derriere", "doigt-bord-g"])
def test_doigts_derriere_ou_sur_un_cote(resultats, nom):
    assert _verdict(resultats[nom]) == "bon"


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize(
    "nom", ["main-haut", "pouce-coin-bas", "main-moitie", "noire-sur-noir", "reflet"]
)
def test_main_objet_noir_reflet(resultats, nom):
    assert _verdict(resultats[nom]) in ("non trouvé", "bon")


# --- Sans objet ------------------------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("nom", [f"nue-{f}" for f in fc.FONDS] + [f"scene-{s}" for s in SCENES])
def test_sans_objet_non_trouve(resultats, nom):
    assert _verdict(resultats[nom]) == "non trouvé"


@pytest.mark.req("REQ-RED-006")
def test_non_trouve_cadre_par_defaut_courbures_nulles(resultats):
    rvb = fc.scenes_sans_objet()["briques"]
    contour = proposer_contour(fc.encoder_png(rvb))
    assert contour.reussi and not contour.trouve
    assert contour.coins == CADRE_DEFAUT
    assert (contour.courbure_haut, contour.courbure_bas) == (0.0, 0.0)
    assert contour.certitude == pytest.approx(resultats["scene-briques"]["certitude"])


# --- Tirages à graine fixe -------------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
def test_cent_tirages_a_graine_fixe(resultats):
    verdicts = []
    for i in range(TIRAGES):
        genre, _ = fc.tirage(i)
        verdicts.append(_verdict(resultats[f"tirage-{i}"], avec_bande=genre == "bande"))
    bilan = {v: verdicts.count(v) for v in ("bon", "mauvais", "non trouvé")}
    print("100 tirages :", bilan)
    assert bilan["mauvais"] <= 2, bilan
    assert bilan["bon"] >= 15, bilan


# --- Répétabilité, seuil, orientations, durée -------------------------------------------------


@pytest.mark.req("REQ-RED-006")
def test_memes_resultats_deux_appels_et_apres_tirages_aleatoires(resultats):
    contenu = _png("claire-mur")
    premier = proposer_contour(contenu, 0.0)
    random.seed(12345)
    np.random.seed(54321)
    [random.random() for _ in range(100)]  # noqa: S311 (tirages de l'application simulés)
    np.random.random(100)
    second = proposer_contour(contenu, 0.0)
    assert premier == second
    attendu = resultats["claire-mur"]
    assert premier.coins == attendu["coins"]
    assert (premier.courbure_haut, premier.courbure_bas) == attendu["courbures"]
    assert premier.certitude == attendu["certitude"]


@pytest.mark.req("REQ-RED-006")
def test_seuil_un_non_trouve_partout(resultats):
    assert all(r["certitude"] <= 1 for r in resultats.values())
    assert not any(_trouve(r, 1.0) for r in resultats.values())
    meilleur = max(resultats, key=lambda nom: resultats[nom]["certitude"])
    if meilleur in CAS:
        contour = proposer_contour(_png(meilleur), 1)
        assert not contour.trouve and contour.coins == CADRE_DEFAUT
        assert contour.certitude == pytest.approx(resultats[meilleur]["certitude"])


@pytest.mark.req("REQ-RED-006")
def test_huit_orientations_exif(resultats):
    droite = resultats["exif-1"]
    assert _bon(droite)
    for orientation in range(2, 9):
        tournee = resultats[f"exif-{orientation}"]
        for (x1, y1), (x2, y2) in zip(droite["coins"], tournee["coins"], strict=True):
            ecart = np.hypot((x1 - x2) * fc.LARGEUR, (y1 - y2) * fc.HAUTEUR)
            assert ecart < 0.01 * droite["diagonale"], orientation
        for c1, c2 in zip(droite["courbures"], tournee["courbures"], strict=True):
            assert abs(c1 - c2) <= 0.01, orientation


@pytest.mark.req("REQ-RED-006")
def test_duree_par_photo(resultats):
    contenu = _png("claire-casier")
    durees = []
    for _ in range(3):
        debut = time.perf_counter()
        proposer_contour(contenu)
        durees.append(time.perf_counter() - debut)
    paralleles = [r["duree"] for r in resultats.values()]
    print(
        f"durée médiane : {statistics.median(durees):.2f} s (seule), "
        f"{statistics.median(paralleles):.2f} s (en parallèle)"
    )
    assert max(durees) < 5


# --- Échecs et paramètres --------------------------------------------------------------------


@pytest.mark.req("REQ-RED-006")
def test_echecs_de_la_photo_recue():
    assert proposer_contour(b"").motif == MOTIF_ILLISIBLE
    assert proposer_contour(b"GIF89a" + bytes(40)).motif == MOTIF_FORMAT
    assert proposer_contour(b"\xff\xd8\xff" + bytes(25_000_000)).motif == MOTIF_LOURDE
    contenu = _png("claire-casier")
    assert proposer_contour(contenu[: len(contenu) // 2]).motif == MOTIF_ILLISIBLE
    for echec in (proposer_contour(b""), proposer_contour(None)):
        assert not echec.reussi and not echec.trouve
        assert echec.coins == CADRE_DEFAUT
        assert (echec.courbure_haut, echec.courbure_bas) == (0.0, 0.0)


@pytest.mark.req("REQ-RED-006")
@pytest.mark.parametrize("seuil", [-0.1, 1.5, float("nan"), "0,5", None])
def test_seuil_invalide(seuil):
    contour = proposer_contour(b"", seuil)
    assert not contour.reussi and contour.motif == MOTIF_PARAMETRE


@pytest.mark.req("REQ-RED-006")
def test_valeurs_par_defaut():
    assert SEUIL_CONTOUR_DEFAUT == 0.65
    assert CERTITUDE_DOUTE == 0.30


@pytest.mark.req("REQ-RED-006")
def test_doute_ramene_la_certitude(resultats):
    for nom in ("deux-egales-hb", "deux-cote", "nue-casier"):
        assert resultats[nom]["certitude"] <= CERTITUDE_DOUTE + 1e-9, nom


@pytest.mark.req("REQ-RED-006")
def test_trouve_au_seuil_fourni_par_l_application(resultats):
    certitude = resultats["claire-mur"]["certitude"]
    contenu = _png("claire-mur")
    assert proposer_contour(contenu, certitude).trouve
    assert not proposer_contour(contenu, min(1.0, certitude + 0.01)).trouve
