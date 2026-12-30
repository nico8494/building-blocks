"""Lecture de la photo reçue (REQ-RED-001) et conversion de ses couleurs (REQ-RED-004).

Rien n'est écrit sur disque, rien n'est journalisé, rien n'est gardé entre deux appels
(REQ-RED-005).
"""

import io
import math
import numbers
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageCms

POIDS_MAX = 25_000_000
PIXELS_MAX = {"JPEG": 50_000_000, "PNG": 25_000_000, "WEBP": 25_000_000}

MOTIF_FORMAT = "format non pris en charge"
MOTIF_LOURDE = "photo trop lourde"
MOTIF_GRANDE = "photo trop grande"
MOTIF_ILLISIBLE = "photo illisible"
MOTIF_CADRE = "cadre invalide"
MOTIF_PARAMETRE = "paramètre invalide"

_BLANC = (255, 255, 255)
_MODES_ENTIERS = ("I", "I;16", "I;16B", "I;16L", "I;16N", "F")
_MODES_ALPHA = ("RGBA", "RGBa", "LA", "La", "PA")


class Echec(Exception):
    """Échec porteur d'un motif explicite, jamais propagé à l'appelant (REQ-RED-001)."""

    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif


def format_photo(contenu: bytes) -> str | None:
    """Reconnaît JPEG, PNG ou WebP à leur contenu, jamais à leur nom (REQ-RED-001)."""
    if contenu.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if contenu.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(contenu) >= 12 and contenu[:4] == b"RIFF" and contenu[8:12] == b"WEBP":
        return "WEBP"
    return None


def est_nombre(valeur: object) -> bool:
    """Vrai pour un nombre réel fini, booléens exclus (REQ-RED-002, REQ-RED-003)."""
    return (
        isinstance(valeur, numbers.Real)
        and not isinstance(valeur, bool)
        and math.isfinite(float(valeur))
    )


@dataclass
class Photo:
    """Photo ouverte (en-tête lu, pixels non décodés) après contrôle (REQ-RED-001)."""

    image: Image.Image
    orientation: int
    largeur_brute: int
    hauteur_brute: int

    @property
    def largeur(self) -> int:
        """Largeur de la photo remise dans le bon sens (REQ-RED-001)."""
        return self.hauteur_brute if self.orientation >= 5 else self.largeur_brute

    @property
    def hauteur(self) -> int:
        """Hauteur de la photo remise dans le bon sens (REQ-RED-001)."""
        return self.largeur_brute if self.orientation >= 5 else self.hauteur_brute


def ouvrir(contenu: object) -> Photo:
    """Contrôle la photo et lit son en-tête sans décoder l'image (REQ-RED-001)."""
    if not isinstance(contenu, bytes | bytearray | memoryview):
        raise Echec(MOTIF_ILLISIBLE)
    contenu = bytes(contenu)
    if not contenu:
        raise Echec(MOTIF_ILLISIBLE)
    if len(contenu) > POIDS_MAX:
        raise Echec(MOTIF_LOURDE)
    format_ = format_photo(contenu)
    if format_ is None:
        raise Echec(MOTIF_FORMAT)
    try:
        image = Image.open(io.BytesIO(contenu), formats=[format_])
        largeur, hauteur = image.size
    except Exception as erreur:
        raise Echec(MOTIF_ILLISIBLE) from erreur
    if largeur <= 0 or hauteur <= 0:
        raise Echec(MOTIF_ILLISIBLE)
    if largeur * hauteur > PIXELS_MAX[format_]:
        raise Echec(MOTIF_GRANDE)
    try:
        orientation = int(image.getexif().get(0x0112, 1))
    except Exception:
        orientation = 1
    if orientation not in range(1, 9):
        orientation = 1
    return Photo(image, orientation, largeur, hauteur)


def decoder(photo: Photo, reduction: float = 1.0) -> np.ndarray:
    """Décode la photo en sRVB 8 bits, dans son sens brut (REQ-RED-001, REQ-RED-004).

    La photo peut être réduite d'un facteur au plus égal à ``1 / reduction`` : décodage JPEG en
    taille réduite, puis moyenne des pixels par blocs (REQ-RED-004) ; la transparence est posée
    sur un fond blanc ; seule la première image
    d'une image animée est lue ; le profil de couleur est appliqué, puis ignoré s'il est
    illisible.
    """
    image = photo.image
    cible = (
        max(1, math.ceil(photo.largeur_brute * min(1.0, reduction))),
        max(1, math.ceil(photo.hauteur_brute * min(1.0, reduction))),
    )
    try:
        if reduction < 1 and image.format == "JPEG":
            image.draft(image.mode, cible)
        image.load()
        image = _vers_srgb(image)
        facteur = min(image.size[0] // cible[0], image.size[1] // cible[1])
        if facteur >= 2:
            image = image.reduce(facteur)
        return _en_tableau(image)
    except Echec:
        raise
    except Exception as erreur:
        raise Echec(MOTIF_ILLISIBLE) from erreur
    finally:
        image.close()
        photo.image.close()


def _en_tableau(image: Image.Image) -> np.ndarray:
    """Copie une image RVB dans un tableau, par bandes pour borner la mémoire (REQ-RED-005)."""
    largeur, hauteur = image.size
    pixels = np.empty((hauteur, largeur, 3), np.uint8)
    pas = max(1, 2_000_000 // largeur)
    for haut in range(0, hauteur, pas):
        bas = min(hauteur, haut + pas)
        pixels[haut:bas] = np.asarray(image.crop((0, haut, largeur, bas)))
    return pixels


def _vers_srgb(image: Image.Image) -> Image.Image:
    """Rend une image RVB sRVB, transparence posée sur du blanc (REQ-RED-001, REQ-RED-004)."""
    profil = image.info.get("icc_profile")
    alpha = image.mode in _MODES_ALPHA or "transparency" in image.info
    if image.mode in _MODES_ENTIERS:
        valeurs = np.asarray(image, dtype=np.float32)
        if valeurs.size and valeurs.max() > 255:
            valeurs = valeurs / 257
        image = Image.fromarray(np.clip(valeurs, 0, 255).astype(np.uint8), "L")
    if alpha:
        image = image.convert("RGBA")
    elif image.mode not in ("RGB", "CMYK", "L"):
        image = image.convert("RGB")
    if profil:
        image = _appliquer_profil(image, profil, "RGBA" if alpha else "RGB")
    if image.mode == "RGBA":
        fond = Image.new("RGB", image.size, _BLANC)
        fond.paste(image, mask=image.getchannel("A"))
        return fond
    if image.mode != "RGB":
        image = image.convert("RGB")
    return image


def _appliquer_profil(image: Image.Image, profil: bytes, mode: str) -> Image.Image:
    """Convertit les couleurs en sRVB selon le profil ; profil illisible : ignoré (REQ-RED-004)."""
    try:
        source = ImageCms.ImageCmsProfile(io.BytesIO(profil))
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
        if image.mode == mode:
            ImageCms.profileToProfile(image, source, srgb, outputMode=mode, inPlace=True)
            return image
        converti = ImageCms.profileToProfile(image, source, srgb, outputMode=mode)
        return converti if converti is not None else image
    except Exception:
        return image


def orienter(pixels: np.ndarray, orientation: int) -> np.ndarray:
    """Remet des pixels bruts dans le bon sens selon l'orientation EXIF (REQ-RED-001)."""
    operations = {
        1: lambda p: p,
        2: lambda p: p[:, ::-1],
        3: lambda p: p[::-1, ::-1],
        4: lambda p: p[::-1],
        5: lambda p: p.transpose(1, 0, 2),
        6: lambda p: np.rot90(p, -1),
        7: lambda p: p[::-1, ::-1].transpose(1, 0, 2),
        8: lambda p: np.rot90(p, 1),
    }
    return operations[orientation](pixels)


def vers_brut(u: float, v: float, orientation: int) -> tuple[float, float]:
    """Proportions d'un point de la photo droite → proportions dans la photo brute (REQ-RED-001)."""
    correspondances = {
        1: (u, v),
        2: (1 - u, v),
        3: (1 - u, 1 - v),
        4: (u, 1 - v),
        5: (v, u),
        6: (v, 1 - u),
        7: (1 - v, 1 - u),
        8: (1 - v, u),
    }
    return correspondances[orientation]
