"""
cogs/commands.py — Todos los comandos Slash del sistema de tickets.
Estructura de grupos: /ticket <subcomando> y /ticket <grupo> <subcomando>
"""

import discord
from discord import app_commands
from discord.ext import commands

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.embeds import (
    build_panel_embed,
    build_config_embed,
    build_error_embed,
    build_success_embed,
)
from utils.permissions import ticket_admin_check


# ──────────────────────────────────────────────────────────────────────────────
# Helper para importar PanelView sin importación circular
# ──────────────────────────────────────────────────────────────────────────────

def _get_panel_view(bot, categories):
    from cogs.tickets import PanelView
    return PanelView(bot, categories)


# ──────────────────────────────────────────────────────────────────────────────
# Cog de comandos — GroupCog hace que todos los comandos sean bajo /ticket
# ──────────────────────────────────────────────────────────────────────────────

class TicketCommandsCog(commands.GroupCog, name="ticket"):
    """Comandos slash del sistema de tickets Latin Universe."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        super().__init__()

    # Subgrupos
    panel      = app_commands.Group(name="panel",      description="Gestión del panel de tickets")
    category   = app_commands.Group(name="category",   description="Gestión de categorías de tickets")
    logs       = app_commands.Group(name="logs",       description="Configuración de logs")
    admin_role = app_commands.Group(name="admin-role", description="Rol con acceso a todos los comandos del bot")

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket admin-role set
    # ──────────────────────────────────────────────────────────────────────────

    @admin_role.command(name="set", description="Asigna el rol que tendrá permisos en todos los comandos del bot")
    @app_commands.describe(rol="Rol que podrá gestionar el sistema de tickets completo")
    @app_commands.default_permissions(administrator=True)
    async def admin_role_set(self, interaction: discord.Interaction, rol: discord.Role) -> None:
        """Solo los administradores del servidor pueden asignar el rol admin del bot."""
        await interaction.response.defer(ephemeral=True)

        if not interaction.user.guild_permissions.administrator:
            await interaction.followup.send(
                embed=build_error_embed(
                    "Sin Permisos",
                    "Solo los administradores del servidor pueden configurar el rol admin del bot.",
                ),
                ephemeral=True,
            )
            return

        await self.bot.db.set_admin_role(interaction.guild_id, rol.id)
        await interaction.followup.send(
            embed=build_success_embed(
                "Rol Admin Configurado",
                f"{rol.mention} ahora tiene acceso a **todos** los comandos del sistema de tickets.\n\n"
                f"Los miembros con este rol podrán usar `/ticket setup`, `/ticket panel`, "
                f"`/ticket category`, `/ticket logs` y más, sin necesitar ser administradores del servidor.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket admin-role remove
    # ──────────────────────────────────────────────────────────────────────────

    @admin_role.command(name="remove", description="Elimina el rol admin del bot (solo admins del servidor podrán usar los comandos)")
    @app_commands.default_permissions(administrator=True)
    async def admin_role_remove(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)

        if not interaction.user.guild_permissions.administrator:
            await interaction.followup.send(
                embed=build_error_embed("Sin Permisos", "Solo los administradores del servidor pueden hacer esto."),
                ephemeral=True,
            )
            return

        await self.bot.db.remove_admin_role(interaction.guild_id)
        await interaction.followup.send(
            embed=build_success_embed(
                "Rol Admin Eliminado",
                "Se eliminó el rol admin del bot. Ahora solo los administradores del servidor pueden usar los comandos.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket admin-role show
    # ──────────────────────────────────────────────────────────────────────────

    @admin_role.command(name="show", description="Muestra el rol admin configurado actualmente")
    async def admin_role_show(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        conf = await self.bot.db.get_guild_config(interaction.guild_id)
        role_id = conf.get("admin_role_id") if conf else None

        if role_id:
            role = interaction.guild.get_role(role_id)
            text = role.mention if role else f"`{role_id}` (rol eliminado)"
            embed = build_success_embed("Rol Admin del Bot", f"El rol configurado es: {text}")
        else:
            embed = discord.Embed(
                title="⚙️ Rol Admin del Bot",
                description="_No hay un rol admin configurado._\nSolo los administradores del servidor pueden usar los comandos.\n\nUsa `/ticket admin-role set @rol` para configurar uno.",
                color=discord.Color(0x5865F2),
            )
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket setup
    # ──────────────────────────────────────────────────────────────────────────

    @app_commands.command(name="setup", description="Configura el bot de tickets con las categorías predeterminadas")
    @ticket_admin_check()
    async def setup_cmd(self, interaction: discord.Interaction) -> None:
        """Inicializa la configuración del servidor con categorías predeterminadas."""
        await interaction.response.defer(ephemeral=True)

        # Categorías predeterminadas de Latin Universe
        default_categories = [
            ("🛠️ Soporte General",  "🛠️", "Necesitas ayuda con un problema general del servidor"),
            ("🚨 Reportar Usuario", "🚨", "Reporta a un usuario por comportamiento inadecuado"),
            ("🐞 Reportar Error",   "🐞", "Encontraste un error o bug en el servidor"),
            ("🤝 Alianzas",         "🤝", "Propuestas de alianza con otros servidores"),
            ("🎉 Eventos",          "🎉", "Consultas y propuestas relacionadas con eventos"),
            ("💎 Donaciones / VIP", "💎", "Información sobre donaciones y rangos VIP"),
            ("👑 Contactar Admin",  "👑", "Contacta directamente con la Administración"),
        ]

        created = 0
        for name, emoji, desc in default_categories:
            ok = await self.bot.db.create_category(
                guild_id=interaction.guild_id,
                category_name=name,
                emoji=emoji,
                description=desc,
            )
            if ok:
                created += 1

        await self.bot.db.upsert_panel_config(
            interaction.guild_id,
            title="🎫 Sistema de Tickets — Latin Universe",
            description=(
                "¿Necesitas ayuda? Selecciona una categoría del menú para abrir un ticket.\n"
                "Nuestro equipo te atenderá lo antes posible."
            ),
            footer="Latin Universe • Sistema de Tickets",
            color="5865F2",
        )

        await interaction.followup.send(
            embed=build_success_embed(
                "Configuración Completada",
                f"Se crearon **{created}** categorías predeterminadas.\n"
                "Usa `/ticket panel create` en un canal para enviar el panel.\n"
                "Usa `/ticket category add-role` para asignar roles a cada categoría.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket config
    # ──────────────────────────────────────────────────────────────────────────

    @app_commands.command(name="config", description="Muestra la configuración actual del sistema de tickets")
    @ticket_admin_check()
    async def config_cmd(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        panel = await self.bot.db.get_panel_config(interaction.guild_id)
        cats = await self.bot.db.get_categories(interaction.guild_id)
        guild_conf = await self.bot.db.get_guild_config(interaction.guild_id)
        embed = build_config_embed(interaction.guild, panel, cats, guild_conf)
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket reset
    # ──────────────────────────────────────────────────────────────────────────

    @app_commands.command(name="reset", description="⚠️ Elimina TODA la configuración del servidor")
    @ticket_admin_check()
    async def reset_cmd(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.reset_guild(interaction.guild_id)
        await interaction.followup.send(
            embed=build_success_embed(
                "Configuración Eliminada",
                "⚠️ Toda la configuración del servidor fue eliminada.\n"
                "Usa `/ticket setup` para empezar de nuevo.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket panel create
    # ──────────────────────────────────────────────────────────────────────────

    @panel.command(name="create", description="Envía el panel de tickets en el canal actual")
    @app_commands.describe(
        titulo="Título del embed",
        descripcion="Descripción del embed",
        color="Color del embed en hexadecimal (ej: 5865F2)",
        banner="URL del banner/imagen grande del embed",
        icono="URL del icono/thumbnail del embed",
        footer="Texto del pie del embed",
    )
    @ticket_admin_check()
    async def panel_create(
        self,
        interaction: discord.Interaction,
        titulo: str = None,
        descripcion: str = None,
        color: str = None,
        banner: str = None,
        icono: str = None,
        footer: str = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        update_fields = {}
        if titulo:      update_fields["title"]       = titulo
        if descripcion: update_fields["description"] = descripcion
        if color:       update_fields["color"]       = color.lstrip("#")
        if banner:      update_fields["banner"]      = banner
        if icono:       update_fields["icon"]        = icono
        if footer:      update_fields["footer"]      = footer

        if update_fields:
            await self.bot.db.upsert_panel_config(interaction.guild_id, **update_fields)

        config = await self.bot.db.get_panel_config(interaction.guild_id)
        if not config:
            await self.bot.db.upsert_panel_config(
                interaction.guild_id,
                title="🎫 Sistema de Tickets — Latin Universe",
                description="Selecciona una categoría del menú para abrir un ticket.",
                footer="Latin Universe • Sistema de Tickets",
                color="5865F2",
            )
            config = await self.bot.db.get_panel_config(interaction.guild_id)

        categories = await self.bot.db.get_categories(interaction.guild_id)
        if not categories:
            await interaction.followup.send(
                embed=build_error_embed(
                    "Sin Categorías",
                    "No hay categorías configuradas. Usa `/ticket setup` o `/ticket category create` primero.",
                ),
                ephemeral=True,
            )
            return

        embed = build_panel_embed(config)
        view = _get_panel_view(self.bot, categories)
        msg = await interaction.channel.send(embed=embed, view=view)

        await self.bot.db.upsert_panel_config(
            interaction.guild_id,
            channel_id=interaction.channel_id,
            message_id=msg.id,
        )

        await interaction.followup.send(
            embed=build_success_embed("Panel Enviado", f"El panel fue enviado en {interaction.channel.mention}."),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket panel edit
    # ──────────────────────────────────────────────────────────────────────────

    @panel.command(name="edit", description="Edita el panel de tickets ya enviado")
    @app_commands.describe(
        titulo="Nuevo título del embed",
        descripcion="Nueva descripción del embed",
        color="Nuevo color en hexadecimal",
        banner="Nueva URL del banner",
        icono="Nueva URL del icono",
        footer="Nuevo texto del pie",
    )
    @ticket_admin_check()
    async def panel_edit(
        self,
        interaction: discord.Interaction,
        titulo: str = None,
        descripcion: str = None,
        color: str = None,
        banner: str = None,
        icono: str = None,
        footer: str = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        config = await self.bot.db.get_panel_config(interaction.guild_id)
        if not config or not config.get("message_id"):
            await interaction.followup.send(
                embed=build_error_embed("Panel no encontrado", "Primero usa `/ticket panel create`."),
                ephemeral=True,
            )
            return

        update_fields = {}
        if titulo:      update_fields["title"]       = titulo
        if descripcion: update_fields["description"] = descripcion
        if color:       update_fields["color"]       = color.lstrip("#")
        if banner:      update_fields["banner"]      = banner
        if icono:       update_fields["icon"]        = icono
        if footer:      update_fields["footer"]      = footer

        if update_fields:
            await self.bot.db.upsert_panel_config(interaction.guild_id, **update_fields)

        config = await self.bot.db.get_panel_config(interaction.guild_id)
        categories = await self.bot.db.get_categories(interaction.guild_id)

        try:
            channel = interaction.guild.get_channel(config["channel_id"])
            if not isinstance(channel, discord.TextChannel):
                raise discord.NotFound(None, None)
            message = await channel.fetch_message(config["message_id"])
            embed = build_panel_embed(config)
            view = _get_panel_view(self.bot, categories)
            await message.edit(embed=embed, view=view)
            await interaction.followup.send(
                embed=build_success_embed("Panel Actualizado", "El panel fue editado correctamente."),
                ephemeral=True,
            )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException) as e:
            await interaction.followup.send(
                embed=build_error_embed("Error al Editar", f"No se pudo editar el panel: {e}"),
                ephemeral=True,
            )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category create
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="create", description="Crea una nueva categoría de tickets")
    @app_commands.describe(
        nombre="Nombre de la categoría",
        emoji="Emoji para identificar la categoría",
        descripcion="Descripción mostrada en el dropdown",
    )
    @ticket_admin_check()
    async def category_create(
        self,
        interaction: discord.Interaction,
        nombre: str,
        emoji: str,
        descripcion: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        ok = await self.bot.db.create_category(
            guild_id=interaction.guild_id,
            category_name=nombre,
            emoji=emoji,
            description=descripcion,
        )
        if not ok:
            await interaction.followup.send(
                embed=build_error_embed("Ya Existe", f"Ya existe una categoría llamada **{nombre}**."),
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            embed=build_success_embed(
                "Categoría Creada",
                f"{emoji} **{nombre}** fue añadida.\n"
                "Recuerda asignarle roles con `/ticket category add-role`.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category delete
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="delete", description="Elimina una categoría de tickets")
    @app_commands.describe(nombre="Nombre exacto de la categoría a eliminar")
    @ticket_admin_check()
    async def category_delete(self, interaction: discord.Interaction, nombre: str) -> None:
        await interaction.response.defer(ephemeral=True)
        ok = await self.bot.db.delete_category(interaction.guild_id, nombre)
        if not ok:
            await interaction.followup.send(
                embed=build_error_embed("No Encontrada", f"No existe la categoría **{nombre}**."),
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            embed=build_success_embed("Categoría Eliminada", f"La categoría **{nombre}** fue eliminada."),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category list
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="list", description="Lista todas las categorías de tickets del servidor")
    async def category_list(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        cats = await self.bot.db.get_categories(interaction.guild_id)

        if not cats:
            await interaction.followup.send(
                embed=build_error_embed("Sin Categorías", "No hay categorías configuradas."),
                ephemeral=True,
            )
            return

        embed = discord.Embed(title="📂 Categorías de Tickets", color=discord.Color(0x5865F2))
        for cat in cats:
            roles = await self.bot.db.get_roles(interaction.guild_id, cat["category_name"])
            role_text = " ".join(f"<@&{rid}>" for rid in roles) if roles else "_Sin roles_"
            discord_cat = (
                f"<#{cat['discord_category_id']}>" if cat.get("discord_category_id") else "_Sin categoría Discord_"
            )
            embed.add_field(
                name=f"{cat['emoji']} {cat['category_name']}",
                value=f"📝 {cat['description']}\n🛡️ Roles: {role_text}\n📁 Canal Discord: {discord_cat}",
                inline=False,
            )
        embed.set_footer(text="Latin Universe • Sistema de Tickets")
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category add-role
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="add-role", description="Añade un rol autorizado a una categoría")
    @app_commands.describe(nombre="Nombre exacto de la categoría", rol="Rol que podrá gestionar estos tickets")
    @ticket_admin_check()
    async def category_add_role(
        self, interaction: discord.Interaction, nombre: str, rol: discord.Role
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        cat = await self.bot.db.get_category(interaction.guild_id, nombre)
        if not cat:
            await interaction.followup.send(
                embed=build_error_embed("No Encontrada", f"No existe la categoría **{nombre}**."),
                ephemeral=True,
            )
            return

        ok = await self.bot.db.add_role(interaction.guild_id, nombre, rol.id)
        if not ok:
            await interaction.followup.send(
                embed=build_error_embed("Ya Asignado", f"{rol.mention} ya estaba asignado a esta categoría."),
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            embed=build_success_embed("Rol Añadido", f"{rol.mention} ahora puede gestionar tickets de **{nombre}**."),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category remove-role
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="remove-role", description="Elimina un rol de una categoría")
    @app_commands.describe(nombre="Nombre exacto de la categoría", rol="Rol a eliminar")
    @ticket_admin_check()
    async def category_remove_role(
        self, interaction: discord.Interaction, nombre: str, rol: discord.Role
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        ok = await self.bot.db.remove_role(interaction.guild_id, nombre, rol.id)
        if not ok:
            await interaction.followup.send(
                embed=build_error_embed("No Encontrado", f"{rol.mention} no estaba asignado a **{nombre}**."),
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            embed=build_success_embed("Rol Eliminado", f"{rol.mention} ya no tiene acceso a **{nombre}**."),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category roles
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="roles", description="Lista los roles autorizados de una categoría")
    @app_commands.describe(nombre="Nombre exacto de la categoría")
    async def category_roles(self, interaction: discord.Interaction, nombre: str) -> None:
        await interaction.response.defer(ephemeral=True)

        cat = await self.bot.db.get_category(interaction.guild_id, nombre)
        if not cat:
            await interaction.followup.send(
                embed=build_error_embed("No Encontrada", f"No existe la categoría **{nombre}**."),
                ephemeral=True,
            )
            return

        role_ids = await self.bot.db.get_roles(interaction.guild_id, nombre)
        if not role_ids:
            await interaction.followup.send(
                embed=discord.Embed(
                    title=f"🛡️ Roles — {cat['emoji']} {nombre}",
                    description="_No hay roles configurados para esta categoría._",
                    color=discord.Color(0x5865F2),
                ),
                ephemeral=True,
            )
            return

        role_lines = [
            interaction.guild.get_role(rid).mention if interaction.guild.get_role(rid) else f"`{rid}` (eliminado)"
            for rid in role_ids
        ]
        embed = discord.Embed(
            title=f"🛡️ Roles — {cat['emoji']} {nombre}",
            description="\n".join(role_lines),
            color=discord.Color(0x5865F2),
        )
        embed.set_footer(text="Latin Universe • Sistema de Tickets")
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket category set
    # ──────────────────────────────────────────────────────────────────────────

    @category.command(name="set", description="Asigna la categoría de Discord donde se crearán los canales de tickets")
    @app_commands.describe(nombre="Nombre exacto de la categoría de tickets", categoria="Categoría de Discord destino")
    @ticket_admin_check()
    async def category_set(
        self, interaction: discord.Interaction, nombre: str, categoria: discord.CategoryChannel
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        ok = await self.bot.db.set_category_discord_channel(interaction.guild_id, nombre, categoria.id)
        if not ok:
            await interaction.followup.send(
                embed=build_error_embed("No Encontrada", f"No existe la categoría de tickets **{nombre}**."),
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            embed=build_success_embed(
                "Canal Asignado",
                f"Los tickets de **{nombre}** se crearán en la categoría **{categoria.name}**.",
            ),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket logs set
    # ──────────────────────────────────────────────────────────────────────────

    @logs.command(name="set", description="Establece el canal donde se enviarán los logs de tickets")
    @app_commands.describe(canal="Canal de texto para los logs")
    @ticket_admin_check()
    async def logs_set(self, interaction: discord.Interaction, canal: discord.TextChannel) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.set_logs_channel(interaction.guild_id, canal.id)
        await interaction.followup.send(
            embed=build_success_embed("Canal de Logs Configurado", f"Los logs de tickets se enviarán a {canal.mention}."),
            ephemeral=True,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # /ticket logs setup (alias)
    # ──────────────────────────────────────────────────────────────────────────

    @logs.command(name="setup", description="Configura el canal de logs (igual que /ticket logs set)")
    @app_commands.describe(canal="Canal de texto para los logs")
    @ticket_admin_check()
    async def logs_setup(self, interaction: discord.Interaction, canal: discord.TextChannel) -> None:
        await self.logs_set.callback(self, interaction, canal)

    # ──────────────────────────────────────────────────────────────────────────
    # Manejo de errores de check
    # ──────────────────────────────────────────────────────────────────────────

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, app_commands.CheckFailure):
            embed = build_error_embed("Sin Permisos", str(error))
            try:
                if interaction.response.is_done():
                    await interaction.followup.send(embed=embed, ephemeral=True)
                else:
                    await interaction.response.send_message(embed=embed, ephemeral=True)
            except Exception:
                pass
        else:
            raise error


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketCommandsCog(bot))
