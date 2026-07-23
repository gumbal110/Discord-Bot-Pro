"""
utils/welcome_card.py — Generador de tarjetas de bienvenida con Pillow.
Crea una imagen 1000×320 con avatar circular, degradado y tipografía Poppins.
"""

import io
import os
import asyncio
import logging

import aiohttp
import discord
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger("LatinUniverseBot")

# ── Rutas ──────────────────────────────────────────────────────────────────────
_BOT_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR  = os.path.join(_BOT_DIR, "assets", "fonts")

FONT_URLS = {
    "Bold":     "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Bold.ttf",
    "SemiBold": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-SemiBold.ttf",
    "Regular":  "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Regular.ttf",
}

_fonts_ready = False
_fonts_lock  = asyncio.Lock()


# ── Helpers internos ───────────────────────────────────────────────────────────

async def _ensure_fonts() -> None:
    """Descarga las fuentes Poppins una sola vez y las guarda en assets/fonts/."""
    global _fonts_ready
    async with _fonts_lock:
        if _fonts_ready:
            return
        os.makedirs(FONTS_DIR, exist_ok=True)
        async with aiohttp.ClientSession() as session:
            for variant, url in FONT_URLS.items():
                dest = os.path.join(FONTS_DIR, f"Poppins-{variant}.ttf")
                if not os.path.exists(dest):
                    try:
                        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                            if resp.status == 200:
                                with open(dest, "wb") as f:
                                    f.write(await resp.read())
                                logger.info(f"Fuente descargada: Poppins-{variant}.ttf")
                    except Exception as e:
                        logger.warning(f"No se pudo descargar Poppins-{variant}: {e}")
        _fonts_ready = True


def _font(variant: str, size: int) -> ImageFont.ImageFont:
    path = os.path.join(FONTS_DIR, f"Poppins-{variant}.ttf")
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _circle_crop(img: Image.Image, size: int) -> Image.Image:
    """Recorta una imagen en círculo con antialiasing 4×."""
    scale = 4
    big  = img.resize((size * scale, size * scale), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (size * scale, size * scale), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * scale - 1, size * scale - 1), fill=255)
    result = Image.new("RGBA", big.size, (0, 0, 0, 0))
    result.paste(big, mask=mask)
    return result.resize((size, size), Image.LANCZOS)


def _gradient_bg(width: int, height: int) -> Image.Image:
    """Crea un fondo de degradado horizontal oscuro (izquierda violeta → derecha azul marino)."""
    # #0f0c29 → #302b63
    r1, g1, b1 = 0x0f, 0x0c, 0x29
    r2, g2, b2 = 0x30, 0x2b, 0x63
    img  = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for x in range(width):
        t = x / (width - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        draw.line([(x, 0), (x, height - 1)], fill=(r, g, b))
    return img.convert("RGBA")


def _text_shadow(draw: ImageDraw.Draw, pos: tuple, text: str, font, fill, shadow=(0, 0, 0, 160), offset=2):
    draw.text((pos[0] + offset, pos[1] + offset), text, font=font, fill=shadow)
    draw.text(pos, text, font=font, fill=fill)


# ── Función principal ──────────────────────────────────────────────────────────

async def generate_welcome_card(
    member: discord.Member,
    background_url: str | None = None,
) -> discord.File:
    """
    Genera la tarjeta de bienvenida y la devuelve como discord.File.
    Tamaño: 1000×320 px.
    """
    await _ensure_fonts()

    W, H = 1000, 320

    # ── Fondo ─────────────────────────────────────────────────────────────────
    if background_url:
        try:
            async with aiohttp.ClientSession() as sess:
                async with sess.get(background_url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        raw  = await resp.read()
                        card = Image.open(io.BytesIO(raw)).convert("RGBA").resize((W, H), Image.LANCZOS)
                        # Capa oscurecedora para legibilidad
                        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 155))
                        card = Image.alpha_composite(card, overlay)
                    else:
                        card = _gradient_bg(W, H)
        except Exception:
            card = _gradient_bg(W, H)
    else:
        card = _gradient_bg(W, H)

    draw = ImageDraw.Draw(card)

    # ── Barra de acento lateral ────────────────────────────────────────────────
    draw.rectangle([(0, 0), (6, H)], fill=(124, 58, 237))

    # ── Borde exterior ─────────────────────────────────────────────────────────
    draw.rectangle([(0, 0), (W - 1, H - 1)], outline=(124, 58, 237, 200), width=2)

    # ── Decoración: líneas diagonales sutiles ──────────────────────────────────
    for i in range(0, W + H, 60):
        draw.line([(i, 0), (i - H, H)], fill=(255, 255, 255, 8), width=1)

    # ── Avatar ────────────────────────────────────────────────────────────────
    AV     = 180          # diámetro del avatar
    av_x   = 50
    av_y   = (H - AV) // 2

    # Halo difuminado violet
    for offset, alpha in [(18, 30), (13, 60), (9, 100), (5, 160)]:
        draw.ellipse(
            [(av_x - offset, av_y - offset),
             (av_x + AV + offset, av_y + AV + offset)],
            outline=(124, 58, 237, alpha),
            width=2,
        )

    # Relleno blanco (borde del avatar)
    draw.ellipse(
        [(av_x - 4, av_y - 4), (av_x + AV + 4, av_y + AV + 4)],
        fill=(255, 255, 255, 230),
    )

    try:
        av_bytes = await member.display_avatar.with_size(256).with_format("png").read()
        av_img   = _circle_crop(Image.open(io.BytesIO(av_bytes)).convert("RGBA"), AV)
        card.paste(av_img, (av_x, av_y), av_img)
    except Exception as e:
        logger.warning(f"No se pudo cargar avatar: {e}")
        draw.ellipse([(av_x, av_y), (av_x + AV, av_y + AV)], fill=(124, 58, 237))

    # ── Textos ────────────────────────────────────────────────────────────────
    tx = av_x + AV + 48

    guild        = member.guild
    member_count = guild.member_count or 1

    # "¡BIENVENIDO/A A"
    f_label = _font("Regular", 19)
    _text_shadow(draw, (tx, 62), "¡BIENVENIDO/A A", f_label, fill=(167, 139, 250))

    # Nombre del servidor
    guild_name = guild.name.upper()
    f_guild    = _font("Bold", 40)
    # Truncar si es muy largo
    while f_guild.getlength(guild_name) > (W - tx - 30):
        guild_name = guild_name[:-1]
        if guild_name.endswith("…"):
            guild_name = guild_name[:-1]
        guild_name += "…"
    _text_shadow(draw, (tx, 86), guild_name, f_guild, fill=(255, 255, 255))

    # Separador
    sep_y = 142
    draw.line([(tx, sep_y), (W - 35, sep_y)], fill=(124, 58, 237, 180), width=2)

    # Nombre de usuario
    display = member.display_name
    f_user  = _font("SemiBold", 33)
    while f_user.getlength(f"@{display}") > (W - tx - 30):
        display = display[:-1]
        if display.endswith("…"):
            display = display[:-1]
        display += "…"
    _text_shadow(draw, (tx, 152), f"@{display}", f_user, fill=(220, 215, 255))

    # Número de miembro
    f_count = _font("Regular", 22)
    _text_shadow(draw, (tx, 200), f"✦  Miembro  #{member_count:,}  ✦", f_count, fill=(167, 139, 250))

    # ── Exportar ──────────────────────────────────────────────────────────────
    buf = io.BytesIO()
    card.convert("RGB").save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return discord.File(buf, filename="welcome.png")
