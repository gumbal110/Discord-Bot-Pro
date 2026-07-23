"""
cogs/welcome.py — Sistema de bienvenida con tarjeta generada y comandos /welcome.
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
from utils.welcome_card import generate_welcome_card

logger = logging.getLogger("LatinUniverseBot")


# ──────────────────────────────────────────────────────────────────────────────
# Cog
# ──────────────────────────────────────────────────────────────────────────────

class WelcomeCog(commands.Cog, name="welcome"):
    """Gestiona la bienvenida automática de nuevos miembros."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ── Grupo de comandos /welcome ─────────────────────────────────────────────
    welcome_group = app_commands.Group(
        name="welcome",
        description="⚙️ Configura el sistema de bienvenida del servidor.",
    )

    # ── Grupo de comandos /autorol ─────────────────────────────────────────────
    autorole_group = app_commands.Group(
        name="autorol",
        description="🎭 Configura el rol automático que se asigna al entrar al servidor.",
    )

    @autorole_group.command(name="set", description="✅ Establece el rol automático al entrar.")
    @app_commands.describe(rol="Rol que se asignará a cada nuevo miembro.")
    @ticket_admin_check()
    async def autorole_set(self, interaction: discord.Interaction, rol: discord.Role) -> None:
        await interaction.response.defer(ephemeral=True)
        if rol.managed or rol.is_bot_managed() or rol >= interaction.guild.me.top_role:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Rol no válido",
                    description="No puedo asignar ese rol. Asegúrate de que mi rol esté por encima de él.",
                    color=0xEF4444,
                )
            )
            return
        await self.bot.db.set_autorole(interaction.guild_id, rol.id)
        await interaction.followup.send(
            embed=discord.Embed(
                title="✅ Auto-rol configurado",
                description=f"Cada nuevo miembro recibirá automáticamente el rol {rol.mention}.",
                color=0x22C55E,
            )
        )

    @autorole_group.command(name="quitar", description="🔕 Desactiva el rol automático.")
    @ticket_admin_check()
    async def autorole_quitar(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.remove_autorole(interaction.guild_id)
        await interaction.followup.send(
            embed=discord.Embed(title="✅ Auto-rol desactivado", color=0x22C55E)
        )

    @autorole_group.command(name="ver", description="👁️ Muestra el rol automático actual.")
    @ticket_admin_check()
    async def autorole_ver(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        role_id = await self.bot.db.get_autorole(interaction.guild_id)
        if role_id:
            role = interaction.guild.get_role(role_id)
            desc = f"Auto-rol activo: {role.mention}" if role else f"Rol `{role_id}` (ya no existe en el servidor)"
            color = 0x22C55E if role else 0xF59E0B
        else:
            desc  = "No hay auto-rol configurado. Usa `/autorol set @rol` para activarlo."
            color = 0xF59E0B
        await interaction.followup.send(
            embed=discord.Embed(title="🎭 Auto-rol", description=desc, color=color)
        )

    # ── Evento on_member_join ─────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        """Asigna auto-rol y envía la tarjeta de bienvenida cuando alguien entra."""
        db = self.bot.db

        # ── Auto-rol ──────────────────────────────────────────────────────────
        autorole_id = await db.get_autorole(member.guild.id)
        if autorole_id:
            role = member.guild.get_role(autorole_id)
            if role:
                try:
                    await member.add_roles(role, reason="Auto-rol automático al entrar")
                    logger.info(f"Auto-rol '{role.name}' asignado a {member}")
                except discord.Forbidden:
                    logger.warning(f"Sin permisos para asignar auto-rol '{role.name}' a {member}")
                except Exception as e:
                    logger.error(f"Error asignando auto-rol: {e}", exc_info=True)

        # ── Bienvenida ────────────────────────────────────────────────────────
        cfg = await db.get_welcome_config(member.guild.id)

        if not cfg or not cfg.get("enabled") or not cfg.get("channel_id"):
            return

        channel = member.guild.get_channel(cfg["channel_id"])
        if not channel or not isinstance(channel, discord.TextChannel):
            return

        perms = channel.permissions_for(member.guild.me)
        if not (perms.send_messages and perms.attach_files and perms.embed_links):
            logger.warning(f"Sin permisos para enviar bienvenida en #{channel.name}")
            return

        try:
            # Generar tarjeta de imagen
            card_file = await generate_welcome_card(member, cfg.get("banner_url"))

            # Mensaje personalizado
            msg = cfg.get("message") or "¡Gracias por unirte! Lee las reglas y pásatela bien. 🎉"

            # Embed principal
            embed = discord.Embed(
                description=(
                    f"## 👋 ¡Hola, {member.mention}!\n"
                    f"{msg}"
                ),
                color=0x7C3AED,
            )
            embed.set_image(url="attachment://welcome.png")
            embed.add_field(
                name="📅 Cuenta creada",
                value=discord.utils.format_dt(member.created_at, style="R"),
                inline=True,
            )
            embed.add_field(
                name="👥 Total de miembros",
                value=f"`{member.guild.member_count:,}`",
                inline=True,
            )
            if member.guild.icon:
                embed.set_footer(
                    text=member.guild.name,
                    icon_url=member.guild.icon.url,
                )
            else:
                embed.set_footer(text=member.guild.name)

            await channel.send(
                content=member.mention,
                embed=embed,
                file=card_file,
            )

        except Exception as e:
            logger.error(f"Error enviando bienvenida para {member}: {e}", exc_info=True)

    # ── /welcome canal ────────────────────────────────────────────────────────

    @welcome_group.command(name="canal", description="📢 Establece el canal de bienvenida.")
    @app_commands.describe(canal="Canal donde se enviarán los mensajes de bienvenida.")
    @ticket_admin_check()
    async def welcome_canal(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.set_welcome_config(interaction.guild_id, channel_id=canal.id, enabled=1)
        embed = discord.Embed(
            title="✅ Canal configurado",
            description=f"Los mensajes de bienvenida se enviarán en {canal.mention}.",
            color=0x22C55E,
        )
        await interaction.followup.send(embed=embed)

    # ── /welcome banner ───────────────────────────────────────────────────────

    @welcome_group.command(name="banner", description="🖼️ Establece una imagen de fondo para la tarjeta.")
    @app_commands.describe(url="URL de la imagen de fondo (PNG/JPG). Deja vacío para usar el degradado por defecto.")
    @ticket_admin_check()
    async def welcome_banner(
        self,
        interaction: discord.Interaction,
        url: Optional[str] = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.set_welcome_config(interaction.guild_id, banner_url=url)
        if url:
            desc = f"Fondo personalizado aplicado:\n`{url}`"
        else:
            desc = "Se usará el degradado por defecto (violeta → azul)."
        embed = discord.Embed(title="✅ Banner actualizado", description=desc, color=0x22C55E)
        await interaction.followup.send(embed=embed)

    # ── /welcome mensaje ──────────────────────────────────────────────────────

    @welcome_group.command(name="mensaje", description="✏️ Personaliza el texto de bienvenida.")
    @app_commands.describe(texto="Mensaje que aparecerá bajo el saludo. Soporta {user} y {server}.")
    @ticket_admin_check()
    async def welcome_mensaje(
        self,
        interaction: discord.Interaction,
        texto: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        # Sustituir placeholders
        texto = texto.replace("{user}", interaction.user.mention).replace("{server}", interaction.guild.name)
        await self.bot.db.set_welcome_config(interaction.guild_id, message=texto)
        embed = discord.Embed(
            title="✅ Mensaje actualizado",
            description=f"**Nuevo mensaje:**\n{texto}",
            color=0x22C55E,
        )
        await interaction.followup.send(embed=embed)

    # ── /welcome test ─────────────────────────────────────────────────────────

    @welcome_group.command(name="test", description="🧪 Envía una bienvenida de prueba contigo como miembro.")
    @ticket_admin_check()
    async def welcome_test(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        cfg = await self.bot.db.get_welcome_config(interaction.guild_id)

        if not cfg or not cfg.get("channel_id"):
            embed = discord.Embed(
                title="⚠️ Sin canal configurado",
                description="Primero establece un canal con `/welcome canal #canal`.",
                color=0xF59E0B,
            )
            await interaction.followup.send(embed=embed)
            return

        channel = interaction.guild.get_channel(cfg["channel_id"])
        if not channel:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Canal no encontrado",
                    description="El canal configurado ya no existe. Usa `/welcome canal` de nuevo.",
                    color=0xEF4444,
                ),
            )
            return

        # Simular on_member_join con el usuario actual
        member = interaction.user
        try:
            card_file = await generate_welcome_card(member, cfg.get("banner_url"))
            msg = cfg.get("message") or "¡Gracias por unirte! Lee las reglas y pásatela bien. 🎉"
            embed = discord.Embed(
                description=(
                    f"## 👋 ¡Hola, {member.mention}!\n"
                    f"{msg}"
                ),
                color=0x7C3AED,
            )
            embed.set_image(url="attachment://welcome.png")
            embed.add_field(
                name="📅 Cuenta creada",
                value=discord.utils.format_dt(member.created_at, style="R"),
                inline=True,
            )
            embed.add_field(
                name="👥 Total de miembros",
                value=f"`{interaction.guild.member_count:,}`",
                inline=True,
            )
            if interaction.guild.icon:
                embed.set_footer(text=interaction.guild.name, icon_url=interaction.guild.icon.url)
            else:
                embed.set_footer(text=interaction.guild.name)

            await channel.send(content=member.mention, embed=embed, file=card_file)
            await interaction.followup.send(
                embed=discord.Embed(
                    title="✅ Prueba enviada",
                    description=f"Revisa {channel.mention}.",
                    color=0x22C55E,
                )
            )
        except Exception as e:
            logger.error(f"Error en welcome test: {e}", exc_info=True)
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Error al generar la tarjeta",
                    description=f"```{e}```",
                    color=0xEF4444,
                )
            )

    # ── /welcome ver ──────────────────────────────────────────────────────────

    @welcome_group.command(name="ver", description="👁️ Muestra la configuración actual de bienvenida.")
    @ticket_admin_check()
    async def welcome_ver(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        cfg = await self.bot.db.get_welcome_config(interaction.guild_id)

        embed = discord.Embed(title="🎉 Configuración de Bienvenida", color=0x7C3AED)

        if not cfg:
            embed.description = "No hay configuración guardada. Usa `/welcome canal` para empezar."
        else:
            canal = interaction.guild.get_channel(cfg.get("channel_id") or 0)
            embed.add_field(
                name="📢 Canal",
                value=canal.mention if canal else "`No configurado`",
                inline=True,
            )
            embed.add_field(
                name="🔔 Estado",
                value="`Activo ✅`" if cfg.get("enabled") else "`Desactivado ❌`",
                inline=True,
            )
            embed.add_field(
                name="🖼️ Banner",
                value=f"[Ver imagen]({cfg['banner_url']})" if cfg.get("banner_url") else "`Degradado por defecto`",
                inline=False,
            )
            embed.add_field(
                name="✏️ Mensaje",
                value=cfg.get("message") or "`Mensaje por defecto`",
                inline=False,
            )

        await interaction.followup.send(embed=embed)

    # ── /welcome desactivar ───────────────────────────────────────────────────

    @welcome_group.command(name="desactivar", description="🔕 Desactiva los mensajes de bienvenida.")
    @ticket_admin_check()
    async def welcome_desactivar(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.set_welcome_config(interaction.guild_id, enabled=0)
        embed = discord.Embed(
            title="🔕 Bienvenida desactivada",
            description="Los mensajes de bienvenida han sido desactivados. Usa `/welcome canal` para reactivarlos.",
            color=0xF59E0B,
        )
        await interaction.followup.send(embed=embed)

    # ── Error handler ─────────────────────────────────────────────────────────

    async def cog_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        msg = str(error)
        if isinstance(error, app_commands.CheckFailure):
            msg = "No tienes permisos para usar este comando."

        embed = discord.Embed(title="❌ Sin permisos", description=msg, color=0xEF4444)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(WelcomeCog(bot))
