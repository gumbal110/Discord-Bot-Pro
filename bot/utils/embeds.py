"""
utils/embeds.py — Constructores de embeds para el sistema de tickets.
Todos los embeds siguen el estilo premium de Latin Universe.
"""

import discord
from datetime import datetime
from typing import Optional


def _parse_color(hex_str: str) -> discord.Color:
    """Convierte un string hex (con o sin #) a discord.Color."""
    try:
        return discord.Color(int(hex_str.lstrip("#"), 16))
    except (ValueError, AttributeError):
        return discord.Color(0x5865F2)  # Blurple por defecto


def build_panel_embed(config: dict) -> discord.Embed:
    """Construye el embed principal del panel de tickets."""
    color = _parse_color(config.get("color", "5865F2"))
    embed = discord.Embed(
        title=config.get("title", "🎫 Sistema de Tickets"),
        description=config.get("description", "Selecciona una categoría del menú para abrir un ticket."),
        color=color,
    )

    if config.get("icon"):
        embed.set_thumbnail(url=config["icon"])

    if config.get("banner"):
        embed.set_image(url=config["banner"])

    embed.set_footer(text=config.get("footer", "Latin Universe • Sistema de Tickets"))
    embed.timestamp = datetime.utcnow()
    return embed


def build_ticket_welcome_embed(
    user: discord.Member,
    category_name: str,
    emoji: str,
    ticket_id: int,
) -> discord.Embed:
    """Embed de bienvenida dentro del canal de ticket."""
    embed = discord.Embed(
        title=f"{emoji} Ticket #{ticket_id:04d} — {category_name}",
        description=(
            f"✅ **Tu ticket fue creado correctamente.**\n"
            f"Un miembro del equipo te atenderá pronto.\n\n"
            f"Por favor, describe tu consulta con el mayor detalle posible."
        ),
        color=discord.Color(0x57F287),  # Verde
    )
    embed.set_author(name=str(user), icon_url=user.display_avatar.url)
    embed.add_field(name="👤 Usuario", value=user.mention, inline=True)
    embed.add_field(name="📂 Categoría", value=f"{emoji} {category_name}", inline=True)
    embed.add_field(name="📋 Estado", value="🟢 Abierto", inline=True)
    embed.set_footer(text="Latin Universe • Sistema de Tickets")
    embed.timestamp = datetime.utcnow()
    return embed


def build_claimed_embed(claimer: discord.Member) -> discord.Embed:
    """Embed de confirmación de reclamación."""
    embed = discord.Embed(
        title="📌 Ticket Reclamado",
        description=f"Este ticket fue reclamado por {claimer.mention}.\nEl agente estará contigo en breve.",
        color=discord.Color(0xFEE75C),  # Amarillo
    )
    embed.set_author(name=str(claimer), icon_url=claimer.display_avatar.url)
    embed.set_footer(text="Latin Universe • Sistema de Tickets")
    embed.timestamp = datetime.utcnow()
    return embed


def build_close_embed(closer: discord.Member) -> discord.Embed:
    """Embed de confirmación de cierre."""
    embed = discord.Embed(
        title="🔒 Ticket Cerrado",
        description=(
            "Este ticket ha sido cerrado.\n"
            "Gracias por contactar con **Latin Universe**.\n\n"
            "_El canal se eliminará en 5 segundos._"
        ),
        color=discord.Color(0xED4245),  # Rojo
    )
    embed.set_author(name=str(closer), icon_url=closer.display_avatar.url)
    embed.set_footer(text="Latin Universe • Sistema de Tickets")
    embed.timestamp = datetime.utcnow()
    return embed


def build_log_embed(
    event: str,
    ticket: dict,
    actor: Optional[discord.Member] = None,
    extra: Optional[str] = None,
) -> discord.Embed:
    """Embed de log para el canal de registros."""
    colors = {
        "create": 0x57F287,
        "claim": 0xFEE75C,
        "close": 0xED4245,
    }
    icons = {
        "create": "🟢",
        "claim": "📌",
        "close": "🔒",
    }
    titles = {
        "create": "Ticket Creado",
        "claim": "Ticket Reclamado",
        "close": "Ticket Cerrado",
    }

    color = discord.Color(colors.get(event, 0x5865F2))
    embed = discord.Embed(
        title=f"{icons.get(event, '📋')} {titles.get(event, event.capitalize())}",
        color=color,
    )

    embed.add_field(name="🎫 Ticket ID", value=f"#{ticket.get('ticket_id', 0):04d}", inline=True)
    embed.add_field(name="📂 Categoría", value=ticket.get("category", "N/A"), inline=True)
    embed.add_field(name="📍 Canal", value=f"<#{ticket.get('channel_id', 0)}>", inline=True)

    if actor:
        embed.add_field(name="👤 Agente", value=actor.mention, inline=True)

    if ticket.get("created_at"):
        try:
            created = datetime.fromisoformat(ticket["created_at"])
            embed.add_field(name="🕐 Creado", value=f"<t:{int(created.timestamp())}:R>", inline=True)
        except Exception:
            pass

    if event == "close" and ticket.get("created_at"):
        try:
            created = datetime.fromisoformat(ticket["created_at"])
            delta = datetime.utcnow() - created
            minutes, seconds = divmod(int(delta.total_seconds()), 60)
            hours, minutes = divmod(minutes, 60)
            duration = f"{hours}h {minutes}m {seconds}s"
            embed.add_field(name="⏱️ Duración", value=duration, inline=True)
        except Exception:
            pass

    if extra:
        embed.add_field(name="📝 Nota", value=extra, inline=False)

    embed.set_footer(text="Latin Universe • Sistema de Logs")
    embed.timestamp = datetime.utcnow()
    return embed


def build_config_embed(
    guild: discord.Guild,
    panel: Optional[dict],
    categories: list[dict],
    guild_conf: Optional[dict],
) -> discord.Embed:
    """Embed de resumen de configuración del servidor."""
    embed = discord.Embed(
        title="⚙️ Configuración — Latin Universe Tickets",
        color=discord.Color(0x5865F2),
    )
    embed.set_thumbnail(url=guild.icon.url if guild.icon else None)

    # Panel
    if panel:
        embed.add_field(
            name="🖼️ Panel",
            value=(
                f"**Título:** {panel.get('title', 'N/A')}\n"
                f"**Color:** #{panel.get('color', 'N/A')}\n"
                f"**Canal:** <#{panel['channel_id']}>" if panel.get("channel_id") else "No enviado aún"
            ),
            inline=False,
        )
    else:
        embed.add_field(name="🖼️ Panel", value="_No configurado_", inline=False)

    # Categorías
    if categories:
        cats_text = "\n".join(
            f"{cat['emoji']} **{cat['category_name']}** — {cat['description']}"
            for cat in categories
        )
        embed.add_field(name=f"📂 Categorías ({len(categories)})", value=cats_text[:1024], inline=False)
    else:
        embed.add_field(name="📂 Categorías", value="_Ninguna configurada_", inline=False)

    # Logs
    logs_ch = guild_conf.get("logs_channel_id") if guild_conf else None
    embed.add_field(
        name="📋 Canal de Logs",
        value=f"<#{logs_ch}>" if logs_ch else "_No configurado_",
        inline=False,
    )

    embed.set_footer(text="Latin Universe • Sistema de Tickets")
    embed.timestamp = datetime.utcnow()
    return embed


def build_error_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=f"❌ {title}", description=description, color=discord.Color.red())


def build_success_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=f"✅ {title}", description=description, color=discord.Color(0x57F287))
