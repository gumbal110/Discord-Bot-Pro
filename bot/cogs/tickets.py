"""
cogs/tickets.py — Núcleo del sistema de tickets: vistas persistentes,
creación de canales, reclamación y cierre de tickets.
"""

import asyncio
import discord
from discord.ext import commands
from typing import Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.embeds import (
    build_ticket_welcome_embed,
    build_claimed_embed,
    build_close_embed,
    build_error_embed,
)
from utils.permissions import has_ticket_permission


# ──────────────────────────────────────────────────────────────────────────────
# Vista de control del ticket (Reclamar + Cerrar)
# ──────────────────────────────────────────────────────────────────────────────

class TicketControlView(discord.ui.View):
    """
    Vista persistente con los botones de control de un ticket.
    Se restaura automáticamente al reiniciar el bot.
    """

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="📌 Reclamar Ticket",
        style=discord.ButtonStyle.primary,
        custom_id="ticket:claim",
    )
    async def claim_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        ticket = await self.bot.db.get_ticket_by_channel(interaction.channel_id)
        if not ticket:
            await interaction.followup.send(
                embed=build_error_embed("Error", "No se encontró información de este ticket."),
                ephemeral=True,
            )
            return

        if ticket["status"] != "open":
            await interaction.followup.send(
                embed=build_error_embed("Ticket Cerrado", "Este ticket ya fue cerrado."),
                ephemeral=True,
            )
            return

        if ticket["claimed_by"]:
            claimer = interaction.guild.get_member(ticket["claimed_by"])
            name = claimer.mention if claimer else f"<@{ticket['claimed_by']}>"
            await interaction.followup.send(
                embed=build_error_embed("Ya Reclamado", f"Este ticket ya fue reclamado por {name}."),
                ephemeral=True,
            )
            return

        # Verificar que el usuario tiene el rol autorizado
        if not await has_ticket_permission(interaction.user, ticket["category"], self.bot.db):
            await interaction.followup.send(
                embed=build_error_embed(
                    "Sin Permisos",
                    "No tienes un rol autorizado para reclamar tickets de esta categoría.",
                ),
                ephemeral=True,
            )
            return

        # Reclamar en DB
        await self.bot.db.claim_ticket(interaction.channel_id, interaction.user.id)

        # Notificar en el canal
        await interaction.channel.send(embed=build_claimed_embed(interaction.user))

        await interaction.followup.send(
            embed=discord.Embed(
                description="✅ Has reclamado el ticket correctamente.",
                color=discord.Color(0x57F287),
            ),
            ephemeral=True,
        )

        # Enviar log
        ticket["claimed_by"] = interaction.user.id
        logs_cog = self.bot.get_cog("LogsCog")
        if logs_cog:
            await logs_cog.send_log(
                interaction.guild, "claim", ticket, actor=interaction.user
            )

    @discord.ui.button(
        label="🔒 Cerrar Ticket",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:close",
    )
    async def close_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        ticket = await self.bot.db.get_ticket_by_channel(interaction.channel_id)
        if not ticket:
            await interaction.followup.send(
                embed=build_error_embed("Error", "No se encontró información de este ticket."),
                ephemeral=True,
            )
            return

        if ticket["status"] != "open":
            await interaction.followup.send(
                embed=build_error_embed("Ya Cerrado", "Este ticket ya fue cerrado anteriormente."),
                ephemeral=True,
            )
            return

        # El usuario puede cerrar si: es el creador del ticket O tiene rol autorizado
        is_owner = interaction.user.id == ticket["user_id"]
        has_perm = await has_ticket_permission(interaction.user, ticket["category"], self.bot.db)

        if not is_owner and not has_perm:
            await interaction.followup.send(
                embed=build_error_embed(
                    "Sin Permisos",
                    "Solo el creador del ticket o un miembro del equipo puede cerrarlo.",
                ),
                ephemeral=True,
            )
            return

        # Actualizar DB
        await self.bot.db.close_ticket(interaction.channel_id)

        # Enviar embed de cierre en el canal
        await interaction.channel.send(embed=build_close_embed(interaction.user))
        await interaction.followup.send(
            embed=discord.Embed(
                description="🔒 Cerrando ticket...",
                color=discord.Color(0xED4245),
            ),
            ephemeral=True,
        )

        # Enviar log antes de eliminar el canal
        logs_cog = self.bot.get_cog("LogsCog")
        if logs_cog:
            updated_ticket = await self.bot.db.get_ticket_by_channel(interaction.channel_id)
            await logs_cog.send_log(
                interaction.guild, "close",
                updated_ticket or ticket,
                actor=interaction.user,
            )

        # Esperar 5 segundos y eliminar el canal
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason="Ticket cerrado por el sistema.")
        except discord.Forbidden:
            pass
        except discord.HTTPException:
            pass


# ──────────────────────────────────────────────────────────────────────────────
# Select menu de categorías (panel principal)
# ──────────────────────────────────────────────────────────────────────────────

class CategorySelect(discord.ui.Select):
    """Menú desplegable con las categorías de tickets disponibles."""

    def __init__(self, bot: commands.Bot, categories: list[dict]):
        options = []
        for cat in categories[:25]:  # Discord permite máximo 25 opciones
            options.append(
                discord.SelectOption(
                    label=cat["category_name"],
                    emoji=cat["emoji"],
                    description=cat["description"][:100] if cat.get("description") else None,
                    value=cat["category_name"],
                )
            )

        super().__init__(
            placeholder="📂 Selecciona una categoría para abrir un ticket...",
            options=options,
            min_values=1,
            max_values=1,
            custom_id="ticket:select_category",
        )
        self.bot = bot

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        category_name = self.values[0]
        guild = interaction.guild
        member = interaction.user

        # Obtener datos de la categoría desde DB
        cat = await self.bot.db.get_category(guild.id, category_name)
        if not cat:
            await interaction.followup.send(
                embed=build_error_embed("Categoría no encontrada", "Esta categoría ya no existe."),
                ephemeral=True,
            )
            return

        # Comprobar si el usuario ya tiene un ticket abierto en esta categoría
        existing = await self.bot.db.get_open_ticket_by_user(guild.id, member.id, category_name)
        if existing:
            await interaction.followup.send(
                embed=build_error_embed(
                    "Ticket Existente",
                    f"Ya tienes un ticket abierto en **{cat['emoji']} {category_name}**: <#{existing['channel_id']}>",
                ),
                ephemeral=True,
            )
            return

        # Obtener roles autorizados para la categoría
        role_ids = await self.bot.db.get_roles(guild.id, category_name)
        authorized_roles = [guild.get_role(rid) for rid in role_ids if guild.get_role(rid)]

        # Determinar la categoría de Discord donde crear el canal
        discord_category: Optional[discord.CategoryChannel] = None
        if cat.get("discord_category_id"):
            discord_category = guild.get_channel(cat["discord_category_id"])
            if not isinstance(discord_category, discord.CategoryChannel):
                discord_category = None

        # Construir nombre del canal (slugify básico)
        username_slug = member.display_name.lower().replace(" ", "-")[:20]
        cat_slug = category_name.lower().replace(" ", "-")[:20]
        channel_name = f"ticket-{cat_slug}-{username_slug}"

        # Permisos del canal
        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                manage_messages=True,
                manage_channels=True,
                read_message_history=True,
            ),
        }

        # Añadir roles autorizados
        for role in authorized_roles:
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    manage_messages=True,
                    read_message_history=True,
                    attach_files=True,
                )

        # Crear el canal
        try:
            channel = await guild.create_text_channel(
                name=channel_name,
                category=discord_category,
                overwrites=overwrites,
                topic=f"Ticket de {member.display_name} | Categoría: {category_name}",
                reason=f"Ticket abierto por {member} — {category_name}",
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=build_error_embed(
                    "Sin Permisos",
                    "El bot no tiene permisos para crear canales en este servidor.",
                ),
                ephemeral=True,
            )
            return
        except discord.HTTPException as e:
            await interaction.followup.send(
                embed=build_error_embed("Error de Discord", f"No se pudo crear el canal: {e}"),
                ephemeral=True,
            )
            return

        # Registrar en DB
        ticket_id = await self.bot.db.create_ticket(
            guild_id=guild.id,
            user_id=member.id,
            channel_id=channel.id,
            category=category_name,
        )

        # Obtener el ticket creado para logs
        ticket = await self.bot.db.get_ticket_by_channel(channel.id)

        # Enviar mensaje de bienvenida + botones de control
        control_view = TicketControlView(self.bot)
        welcome_embed = build_ticket_welcome_embed(
            member, category_name, cat["emoji"], ticket_id
        )

        # Mención de roles autorizados para notificarlos
        role_mentions = " ".join(r.mention for r in authorized_roles if r)
        content = f"{member.mention}"
        if role_mentions:
            content += f" {role_mentions}"

        await channel.send(
            content=content,
            embed=welcome_embed,
            view=control_view,
        )

        # Confirmar al usuario
        await interaction.followup.send(
            embed=discord.Embed(
                title="✅ Ticket Creado",
                description=f"Tu ticket fue creado en {channel.mention}.\nUn agente te atenderá pronto.",
                color=discord.Color(0x57F287),
            ),
            ephemeral=True,
        )

        # Log de creación
        logs_cog = self.bot.get_cog("LogsCog")
        if logs_cog and ticket:
            await logs_cog.send_log(guild, "create", ticket, actor=member)


class PanelView(discord.ui.View):
    """Vista del panel principal con el select menu de categorías."""

    def __init__(self, bot: commands.Bot, categories: list[dict]):
        super().__init__(timeout=None)
        if categories:
            self.add_item(CategorySelect(bot, categories))


# ──────────────────────────────────────────────────────────────────────────────
# Cog principal
# ──────────────────────────────────────────────────────────────────────────────

class TicketsCog(commands.Cog):
    """Cog principal del sistema de tickets."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def restore_panel_views(self) -> None:
        """
        Al iniciar el bot, re-edita todos los mensajes de panel guardados
        para restaurar los select menus con las categorías actuales.
        """
        panels = await self.bot.db.get_all_panels()
        for panel in panels:
            guild_id = panel["guild_id"]
            channel_id = panel.get("channel_id")
            message_id = panel.get("message_id")
            if not channel_id or not message_id:
                continue

            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue

            channel = guild.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel):
                continue

            categories = await self.bot.db.get_categories(guild_id)
            if not categories:
                continue

            try:
                message = await channel.fetch_message(message_id)
                view = PanelView(self.bot, categories)
                await message.edit(view=view)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass  # El mensaje fue eliminado o no hay permisos

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        # Restaurar views de panel existentes
        await self.restore_panel_views()
        # Registrar view persistente de control (claim/close)
        self.bot.add_view(TicketControlView(self.bot))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketsCog(bot))
