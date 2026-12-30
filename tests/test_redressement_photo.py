"""Tests d'acceptation du building block redressement_photo (REQ-RED-001 à REQ-RED-005).

Toutes les images sont fabriquées par les tests (données fictives) ; aucun réseau.
"""

import builtins
import io
import logging
import os
import socket
import struct
import subprocess
import sys
import textwrap

import cv2
import numpy as np
import pytest
from PIL import Image, ImageCms, ImageOps

from building_blocks.redressement_photo import (
    CADRE_DEFAUT,
    MOTIF_CADRE,
    MOTIF_FORMAT,
    MOTIF_GRANDE,
    MOTIF_ILLISIBLE,
    MOTIF_LOURDE,
    SEUIL_DEFAUT,
    proposer_coins,
    redresser,
)

LARGEUR, HAUTEUR = 900, 1200
DIAGONALE = (LARGEUR**2 + HAUTEUR**2) ** 0.5
COINS_OBJET = [(190, 240), (690, 200), (720, 950), (230, 990)]
CADRE_PLEIN = [(0, 0), (1, 0), (1, 1), (0, 1)]

OBJETS = {
    "clair": ((245, 240, 230), (40, 40, 40)),
    "sombre": ((25, 25, 30), (220, 220, 210)),
    "bleu": ((30, 70, 150), (240, 240, 240)),
}


# --- Fabrication des images ------------------------------------------------------------------


def _jpeg(pixels, qualite=95, **options):
    tampon = io.BytesIO()
    Image.fromarray(pixels).save(tampon, "JPEG", quality=qualite, **options)
    return tampon.getvalue()


def _png(pixels):
    tampon = io.BytesIO()
    Image.fromarray(pixels).save(tampon, "PNG", compress_level=1)
    return tampon.getvalue()


def _webp(pixels, **options):
    tampon = io.BytesIO()
    Image.fromarray(pixels).save(tampon, "WEBP", **options)
    return tampon.getvalue()


def _decoder(contenu):
    with Image.open(io.BytesIO(contenu)) as image:
        return np.asarray(image.convert("RGB"))


def _objet(couleur, encre, largeur=500, hauteur=700):
    objet = np.empty((hauteur, largeur, 3), np.uint8)
    objet[:] = couleur
    for ligne in range(8):
        y = 90 + ligne * 75
        cv2.putText(
            objet,
            f"Ligne {ligne + 1} texte fictif",
            (40, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            encre,
            2,
            cv2.LINE_AA,
        )
    return objet


def _fond(nom, largeur=LARGEUR, hauteur=HAUTEUR):
    rng = np.random.default_rng(7)
    fond = np.empty((hauteur, largeur, 3), np.uint8)
    if nom == "uni":
        fond[:] = (110, 90, 70)
    elif nom == "degrade":
        gris = np.linspace(40, 200, largeur).astype(np.uint8)
        fond[:] = gris[None, :, None]
    elif nom == "grenu":
        gris = np.clip(rng.normal(128, 20, (hauteur, largeur)), 0, 255).astype(np.uint8)
        fond[:] = gris[:, :, None]
    elif nom == "rayures":
        colonnes = (np.arange(largeur) // 30) % 2 == 0
        fond[:, colonnes] = (140, 95, 55)
        fond[:, ~colonnes] = (95, 60, 35)
    elif nom == "bruit":
        # Bruit coloré modéré (écart type 20) ; voir le corps de la PR pour un bruit plus fort.
        fond[:] = np.clip(rng.normal(128, 20, (hauteur, largeur, 3)), 0, 255).astype(np.uint8)
    elif nom == "taches":
        fond[:] = (128, 128, 128)
        for _ in range(12):
            centre = (int(rng.integers(0, largeur)), int(rng.integers(0, hauteur)))
            couleur = tuple(int(c) for c in rng.integers(0, 256, 3))
            cv2.circle(fond, centre, int(rng.integers(60, 200)), couleur, -1)
        fond = cv2.GaussianBlur(fond, (0, 0), 40)
    else:
        raise ValueError(nom)
    return fond


def _poser(fond, objet, coins):
    """Pose l'objet par perspective sur le fond ; rend la scène et le masque de l'objet."""
    h, w = objet.shape[:2]
    source = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    matrice = cv2.getPerspectiveTransform(source, np.float32(coins))
    taille = (fond.shape[1], fond.shape[0])
    pose = cv2.warpPerspective(objet, matrice, taille, flags=cv2.INTER_LINEAR)
    masque = cv2.warpPerspective(np.ones((h, w), np.float32), matrice, taille)[:, :, None]
    scene = fond.astype(np.float32) * (1 - masque) + pose.astype(np.float32) * masque
    return scene.round().astype(np.uint8), masque[:, :, 0] > 0.5


def _scene(nom_objet, nom_fond):
    couleur, encre = OBJETS[nom_objet]
    return _poser(_fond(nom_fond), _objet(couleur, encre), COINS_OBJET)


def _scene_courbe():
    """Objet clair à bords haut et bas courbes (flèche de 60 pixels) sur une bande sombre."""
    fond = np.empty((HAUTEUR, LARGEUR, 3), np.uint8)
    fond[:] = (150, 150, 150)
    fond[:, 150:750] = (30, 30, 35)
    x0, x1, y0, hauteur = 200, 700, 220, 700
    xs = np.arange(x0, x1 + 1)
    fleche = 60 * (1 - ((xs - (x0 + x1) / 2) / ((x1 - x0) / 2)) ** 2)
    haut = np.stack([xs, y0 + fleche], axis=1)
    bas = np.stack([xs[::-1], y0 + hauteur + fleche[::-1]], axis=1)
    contour = np.concatenate([haut, bas]).round().astype(np.int32)
    masque = np.zeros((HAUTEUR, LARGEUR), np.uint8)
    cv2.fillPoly(masque, [contour], 1)
    scene = fond.copy()
    scene[masque == 1] = (245, 240, 230)
    for ligne in range(8):
        y = int(y0 + 120 + ligne * 70)
        cv2.putText(
            scene,
            f"Ligne {ligne + 1} texte fictif",
            (x0 + 40, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (40, 40, 40),
            2,
            cv2.LINE_AA,
        )
    return scene, masque == 1


def _masque_cadre(coins, largeur=LARGEUR, hauteur=HAUTEUR):
    points = np.array([(x * largeur, y * hauteur) for x, y in coins])
    masque = np.zeros((hauteur, largeur), np.uint8)
    cv2.fillPoly(masque, [np.round(points * 16).astype(np.int32)], 1, shift=4)
    return masque == 1


def _controle_cadre(coins, masque_objet):
    cadre = _masque_cadre(coins)
    contenu = (cadre & masque_objet).sum() / masque_objet.sum()
    rapport = cadre.sum() / masque_objet.sum()
    return contenu, rapport


def _fonds_sans_objet():
    return {nom: _fond(nom) for nom in ("uni", "degrade", "bruit", "grenu", "rayures", "taches")}


# --- Fixtures --------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def scenes():
    return {
        (objet, fond): _scene(objet, fond)
        for objet in OBJETS
        for fond in ("uni", "degrade", "grenu", "rayures")
    }


@pytest.fixture(scope="module")
def jpeg_simple():
    scene, _ = _scene("clair", "uni")
    return _jpeg(scene)


# --- REQ-RED-001 : photo reçue ----------------------------------------------------------------


@pytest.mark.req("REQ-RED-001")
def test_jpeg_reconnu_a_son_contenu(jpeg_simple):
    # Le bloc ne reçoit que le contenu : un JPEG nommé « photo.png » est lu comme un JPEG.
    proposition = proposer_coins(jpeg_simple)
    assert proposition.reussi and proposition.motif is None
    assert redresser(jpeg_simple, CADRE_PLEIN).reussi


@pytest.mark.req("REQ-RED-001")
def test_png_et_webp_acceptes():
    scene, _ = _scene("clair", "uni")
    assert proposer_coins(_png(scene)).reussi
    assert proposer_coins(_webp(scene, quality=90)).reussi


@pytest.mark.req("REQ-RED-001")
def test_gif_et_heic_non_pris_en_charge():
    tampon = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 10, 10)).save(tampon, "GIF")
    heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 200
    for contenu in (tampon.getvalue(), heic):
        assert proposer_coins(contenu).motif == MOTIF_FORMAT
        assert redresser(contenu, CADRE_PLEIN).motif == MOTIF_FORMAT


@pytest.mark.req("REQ-RED-001")
def test_photo_vide_ou_tronquee_illisible(jpeg_simple):
    for contenu in (b"", jpeg_simple[: len(jpeg_simple) // 2]):
        proposition = proposer_coins(contenu)
        assert not proposition.reussi and proposition.motif == MOTIF_ILLISIBLE
        assert redresser(contenu, CADRE_PLEIN).motif == MOTIF_ILLISIBLE


@pytest.mark.req("REQ-RED-001")
def test_photo_trop_lourde():
    lourde = b"\xff\xd8\xff" + b"\x00" * (25_000_001 - 3)
    assert proposer_coins(lourde).motif == MOTIF_LOURDE
    assert redresser(lourde, CADRE_PLEIN).motif == MOTIF_LOURDE
    limite = b"\xff\xd8\xff" + b"\x00" * (25_000_000 - 3)
    assert proposer_coins(limite).motif == MOTIF_ILLISIBLE


@pytest.mark.req("REQ-RED-001")
def test_photo_trop_grande():
    def png_noir(largeur, hauteur):
        ok, donnees = cv2.imencode(".png", np.zeros((hauteur, largeur), np.uint8))
        assert ok
        return donnees.tobytes()

    trop_grande = png_noir(5_001, 5_000)
    assert proposer_coins(trop_grande).motif == MOTIF_GRANDE
    assert redresser(trop_grande, CADRE_PLEIN).motif == MOTIF_GRANDE
    limite = png_noir(5_000, 5_000)
    assert proposer_coins(limite).reussi
    ok, jpeg = cv2.imencode(".jpg", np.zeros((5_001, 10_000), np.uint8))
    assert ok
    assert proposer_coins(jpeg.tobytes()).motif == MOTIF_GRANDE


@pytest.mark.req("REQ-RED-001")
def test_jamais_d_exception():
    for contenu in (None, "texte", 12, b"\xff\xd8\xff" + b"pas une image", b"RIFF\0\0\0\0WEBPxx"):
        proposition = proposer_coins(contenu)
        assert not proposition.reussi and proposition.motif == MOTIF_ILLISIBLE
        assert proposition.coins == CADRE_DEFAUT
        assert not redresser(contenu, CADRE_PLEIN).reussi


def _brute(scene, orientation):
    """Photo « brute » qu'un appareil enregistrerait avec l'orientation EXIF donnée."""
    operations = {
        1: lambda p: p,
        2: lambda p: p[:, ::-1],
        3: lambda p: p[::-1, ::-1],
        4: lambda p: p[::-1],
        5: lambda p: p.transpose(1, 0, 2),
        6: lambda p: np.rot90(p, 1),
        7: lambda p: p[::-1, ::-1].transpose(1, 0, 2),
        8: lambda p: np.rot90(p, -1),
    }
    return np.ascontiguousarray(operations[orientation](scene))


@pytest.mark.req("REQ-RED-001")
def test_huit_orientations_exif():
    scene, _ = _scene("clair", "uni")
    droite = proposer_coins(_jpeg(scene))
    assert droite.trouve
    image_droite = _decoder(redresser(_jpeg(scene), droite.coins).image)
    for orientation in range(1, 9):
        exif = Image.Exif()
        exif[0x0112] = orientation
        contenu = _jpeg(_brute(scene, orientation), exif=exif.tobytes())
        # La fabrication est vérifiée par Pillow : la photo remise droite est la scène.
        with Image.open(io.BytesIO(contenu)) as image:
            remise = np.asarray(ImageOps.exif_transpose(image))
        assert remise.shape == scene.shape
        assert np.abs(remise.astype(int) - scene).mean() < 3
        proposition = proposer_coins(contenu)
        assert proposition.trouve, orientation
        for (x, y), (xd, yd) in zip(proposition.coins, droite.coins, strict=True):
            ecart = (((x - xd) * LARGEUR) ** 2 + ((y - yd) * HAUTEUR) ** 2) ** 0.5
            assert ecart < 0.01 * DIAGONALE, orientation
        image = _decoder(redresser(contenu, droite.coins).image)
        assert image.shape == image_droite.shape, orientation
        assert np.abs(image.astype(int) - image_droite).mean() < 4, orientation


@pytest.mark.req("REQ-RED-001")
def test_transparence_sur_fond_blanc():
    pixels = np.zeros((300, 400, 4), np.uint8)
    pixels[:, :200] = (200, 0, 0, 255)
    tampon = io.BytesIO()
    Image.fromarray(pixels, "RGBA").save(tampon, "PNG")
    image = _decoder(redresser(tampon.getvalue(), CADRE_PLEIN).image)
    assert image.shape == (300, 400, 3)
    assert np.abs(image[150, 300].astype(int) - 255).max() <= 3
    assert np.abs(image[150, 100].astype(int) - (200, 0, 0)).max() <= 12


@pytest.mark.req("REQ-RED-001")
def test_image_animee_premiere_image():
    rouge = Image.new("RGB", (300, 200), (220, 20, 20))
    bleu = Image.new("RGB", (300, 200), (20, 20, 220))
    for format_ in ("PNG", "WEBP"):
        tampon = io.BytesIO()
        rouge.save(tampon, format_, save_all=True, append_images=[bleu], duration=100)
        resultat = redresser(tampon.getvalue(), CADRE_PLEIN)
        assert resultat.reussi, format_
        image = _decoder(resultat.image)
        assert np.abs(image[100, 150].astype(int) - (220, 20, 20)).max() <= 12, format_


# --- REQ-RED-002 : proposition des 4 coins ----------------------------------------------------


@pytest.mark.req("REQ-RED-002")
def test_valeurs_par_defaut():
    assert SEUIL_DEFAUT == 0.30
    assert CADRE_DEFAUT == ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))


@pytest.mark.req("REQ-RED-002")
@pytest.mark.parametrize("objet", list(OBJETS))
@pytest.mark.parametrize("fond", ["uni", "degrade", "grenu", "rayures"])
def test_objet_trouve_sur_douze_images(scenes, objet, fond):
    scene, masque = scenes[(objet, fond)]
    proposition = proposer_coins(_jpeg(scene))
    assert proposition.reussi and proposition.trouve, proposition
    assert proposition.certitude >= SEUIL_DEFAUT
    contenu, rapport = _controle_cadre(proposition.coins, masque)
    assert contenu >= 0.99, contenu
    assert rapport <= 1.10, rapport
    for (x, y), (xo, yo) in zip(proposition.coins, COINS_OBJET, strict=True):
        ecart = ((x * LARGEUR - xo) ** 2 + (y * HAUTEUR - yo) ** 2) ** 0.5
        assert ecart < 0.02 * DIAGONALE, ecart
    for x, y in proposition.coins:
        assert 0 <= x <= 1 and 0 <= y <= 1


@pytest.mark.req("REQ-RED-002")
def test_objet_courbe_contenu_entier():
    scene, masque = _scene_courbe()
    proposition = proposer_coins(_jpeg(scene))
    assert proposition.trouve, proposition
    contenu, rapport = _controle_cadre(proposition.coins, masque)
    assert contenu >= 0.99, contenu
    assert rapport <= 1.20, rapport


@pytest.mark.req("REQ-RED-002")
@pytest.mark.parametrize("nom", ["uni", "degrade", "bruit", "grenu", "rayures", "taches"])
def test_sans_objet_non_trouve(nom):
    proposition = proposer_coins(_png(_fond(nom)))
    assert proposition.reussi and not proposition.trouve, proposition
    assert proposition.certitude < SEUIL_DEFAUT
    assert proposition.coins == CADRE_DEFAUT


@pytest.mark.req("REQ-RED-002")
def test_seuil_un_jamais_trouve(scenes):
    images = [scene for scene, _ in scenes.values()]
    images.append(_scene_courbe()[0])
    images.extend(_fonds_sans_objet().values())
    for pixels in images:
        contenu = _jpeg(pixels)
        defaut = proposer_coins(contenu)
        exigeante = proposer_coins(contenu, seuil=1)
        assert exigeante.reussi and not exigeante.trouve
        assert exigeante.coins == CADRE_DEFAUT
        assert 0 <= exigeante.certitude < 1
        assert exigeante.certitude == defaut.certitude


@pytest.mark.req("REQ-RED-002")
def test_seuil_fourni_par_l_application(jpeg_simple):
    proposition = proposer_coins(jpeg_simple)
    assert proposer_coins(jpeg_simple, seuil=proposition.certitude).trouve
    assert proposer_coins(jpeg_simple, seuil=0).trouve


@pytest.mark.req("REQ-RED-002")
def test_resultats_identiques_sur_deux_appels(jpeg_simple):
    assert proposer_coins(jpeg_simple) == proposer_coins(jpeg_simple)


# --- REQ-RED-003 : redressement et recadrage --------------------------------------------------

QUARTS = [(220, 30, 30), (30, 200, 40), (30, 40, 220), (230, 220, 30)]


def _mire():
    mire = np.empty((600, 800, 3), np.uint8)
    mire[:300, :400] = QUARTS[0]
    mire[:300, 400:] = QUARTS[1]
    mire[300:, :400] = QUARTS[2]
    mire[300:, 400:] = QUARTS[3]
    return mire


@pytest.mark.req("REQ-RED-003")
def test_mire_redressee():
    fond = np.full((1000, 1200, 3), 128, np.uint8)
    coins = [(200, 150), (1000, 220), (950, 850), (150, 800)]
    scene, _ = _poser(fond, _mire(), coins)
    proportions = [(x / 1200, y / 1000) for x, y in coins]
    resultat = redresser(_png(scene), proportions)
    assert resultat.reussi, resultat.motif
    image = _decoder(resultat.image)
    h, w = image.shape[:2]
    for (fx, fy), couleur in zip(
        [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)], QUARTS, strict=True
    ):
        zone = image[int(fy * h) - 20 : int(fy * h) + 20, int(fx * w) - 20 : int(fx * w) + 20]
        assert np.abs(zone.reshape(-1, 3).mean(axis=0) - couleur).max() < 15


@pytest.mark.req("REQ-RED-003")
def test_premier_coin_devient_haut_gauche():
    # Coins donnés à partir du haut droit : le quart vert devient le haut gauche.
    resultat = redresser(_png(_mire()), [(1, 0), (1, 1), (0, 1), (0, 0)])
    image = _decoder(resultat.image)
    assert (resultat.largeur, resultat.hauteur) == (600, 800)
    assert np.abs(image[100, 100].astype(int) - QUARTS[1]).max() < 15


@pytest.mark.req("REQ-RED-003")
def test_cadre_plein_garde_les_dimensions():
    resultat = redresser(_png(_mire()), CADRE_PLEIN)
    assert (resultat.largeur, resultat.hauteur) == (800, 600)
    assert _decoder(resultat.image).shape == (600, 800, 3)


@pytest.mark.req("REQ-RED-003")
def test_coin_hors_photo_ramene_au_bord():
    contenu = _png(_mire())
    hors = redresser(contenu, [(-0.2, 0), (1, 0), (1, 1), (0, 1)])
    bord = redresser(contenu, CADRE_PLEIN)
    assert hors.reussi
    assert hors.image == bord.image and hors.vignette == bord.vignette


@pytest.mark.req("REQ-RED-003")
@pytest.mark.parametrize(
    "coins",
    [
        [(0, 0), (1, 0), (1, 1)],
        [(0, 0), (1, 0), (1, 1), (0, 1), (0.5, 0.5)],
        [(0, 0), (1, 1), (1, 0), (0, 1)],
        [(0, 0), (0, 1), (1, 1), (1, 0)],
        [(0, 0), (1, 0), (0.3, 0.3), (0, 1)],
        [(0, 0), (1, 0), (1, 1), ("a", 1)],
        [(0, 0), (1, 0), (1, 1), (None, 1)],
        [(0, 0), (1, 0), (1, float("nan")), (0, 1)],
        [(0, 0), (float("inf"), 0), (1, 1), (0, 1)],
        [(0.4, 0.4), (0.4707, 0.4), (0.4707, 0.4707), (0.4, 0.4707)],
        None,
        "coins",
    ],
)
def test_cadre_invalide(coins):
    resultat = redresser(_png(_mire()), coins)
    assert not resultat.reussi and resultat.motif == MOTIF_CADRE


# --- REQ-RED-004 : images rendues -------------------------------------------------------------


def _photo_avec_cadre(largeur_photo, hauteur_photo, x0, y0, largeur, hauteur):
    rng = np.random.default_rng(3)
    pixels = np.full((hauteur_photo, largeur_photo, 3), 90, np.uint8)
    pixels[y0 : y0 + hauteur, x0 : x0 + largeur] = rng.integers(150, 250, (1, 1, 3), dtype=np.uint8)
    coins = [
        (x0 / largeur_photo, y0 / hauteur_photo),
        ((x0 + largeur) / largeur_photo, y0 / hauteur_photo),
        ((x0 + largeur) / largeur_photo, (y0 + hauteur) / hauteur_photo),
        (x0 / largeur_photo, (y0 + hauteur) / hauteur_photo),
    ]
    return pixels, coins


@pytest.mark.req("REQ-RED-004")
@pytest.mark.parametrize(
    ("cadre", "image", "vignette"),
    [
        ((2000, 1500), (1000, 750), (300, 225)),
        ((600, 400), (600, 400), (300, 200)),
        ((200, 100), (200, 100), (200, 100)),
    ],
)
def test_dimensions_rendues(cadre, image, vignette):
    pixels, coins = _photo_avec_cadre(cadre[0] + 200, cadre[1] + 200, 100, 100, *cadre)
    resultat = redresser(_png(pixels), coins)
    assert resultat.reussi, resultat.motif
    assert (resultat.largeur, resultat.hauteur) == image
    assert (resultat.largeur_vignette, resultat.hauteur_vignette) == vignette
    with Image.open(io.BytesIO(resultat.image)) as rendue:
        assert rendue.format == "WEBP" and rendue.size == image
    with Image.open(io.BytesIO(resultat.vignette)) as rendue:
        assert rendue.format == "WEBP" and rendue.size == vignette


@pytest.mark.req("REQ-RED-004")
def test_texte_sur_fond_clair_sous_le_poids_vise():
    pixels = np.full((750, 1000, 3), 240, np.uint8)
    for ligne in range(20):
        cv2.putText(
            pixels,
            f"Ligne {ligne + 1} : texte fictif pour la mesure du poids",
            (30, 35 + ligne * 36),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (30, 30, 30),
            2,
            cv2.LINE_AA,
        )
    resultat = redresser(_png(pixels), CADRE_PLEIN)
    assert resultat.poids == len(resultat.image) <= 100_000
    assert 70 <= resultat.qualite <= 90 and resultat.qualite % 2 == 0


@pytest.mark.req("REQ-RED-004")
def test_bruit_colore_qualite_70():
    rng = np.random.default_rng(11)
    pixels = rng.integers(0, 256, (750, 1000, 3), dtype=np.uint8)
    resultat = redresser(_png(pixels), CADRE_PLEIN)
    assert resultat.qualite == 70
    assert resultat.poids == len(resultat.image) > 100_000
    assert (resultat.largeur, resultat.hauteur) == (1000, 750)


def _blocs_riff(contenu):
    assert contenu[:4] == b"RIFF" and contenu[8:12] == b"WEBP"
    blocs, position = [], 12
    while position + 8 <= len(contenu):
        nom, taille = (
            contenu[position : position + 4],
            struct.unpack("<I", contenu[position + 4 : position + 8])[0],
        )
        blocs.append(nom)
        position += 8 + taille + (taille & 1)
    return blocs


@pytest.mark.req("REQ-RED-004")
def test_aucune_metadonnee_rendue():
    scene, _ = _scene("clair", "uni")
    exif = Image.Exif()
    exif[0x010F] = "Fabricant fictif"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (48.0, 51.0, 24.0), "E", (2.0, 21.0, 3.0)
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF/></x:xmpmeta>'
    profil = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    contenu = _jpeg(scene, exif=exif.tobytes(), xmp=xmp, icc_profile=profil)
    with Image.open(io.BytesIO(contenu)) as source:
        assert source.getexif().get_ifd(0x8825) and "icc_profile" in source.info
        assert "xmp" in source.info
    resultat = redresser(contenu, CADRE_PLEIN)
    assert resultat.reussi
    for rendue in (resultat.image, resultat.vignette):
        blocs = _blocs_riff(rendue)
        assert not {b"EXIF", b"XMP ", b"ICCP"} & set(blocs), blocs
        with Image.open(io.BytesIO(rendue)) as image:
            assert not {"exif", "xmp", "icc_profile"} & set(image.info)
            assert not image.getexif()


@pytest.mark.req("REQ-RED-004")
def test_photo_de_48_millions_de_pixels():
    pixels, coins = _photo_avec_cadre(8000, 6000, 3000, 2000, 1200, 900)
    contenu = _jpeg(pixels, qualite=80)
    assert len(contenu) < 25_000_000
    resultat = redresser(contenu, coins)
    assert resultat.reussi, resultat.motif
    assert (resultat.largeur, resultat.hauteur) == (1000, 750)


@pytest.mark.req("REQ-RED-004")
def test_reduction_moyenne_les_pixels():
    damier = ((np.indices((1500, 2000)).sum(axis=0) % 2) * 255).astype(np.uint8)
    pixels = np.repeat(damier[:, :, None], 3, axis=2)
    resultat = redresser(_png(pixels), CADRE_PLEIN)
    image = _decoder(resultat.image).astype(float)
    assert image.shape == (750, 1000, 3)
    assert abs(image.mean() - 127.5) < 6 and image.std() < 6


@pytest.mark.req("REQ-RED-004")
def test_parametres_de_l_application():
    pixels, coins = _photo_avec_cadre(2200, 1700, 100, 100, 2000, 1500)
    resultat = redresser(
        _png(pixels), coins, plus_grand_cote=500, poids_vise=1, plus_grand_cote_vignette=100
    )
    assert (resultat.largeur, resultat.hauteur) == (500, 375)
    assert (resultat.largeur_vignette, resultat.hauteur_vignette) == (100, 75)
    assert resultat.qualite == 70


@pytest.mark.req("REQ-RED-004")
def test_profil_de_couleur_illisible_ignore():
    scene, _ = _scene("clair", "uni")
    resultat = redresser(_jpeg(scene, icc_profile=b"profil illisible"), CADRE_PLEIN)
    assert resultat.reussi


@pytest.mark.req("REQ-RED-004")
def test_profil_de_couleur_applique():
    # Photo portant un profil sRVB lisible : convertie (couleurs conservées), puis profil retiré.
    pixels = np.full((200, 300, 3), 128, np.uint8)
    profil = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    resultat = redresser(_jpeg(pixels, icc_profile=profil), CADRE_PLEIN)
    assert resultat.reussi
    assert np.abs(_decoder(resultat.image).astype(int) - 128).max() <= 4


# --- REQ-RED-005 : confidentialité et mémoire -------------------------------------------------


@pytest.mark.req("REQ-RED-005")
def test_sans_reseau_ni_ecriture(monkeypatch, jpeg_simple):
    def interdit(*args, **kwargs):
        raise AssertionError("accès interdit")

    ouvrir = builtins.open
    ouvrir_os = os.open

    def ouvrir_en_lecture(fichier, mode="r", *args, **kwargs):
        if any(lettre in mode for lettre in "wax+"):
            raise AssertionError("écriture interdite")
        return ouvrir(fichier, mode, *args, **kwargs)

    def ouvrir_os_en_lecture(chemin, drapeaux, *args, **kwargs):
        if drapeaux & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND):
            raise AssertionError("écriture interdite")
        return ouvrir_os(chemin, drapeaux, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", interdit)
    monkeypatch.setattr(socket, "create_connection", interdit)
    monkeypatch.setattr(builtins, "open", ouvrir_en_lecture)
    monkeypatch.setattr(io, "open", ouvrir_en_lecture)
    monkeypatch.setattr(os, "open", ouvrir_os_en_lecture)
    proposition = proposer_coins(jpeg_simple)
    assert proposition.reussi and proposition.trouve
    assert redresser(jpeg_simple, proposition.coins).reussi


@pytest.mark.req("REQ-RED-005")
def test_aucune_journalisation(caplog, jpeg_simple):
    with caplog.at_level(logging.DEBUG):
        proposition = proposer_coins(jpeg_simple)
        redresser(jpeg_simple, proposition.coins)
        proposer_coins(b"")
    assert caplog.records == []


ENFANT = textwrap.dedent(
    """
    import sys
    from building_blocks.redressement_photo import proposer_coins, redresser

    with open(sys.argv[1], "rb") as fichier:
        contenu = fichier.read()
    proposition = proposer_coins(contenu)
    assert proposition.reussi, proposition.motif
    assert redresser(contenu, proposition.coins).reussi
    # Cadre de 1 200 pixels : la photo est décodée en pleine taille.
    assert redresser(contenu, [(0.4, 0.4), (0.55, 0.4), (0.55, 0.55), (0.4, 0.55)]).reussi
    assert redresser(contenu, [(0, 0), (1, 0), (1, 1), (0, 1)]).reussi
    # Mémoire maximale du processus (VmHWM, en Ko) : ru_maxrss garderait celle du parent.
    with open("/proc/self/status") as statut:
        ligne = next(ligne for ligne in statut if ligne.startswith("VmHWM:"))
    print(int(ligne.split()[1]) * 1024)
    """
)


def _photo_lourde(largeur, hauteur):
    pixels = np.empty((hauteur, largeur, 3), np.uint8)
    pixels[:, :, 0] = (np.arange(largeur) * 255 // largeur).astype(np.uint8)[None, :]
    pixels[:, :, 1] = (np.arange(hauteur) * 255 // hauteur).astype(np.uint8)[:, None]
    pixels[:, :, 2] = 120
    cv2.rectangle(
        pixels,
        (largeur // 4, hauteur // 4),
        (3 * largeur // 4, 3 * hauteur // 4),
        (240, 235, 225),
        -1,
    )
    return pixels


@pytest.mark.req("REQ-RED-005")
@pytest.mark.parametrize(
    ("format_", "largeur", "hauteur"),
    [("JPEG", 8000, 6000), ("PNG", 5000, 5000), ("WEBP", 5000, 5000)],
)
def test_memoire_bornee(tmp_path, format_, largeur, hauteur):
    pixels = _photo_lourde(largeur, hauteur)
    if format_ == "JPEG":
        contenu = _jpeg(pixels, qualite=85)
    elif format_ == "PNG":
        contenu = _png(pixels)
    else:
        contenu = _webp(pixels, quality=80, method=0)
    del pixels
    assert len(contenu) <= 25_000_000
    chemin = tmp_path / "photo"
    chemin.write_bytes(contenu)
    sortie = subprocess.run(  # noqa: S603
        [sys.executable, "-c", ENFANT, str(chemin)],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert sortie.returncode == 0, sortie.stderr
    assert int(sortie.stdout.strip()) <= 600_000_000
