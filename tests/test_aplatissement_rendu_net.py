"""Tests d'acceptation : aplatissement (REQ-RED-007) et rendu net (REQ-RED-008).

Toutes les images sont fabriquées par les tests (données fictives) ; aucun réseau.
"""

import builtins
import io
import math
import os
import socket
import subprocess
import sys
import textwrap

import cv2
import fabrique_courbe as fc
import numpy as np
import pytest
from PIL import Image

from building_blocks.redressement_photo import (
    MOTIF_CADRE,
    MOTIF_PARAMETRE,
    proposer_contour,
    redresser,
)
from building_blocks.redressement_photo.photo import decoder, ouvrir, vers_brut
from building_blocks.redressement_photo.rendu_net import rendre_net

COINS = [(0.2, 0.2), (0.78, 0.17), (0.8, 0.8), (0.24, 0.83)]
CREME, DORE, SOMBRE = (238, 230, 205), (176, 136, 80), (40, 38, 44)
BRUN = (60, 30, 25)


def _decoder(contenu):
    with Image.open(io.BytesIO(contenu)) as image:
        return np.asarray(image.convert("RGB"))


def _jpeg(pixels):
    tampon = io.BytesIO()
    Image.fromarray(pixels).save(tampon, "JPEG", quality=85)
    return tampon.getvalue()


@pytest.fixture(scope="module")
def scene():
    return fc.encoder_png(fc.image(seed=1)[0])


# --- REQ-RED-007 ---


def _version_precedente(photo, coins, cote=1_000, poids=100_000, cote_vignette=300):
    """Copie figée du rendu d'avant REQ-RED-007 et 008 : référence du critère « à l'octet près ».

    Une empreinte enregistrée dépendrait des versions d'OpenCV et de Pillow ; cette copie, non.
    """
    source = ouvrir(photo)
    proportions = np.array(coins, dtype=np.float64)
    points = proportions * (source.largeur, source.hauteur)
    cotes = np.hypot(*(np.roll(points, -1, axis=0) - points).T)
    largeur, hauteur = (cotes[0] + cotes[2]) / 2, (cotes[3] + cotes[1]) / 2

    def taille(a, b, maximum):
        facteur = min(1.0, maximum / max(a, b))
        return max(1, round(a * facteur)), max(1, round(b * facteur))

    def webp(pixels, qualite):
        tampon = io.BytesIO()
        Image.fromarray(np.ascontiguousarray(pixels), "RGB").save(tampon, "WEBP", quality=qualite)
        return tampon.getvalue()

    finale = taille(largeur, hauteur, cote)
    pixels = decoder(source, min(1.0, cote / max(largeur, hauteur)))
    haut_decode, large_decode = pixels.shape[:2]
    echelle = large_decode / source.largeur_brute
    bruts = np.array([vers_brut(u, v, source.orientation) for u, v in proportions])
    bruts = bruts * (large_decode, haut_decode)
    travail = (
        max(finale[0], round(largeur * echelle)),
        max(finale[1], round(hauteur * echelle)),
    )
    rectangle = np.float32([[0, 0], [travail[0], 0], travail, [0, travail[1]]])
    continue_ = cv2.getPerspectiveTransform(rectangle, bruts.astype(np.float32)).astype(np.float64)
    vers_continu = np.array([[1, 0, 0.5], [0, 1, 0.5], [0, 0, 1]])
    vers_pixel = np.array([[1, 0, -0.5], [0, 1, -0.5], [0, 0, 1]])
    image = cv2.warpPerspective(
        pixels,
        vers_pixel @ continue_ @ vers_continu,
        travail,
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    if travail != finale:
        image = cv2.resize(image, finale, interpolation=cv2.INTER_AREA)
    for qualite in range(90, 69, -2):
        donnees = webp(image, qualite)
        if len(donnees) <= poids:
            break
    petite = taille(*finale, cote_vignette)
    vignette = image
    if petite != finale:
        vignette = cv2.resize(image, petite, interpolation=cv2.INTER_AREA)
    return donnees, webp(vignette, 75)


@pytest.mark.req("REQ-RED-007")
@pytest.mark.req("REQ-RED-008")
@pytest.mark.parametrize(
    "coins",
    [
        COINS,
        [(200 / 1200, 0.15), (1000 / 1200, 0.22), (950 / 1200, 0.85), (150 / 1200, 0.8)],
        [(0, 0), (1, 0), (1, 1), (0, 1)],
        [(1, 0), (1, 1), (0, 1), (0, 0)],
    ],
)
@pytest.mark.parametrize("orientation", [1, 6])
def test_sans_courbure_ni_rendu_net_identique_a_la_version_precedente(coins, orientation):
    exif = Image.Exif()
    exif[0x0112] = orientation
    photo = fc.encoder_png(fc.image(seed=1)[0], exif=exif)
    image, vignette = _version_precedente(photo, coins)
    for options in ({}, {"courbures": (0, 0)}, {"courbures": (0.0, -0.0)}, {"rendu_net": False}):
        resultat = redresser(photo, coins, **options)
        assert resultat.image == image and resultat.vignette == vignette, options


@pytest.mark.req("REQ-RED-007")
@pytest.mark.parametrize("angle", [48, 75, 90])
def test_bords_haut_et_bas_droits(angle):
    rvb, masques = fc.image(seed=2, angle=angle, genre="mur")
    contour = proposer_contour(fc.encoder_png(rvb), 0.60)
    assert contour.trouve
    masque = np.repeat(masques[0].astype(np.uint8)[..., None] * 255, 3, axis=2)
    resultat = redresser(
        fc.encoder_png(masque),
        contour.coins,
        courbures=(contour.courbure_haut, contour.courbure_bas),
    )
    image = _decoder(resultat.image)[..., 0] > 127
    hauteur, largeur = image.shape
    centre = image[:, int(largeur * 0.1) : int(largeur * 0.9)]
    haut, bas = centre.argmax(0), centre[::-1].argmax(0)
    print(angle, np.ptp(haut) / hauteur, np.ptp(bas) / hauteur)
    assert np.ptp(haut) <= 0.02 * hauteur and np.ptp(bas) <= 0.02 * hauteur


def _mire(angle=66, rayon=350, fleche=0.12):
    """10 colonnes égales sur un cylindre ; rend image, coins et courbures exactes."""
    largeur, hauteur = 900, 1200
    x = np.arange(largeur) + 0.5 - largeur / 2
    theta = np.degrees(np.arcsin(np.clip(x / rayon, -1, 1)))
    colonne = np.floor((theta + angle) / (2 * angle) * 10).astype(int)
    demi = rayon * math.sin(math.radians(angle))
    bombe = fleche * 2 * demi * (1 - np.clip(x / demi, -1, 1) ** 2)
    y = np.arange(hauteur)[:, None] - bombe[None]
    dans = (np.abs(x) < demi) & (y > 300) & (y < 850)
    image = np.full((hauteur, largeur, 3), 128, np.uint8)
    image[dans] = np.where(np.broadcast_to(colonne, dans.shape)[dans][:, None] % 2, 250, 5)
    g, d = (largeur / 2 - demi) / largeur, (largeur / 2 + demi) / largeur
    coins = [(g, 0.25), (d, 0.25), (d, 850 / hauteur), (g, 850 / hauteur)]
    return fc.encoder_png(image), coins, (fleche, fleche)


def _largeurs(resultat):
    image = _decoder(resultat.image)[..., 0].astype(int)
    ligne = image[image.shape[0] // 2] > 127
    limites = np.r_[0, np.flatnonzero(np.diff(ligne)) + 1, len(ligne)]
    return np.diff(limites)


@pytest.mark.req("REQ-RED-007")
def test_mire_de_dix_colonnes():
    photo, coins, courbures = _mire()
    egales = _largeurs(redresser(photo, coins, courbures=courbures))
    print("avec", egales)
    assert len(egales) == 10
    assert np.abs(egales / egales.mean() - 1).max() <= 0.10
    serrees = _largeurs(redresser(photo, coins))
    print("sans", serrees)
    assert max(serrees[0], serrees[-1]) <= 0.7 * min(serrees[4], serrees[5])


@pytest.mark.req("REQ-RED-007")
def test_dimensions_et_largeur_corrigee():
    photo, coins, courbures = _mire()
    plat, courbe = redresser(photo, coins), redresser(photo, coins, courbures=courbures)
    assert courbe.largeur == pytest.approx(plat.largeur * 1.15 / math.sin(1.15), abs=2)
    assert courbe.hauteur == plat.hauteur == 550
    demi = redresser(photo, coins, courbures=(0.04, 0.02))
    assert demi.largeur == pytest.approx(plat.largeur * 0.575 / math.sin(0.575), abs=2)


@pytest.mark.req("REQ-RED-007")
@pytest.mark.parametrize(
    "courbures",
    [
        (0.1, 0.1, 0.1),
        (0.1,),
        ("a", 0.1),
        "ab",
        0.1,
        (float("inf"), 0),
        (0, float("nan")),
        (0.6, 0.1),
        (0.1, -0.6),
        (None, 0),
    ],
)
def test_courbure_invalide(scene, courbures):
    resultat = redresser(scene, COINS, courbures=courbures)
    assert not resultat.reussi and resultat.motif == MOTIF_CADRE


@pytest.mark.req("REQ-RED-007")
def test_bords_qui_se_touchent(scene):
    etroit = [(0.1, 0.4), (0.9, 0.4), (0.9, 0.5), (0.1, 0.5)]
    resultat = redresser(scene, etroit, courbures=(0.3, 0.0))
    assert not resultat.reussi and resultat.motif == MOTIF_CADRE
    assert redresser(scene, etroit, courbures=(0.05, 0.05)).reussi


@pytest.mark.req("REQ-RED-007")
def test_coin_deplace_et_point_hors_de_la_photo(scene):
    contour = proposer_contour(scene)
    courbures = (contour.courbure_haut, contour.courbure_bas)
    coins = [list(c) for c in contour.coins]
    coins[0][0] += 0.02
    assert redresser(scene, coins, courbures=courbures).reussi
    bas = [(0.1, 0.5), (0.9, 0.5), (0.9, 1), (0.1, 1)]
    assert redresser(scene, bas, courbures=(0.1, 0.2)).reussi


@pytest.mark.req("REQ-RED-007")
@pytest.mark.parametrize("orientation", range(2, 9))
def test_orientations_exif(orientation):
    rvb = fc.image(seed=1)[0]
    courbures = (0.1, 0.16)
    droite = _decoder(redresser(fc.encoder_png(rvb), COINS, courbures=courbures).image)
    exif = Image.Exif()
    exif[0x0112] = orientation
    tournee = fc.encoder_png(fc._tourner(rvb, orientation), exif=exif)
    autre = _decoder(redresser(tournee, COINS, courbures=courbures).image)
    assert autre.shape == droite.shape
    assert np.abs(autre.astype(int) - droite.astype(int)).mean() < 3


# --- REQ-RED-008 ---


def _papier(couleur, encre=None, ombre=0.0):
    image = np.empty((800, 600, 3), np.float32)
    image[:] = couleur
    dessin = np.zeros((800, 600), bool)
    if encre:
        calque = np.zeros((800, 600), np.uint8)
        for ligne in range(9):
            cv2.putText(calque, "Texte fictif", (60, 90 + ligne * 80), 2, 1.9, 255, 3)
        image[calque > 127] = encre
        dessin = cv2.dilate(calque, np.ones((9, 9), np.uint8)) > 0
    pente = np.clip((np.arange(600) - 250) / 100, 0, 1)
    image *= (1 - ombre * pente)[None, :, None]
    return image.round().astype(np.uint8), dessin


def _lab(image, zone):
    return np.median(cv2.cvtColor(image, cv2.COLOR_RGB2LAB)[zone].astype(float), axis=0)


@pytest.mark.req("REQ-RED-008")
def test_option_desactivee_identique_et_vignette_concernee(scene):
    avant = redresser(scene, COINS)
    assert redresser(scene, COINS, rendu_net=False) == avant
    net = redresser(scene, COINS, rendu_net=True)
    assert net.reussi and net.image != avant.image and net.vignette != avant.vignette
    assert redresser(scene, COINS, rendu_net=True) == net
    for invalide in (1, "oui", None):
        assert redresser(scene, COINS, rendu_net=invalide).motif == MOTIF_PARAMETRE


@pytest.mark.req("REQ-RED-008")
@pytest.mark.parametrize(
    ("couleur", "encre"), [(CREME, BRUN), (DORE, (50, 35, 50)), (SOMBRE, (190, 165, 90))]
)
def test_teinte_du_papier_inchangee(couleur, encre):
    image, dessin = _papier(couleur, encre)
    net = rendre_net(image)
    avant, apres = _lab(image, ~dessin), _lab(net, ~dessin)
    print(couleur, avant, apres)
    assert np.abs(apres[1:] - avant[1:]).max() <= 2
    if couleur == CREME:
        assert apres[0] <= 240
        assert (net.min(axis=2) >= 250).mean() < 0.01
    if couleur == SOMBRE:
        assert abs(apres[0] - avant[0]) <= 5


@pytest.mark.req("REQ-RED-008")
def test_ombre_attenuee_et_texte_renforce():
    image, dessin = _papier(CREME, BRUN, ombre=0.3)
    net = rendre_net(image)
    gauche, droite = ~dessin.copy(), ~dessin.copy()
    gauche[:, 200:], droite[:, :400] = False, False
    avant = _lab(image, gauche)[0] - _lab(image, droite)[0]
    apres = _lab(net, gauche)[0] - _lab(net, droite)[0]
    print("ombre", avant, apres)
    assert apres <= 0.4 * avant
    image, dessin = _papier(CREME, BRUN)
    encre = (image == BRUN).all(axis=2)
    net = rendre_net(image)
    contraste = [_lab(i, ~dessin)[0] - _lab(i, encre)[0] for i in (image, net)]
    print("contraste", contraste)
    assert contraste[1] >= contraste[0]


# --- REQ-RED-005 avec les nouvelles fonctions ---


@pytest.mark.req("REQ-RED-008")
def test_sans_reseau_ni_ecriture(monkeypatch, scene):
    def interdit(*args, **kwargs):
        raise AssertionError("accès interdit")

    vrai = builtins.open

    def lecture(fichier, mode="r", *args, **kwargs):
        if set(mode) & set("wax+"):
            interdit()
        return vrai(fichier, mode, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", interdit)
    monkeypatch.setattr(builtins, "open", lecture)
    monkeypatch.setattr(os, "mkdir", interdit)
    contour = proposer_contour(scene)
    courbures = (contour.courbure_haut, contour.courbure_bas)
    assert redresser(scene, contour.coins, courbures=courbures, rendu_net=True).reussi


ENFANT = textwrap.dedent(
    """
    import sys
    from building_blocks.redressement_photo import proposer_contour, redresser
    photo = open(sys.argv[1], "rb").read()
    assert proposer_contour(photo).reussi
    coins = [(0.02, 0.02), (0.98, 0.02), (0.98, 0.8), (0.02, 0.8)]
    for cote in (1000, 4000):
        r = redresser(photo, coins, plus_grand_cote=cote, courbures=(0.1, 0.15), rendu_net=True)
        assert r.reussi, r.motif
        with open("/proc/self/status") as statut:
            print(int(next(s for s in statut if s.startswith("VmHWM:")).split()[1]) * 1024)
    """
)


@pytest.mark.req("REQ-RED-008")
def test_memoire_bornee(tmp_path):
    petite = np.random.default_rng(0).integers(0, 255, (75, 100, 3), np.uint8)
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(_jpeg(cv2.resize(petite, (8000, 6000), interpolation=cv2.INTER_CUBIC)))
    sortie = subprocess.run(  # noqa: S603
        [sys.executable, "-c", ENFANT, str(photo)], capture_output=True, text=True, check=True
    )
    print([int(m) // 2**20 for m in sortie.stdout.split()], "Mio")
    assert int(sortie.stdout.split()[0]) <= 600 * 1024**2
