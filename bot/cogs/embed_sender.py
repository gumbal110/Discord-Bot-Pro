"""
cogs/embed_sender.py — Creador de embeds modernos con banner via /embed.
"""

from __future__ import annotations
import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.permissions import ticket_admin_check

logger = logging.getLogger("LatinUniverseBot")


# ──────────────────────────────────────────────────────────────────────────────
# Modal para crear embeds
# ──────────────────────────────────────────────────────────────────────────────

class EmbedModal(discord.ui.Modal, title="✨ Crear Embed"):
    embed_title = discord.ui.TextInput(
        label="Título",
        placeholder="Título del embed (opcional)…",
        max_length=256,
        required=False,
    )
    description = discord.ui.TextInput(
        label="Descripción",
        style=discord.TextStyle.long,
        placeholder="Texto del embed. Soporta **negrita**, *cursiva*, `código`…",
        max_length=4000,
        required=True,
    )
    color = discord.ui.TextInput(
        label="Color (hex sin #, ej: 7C3AED)",
        placeholder="7C3AED",
        max_length=6,
        required=False,
        default="7C3AED",
    )
    banner_url = discord.ui.TextInput(
        label="URL de imagen / banner (opcional)",
        placeholder="https://i.imgur.com/ejemplo.png",
        required=False,
    )
    footer = discord.ui.TextInput(
        label="Footer (opcional)",
        placeholder="Texto del pie del embed…",
        max_length=2048,
        required=False,
    )

    def __init__(self, channel: discord.TextChannel, thumbnail: Optional[str], ping: Optional[discord.Role]):
        super().__init__()
        self.channel   = channel
        self.thumbnail = thumbnail
        self.ping      = ping

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        # ── Parsear color ──────────────────────────────────────────────────────
        raw_color = (self.color.value or "7C3AED").strip().lstrip("#")
        try:
            color = int(raw_color, 16)
        except ValueError:
            color = 0x7C3AED

        # ── Construir embed ────────────────────────────────────────────────────
        embed = discord.Embed(
            title       = self.embed_title.value or None,
            description = self.description.value,
            color       = color,
        )

        # Banner (imagen grande al fondo del embed)
        if self.banner_url.value and self.banner_url.value.startswith("http"):
            embed.set_image(url=self.banner_url.value.strip())

        # Thumbnail (imagen pequeña arriba-derecha)
        if self.thumbnail and self.thumbnail.startswith("http"):
            embed.set_thumbnail(url=self.thumbnail.strip())

        # Footer
        if self.footer.value:
            guild = interaction.guild
            icon  = guild.icon.url if guild and guild.icon else None
            embed.set_footer(text=self.footer.value, icon_url=icon)

        # ── Enviar ─────────────────────────────────────────────────────────────
        try:
            content = self.ping.mention if self.ping else None
            msg = await self.channel.send(content=content, embed=embed)
            await interaction.followup.send(
                embed=discord.Embed(
                    title="✅ Embed enviado",
                    description=f"Puedes verlo en {self.channel.mention} → [ir al mensaje]({msg.jump_url})",
                    color=0x22C55E,
                ),
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Sin permisos",
                    description=f"El bot no puede enviar mensajes en {self.channel.mention}.",
                    color=0xEF4444,
                ),
                ephemeral=True,
            )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        logger.error("Error en EmbedModal", exc_info=True)
        await interaction.followup.send("❌ Error interno al crear el embed.", ephemeral=True)


# ──────────────────────────────────────────────────────────────────────────────
# Modal para editar un embed existente
# ──────────────────────────────────────────────────────────────────────────────

class EmbedEditModal(discord.ui.Modal, title="✏️ Editar Embed"):
    embed_title = discord.ui.TextInput(label="Título", max_length=256, required=False)
    description = discord.ui.TextInput(
        label="Descripción",
        style=discord.TextStyle.long,
        max_length=4000,
        required=True,
    )
    color = discord.ui.TextInput(label="Color (hex sin #)", max_length=6, required=False, default="7C3AED")
    banner_url = discord.ui.TextInput(label="URL de imagen / banner", required=False)
    footer = discord.ui.TextInput(label="Footer", max_length=2048, required=False)

    def __init__(self, message: discord.Message, thumbnail: Optional[str]):
        super().__init__()
        self.target_msg = message
        self.thumbnail  = thumbnail
        # Pre-rellenar con los valores actuales si hay un embed
        if message.embeds:
            e = message.embeds[0]
            if e.title:       self.embed_title.default = e.title
            if e.description: self.description.default = e.description[:4000]
            if e.color:       self.color.default = f"{e.color.value:06X}"
            if e.image:       self.banner_url.default = e.image.url
            if e.footer:      self.footer.default = e.footer.text

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        raw_color = (self.color.value or "7C3AED").strip().lstrip("#")
        try:
            color = int(raw_color, 16)
        except ValueError:
            color = 0x7C3AED

        embed = discord.Embed(
            title       = self.embed_title.value or None,
            description = self.description.value,
            color       = color,
        )
        if self.banner_url.value and self.banner_url.value.startswith("http"):
            embed.set_image(url=self.banner_url.value.strip())
        if self.thumbnail and self.thumbnail.startswith("http"):
            embed.set_thumbnail(url=self.thumbnail.strip())
        if self.footer.value:
            guild = interaction.guild
            icon  = guild.icon.url if guild and guild.icon else None
            embed.set_footer(text=self.footer.value, icon_url=icon)

        try:
            await self.target_msg.edit(embed=embed)
            await interaction.followup.send(
                embed=discord.Embed(title="✅ Embed editado", color=0x22C55E),
                ephemeral=True,
            )
        except discord.Forbidden:
            await interaction.followup.send("❌ No tengo permiso para editar ese mensaje.", ephemeral=True)


# ──────────────────────────────────────────────────────────────────────────────
# Cog
# ──────────────────────────────────────────────────────────────────────────────

class EmbedSenderCog(commands.Cog, name="embed_sender"):
    """Crea y envía embeds modernos personalizados."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    embed_group = app_commands.Group(
        name="embed",
        description="✨ Crea y administra embeds personalizados.",
    )

    # ── /embed crear ──────────────────────────────────────────────────────────

    @embed_group.command(name="crear", description="✨ Abre el editor para crear un embed moderno.")
    @app_commands.describe(
        canal="Canal donde se enviará el embed.",
        thumbnail="URL de imagen pequeña arriba a la derecha (opcional).",
        ping_rol="Rol a mencionar junto al embed (opcional).",
    )
    @ticket_admin_check()
    async def embed_crear(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        thumbnail: Optional[str] = None,
        ping_rol: Optional[discord.Role] = None,
    ) -> None:
        await interaction.response.send_modal(EmbedModal(canal, thumbnail, ping_rol))

    # ── /embed editar ─────────────────────────────────────────────────────────

    @embed_group.command(name="editar", description="✏️ Edita un embed existente por su URL de mensaje.")
    @app_commands.describe(
        url_mensaje="URL del mensaje que contiene el embed a editar.",
        thumbnail="Nueva URL de thumbnail (opcional).",
    )
    @ticket_admin_check()
    async def embed_editar(
        self,
        interaction: discord.Interaction,
        url_mensaje: str,
        thumbnail: Optional[str] = None,
    ) -> None:
        # Parsear URL de mensaje: https://discord.com/channels/GUILD/CHANNEL/MESSAGE
        try:
            parts = url_mensaje.strip().rstrip("/").split("/")
            channel_id = int(parts[-2])
            message_id = int(parts[-1])
        except (ValueError, IndexError):
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="❌ URL inválida",
                    description="Pega la URL del mensaje (clic derecho → Copiar enlace del mensaje).",
                    color=0xEF4444,
                ),
                ephemeral=True,
            )
            return

        channel = interaction.guild.get_channel(channel_id)
        if not channel:
            await interaction.response.send_message("❌ Canal no encontrado.", ephemeral=True)
            return
        try:
            msg = await channel.fetch_message(message_id)
        except (discord.NotFound, discord.Forbidden):
            await interaction.response.send_message("❌ Mensaje no encontrado o sin permiso para verlo.", ephemeral=True)
            return

        if msg.author.id != self.bot.user.id:
            await interaction.response.send_message("❌ Solo puedo editar mensajes que yo mismo haya enviado.", ephemeral=True)
            return

        await interaction.response.send_modal(EmbedEditModal(msg, thumbnail))

    # ── /embed anuncio ────────────────────────────────────────────────────────

    @embed_group.command(name="anuncio", description="📢 Envía un anuncio rápido con embed.")
    @app_commands.describe(
        canal="Canal donde se publicará el anuncio.",
        titulo="Título del anuncio.",
        mensaje="Cuerpo del anuncio.",
        color="Color hex sin # (ej: FF5733). Por defecto violeta.",
        banner="URL de imagen/banner.",
        ping_rol="Rol a mencionar (@everyone o un rol específico).",
    )
    @ticket_admin_check()
    async def embed_anuncio(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        titulo: str,
        mensaje: str,
        color: Optional[str] = "7C3AED",
        banner: Optional[str] = None,
        ping_rol: Optional[discord.Role] = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        raw = (color or "7C3AED").strip().lstrip("#")
        try:
            col = int(raw, 16)
        except ValueError:
            col = 0x7C3AED

        embed = discord.Embed(title=titulo, description=mensaje, color=col)
        embed.timestamp = discord.utils.utcnow()
        if banner and banner.startswith("http"):
            embed.set_image(url=banner.strip())
        if interaction.guild.icon:
            embed.set_footer(text=interaction.guild.name, icon_url=interaction.guild.icon.url)
        else:
            embed.set_footer(text=interaction.guild.name)

        try:
            content = ping_rol.mention if ping_rol else None
            msg = await canal.send(content=content, embed=embed)
            await interaction.followup.send(
                embed=discord.Embed(
                    title="✅ Anuncio publicado",
                    description=f"[Ver en {canal.mention}]({msg.jump_url})",
                    color=0x22C55E,
                )
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=discord.Embed(title="❌ Sin permisos en ese canal.", color=0xEF4444)
            )

    # ── Error handler ─────────────────────────────────────────────────────────

    async def cog_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        msg = "No tienes permisos para usar este comando." if isinstance(error, app_commands.CheckFailure) else str(error)
        embed = discord.Embed(title="❌ Error", description=msg, color=0xEF4444)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(EmbedSenderCog(bot))
