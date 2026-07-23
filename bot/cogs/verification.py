"""
cogs/verification.py — Panel de verificación interactivo con preguntas por DM.
Cada pregunta tiene opciones de selección múltiple; cada opción asigna un rol.
El panel y las preguntas son 100% editables vía slash commands.
"""

from __future__ import annotations

import asyncio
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
# Helpers de color
# ──────────────────────────────────────────────────────────────────────────────

def _parse_color(hex_str: Optional[str]) -> int:
    if not hex_str:
        return 0x7C3AED
    try:
        return int(hex_str.strip().lstrip("#"), 16)
    except ValueError:
        return 0x7C3AED


# ──────────────────────────────────────────────────────────────────────────────
# Select menú para cada pregunta (no persistente — vive solo en DMs de sesión)
# ──────────────────────────────────────────────────────────────────────────────

class QuestionSelect(discord.ui.Select):
    def __init__(self, cog: "VerificationCog", session: dict, question: dict, options: list[dict]):
        self.cog      = cog
        self.session  = session
        self.opts_map = {str(o["id"]): o for o in options}

        select_options = []
        for opt in options[:25]:
            so = discord.SelectOption(
                label=opt["option_label"][:100],
                value=str(opt["id"]),
            )
            if opt.get("option_emoji"):
                try:
                    so.emoji = opt["option_emoji"]
                except Exception:
                    pass
            select_options.append(so)

        super().__init__(
            placeholder="Selecciona tu respuesta…",
            options=select_options,
            min_values=1,
            max_values=1,
        )
        self.question = question

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        selected = self.opts_map[self.values[0]]

        # Asignar rol en el servidor
        guild  = self.cog.bot.get_guild(self.session["guild_id"])
        member = guild.get_member(interaction.user.id) if guild else None
        role_name = "?"

        if member and guild:
            role = guild.get_role(selected["role_id"])
            if role:
                role_name = role.name
                try:
                    await member.add_roles(role, reason="Verificación automática")
                    self.session["assigned_roles"].append(role.name)
                except discord.Forbidden:
                    logger.warning(f"Sin permisos para asignar rol {role.name} a {member}")
                except Exception as e:
                    logger.error(f"Error asignando rol: {e}")

        # Confirmar respuesta editando el mensaje
        self.disabled = True
        confirm_embed = discord.Embed(
            description=(
                f"✅ **Respuesta registrada:** {selected['option_label']}\n"
                f"🎭 **Rol asignado:** `{role_name}`"
            ),
            color=0x22C55E,
        )
        view = discord.ui.View()
        view.add_item(self)
        try:
            await interaction.message.edit(embed=confirm_embed, view=view)
        except Exception:
            pass

        # Breve pausa y siguiente pregunta
        await asyncio.sleep(1.2)
        await self.cog.send_next_question(interaction.user, self.session)


class QuestionView(discord.ui.View):
    def __init__(self, cog: "VerificationCog", session: dict, question: dict, options: list[dict]):
        super().__init__(timeout=120)
        self.add_item(QuestionSelect(cog, session, question, options))

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True


# ──────────────────────────────────────────────────────────────────────────────
# Botón de verificación persistente (vive en el panel del servidor)
# ──────────────────────────────────────────────────────────────────────────────

class VerifyButton(discord.ui.Button):
    def __init__(self, guild_id: int, label: str = "✅ Verificarme"):
        super().__init__(
            label=label,
            style=discord.ButtonStyle.success,
            custom_id=f"verify_start:{guild_id}",
            emoji="🔐",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        cog: VerificationCog = interaction.client.get_cog("verification")
        if not cog:
            return

        # Evitar sesiones duplicadas
        if interaction.user.id in cog.active_sessions:
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="⏳ Verificación en curso",
                    description="Ya tienes una verificación activa en tus DMs. Revisa tus mensajes privados.",
                    color=0xF59E0B,
                ),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            embed=discord.Embed(
                title="📨 Revisa tus DMs",
                description="Te he enviado un mensaje privado para iniciar la verificación.",
                color=0x7C3AED,
            ),
            ephemeral=True,
        )
        member = interaction.guild.get_member(interaction.user.id) or interaction.user
        await cog.start_verification(member)


class VerifyButtonView(discord.ui.View):
    def __init__(self, guild_id: int, label: str = "✅ Verificarme"):
        super().__init__(timeout=None)
        self.add_item(VerifyButton(guild_id, label))


# ──────────────────────────────────────────────────────────────────────────────
# Cog principal
# ──────────────────────────────────────────────────────────────────────────────

class VerificationCog(commands.Cog, name="verification"):
    """Sistema de verificación por DM con preguntas y asignación de roles."""

    def __init__(self, bot: commands.Bot):
        self.bot             = bot
        self.active_sessions: dict[int, dict] = {}  # user_id → session

    # ── Restaurar vistas al iniciar ────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        await self._restore_views()

    async def _restore_views(self) -> None:
        """Re-registra los VerifyButtonView persistentes de cada guild."""
        try:
            configs = await self.bot.db.get_all_verification_configs()
            for cfg in configs:
                if cfg.get("message_id") and cfg.get("enabled"):
                    label = cfg.get("button_label") or "✅ Verificarme"
                    view  = VerifyButtonView(cfg["guild_id"], label)
                    self.bot.add_view(view, message_id=cfg["message_id"])
            logger.info(f"Verificación: {len(configs)} panel(es) restaurado(s).")
        except Exception as e:
            logger.error(f"Error restaurando vistas de verificación: {e}", exc_info=True)

    # ── Lógica de sesión ───────────────────────────────────────────────────────

    async def start_verification(self, member: discord.Member | discord.User) -> None:
        guild_id = getattr(member, "guild", None)
        if guild_id is None:
            return
        guild_id = member.guild.id

        questions = await self.bot.db.get_questions(guild_id)
        if not questions:
            try:
                await member.send(
                    embed=discord.Embed(
                        title="⚠️ Sin preguntas",
                        description="El servidor aún no ha configurado preguntas de verificación.",
                        color=0xF59E0B,
                    )
                )
            except discord.Forbidden:
                pass
            return

        # Pre-cargar opciones de todas las preguntas
        enriched = []
        for q in questions:
            opts = await self.bot.db.get_options(q["id"])
            enriched.append({**q, "options": opts})

        session = {
            "guild_id":       guild_id,
            "user_id":        member.id,
            "questions":      enriched,
            "current_idx":    0,
            "assigned_roles": [],
        }
        self.active_sessions[member.id] = session

        # Embed de bienvenida a la verificación
        guild = self.bot.get_guild(guild_id)
        intro = discord.Embed(
            title="🔐 Proceso de Verificación",
            description=(
                f"¡Hola, {member.mention}! Bienvenido/a a **{guild.name if guild else 'el servidor'}**.\n\n"
                f"Responde las siguientes **{len(questions)} preguntas** para que podamos "
                f"asignarte los roles que mejor te representan.\n\n"
                f"⏱️ Tienes **2 minutos** por pregunta."
            ),
            color=0x7C3AED,
        )
        if guild and guild.icon:
            intro.set_thumbnail(url=guild.icon.url)
        intro.set_footer(text="Responde usando el menú desplegable de cada pregunta.")

        try:
            await member.send(embed=intro)
            await asyncio.sleep(1)
            await self.send_next_question(member, session)
        except discord.Forbidden:
            self.active_sessions.pop(member.id, None)
            logger.warning(f"No se pudo enviar DM a {member} para verificación.")

    async def send_next_question(self, user: discord.User | discord.Member, session: dict) -> None:
        idx       = session["current_idx"]
        questions = session["questions"]

        if idx >= len(questions):
            await self._finish_verification(user, session)
            return

        q    = questions[idx]
        opts = q.get("options", [])

        if not opts:
            # Sin opciones configuradas, saltar
            session["current_idx"] += 1
            await self.send_next_question(user, session)
            return

        embed = discord.Embed(
            title=f"❓ Pregunta {idx + 1} de {len(questions)}",
            description=f"**{q['question_text']}**",
            color=0x7C3AED,
        )
        embed.set_footer(text=f"Pregunta {idx + 1}/{len(questions)} • Tienes 2 minutos")

        view = QuestionView(self, session, q, opts)
        session["current_idx"] += 1

        try:
            await user.send(embed=embed, view=view)
        except discord.Forbidden:
            self.active_sessions.pop(user.id, None)

    async def _finish_verification(self, user: discord.User | discord.Member, session: dict) -> None:
        self.active_sessions.pop(user.id, None)

        roles_list = "\n".join(f"• `{r}`" for r in session["assigned_roles"]) or "_(ninguno asignado)_"
        embed = discord.Embed(
            title="✅ ¡Verificación completada!",
            description=(
                f"Has completado todas las preguntas.\n\n"
                f"**Roles asignados:**\n{roles_list}\n\n"
                f"¡Disfruta el servidor! 🎉"
            ),
            color=0x22C55E,
        )
        guild = self.bot.get_guild(session["guild_id"])
        if guild and guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        try:
            await user.send(embed=embed)
        except discord.Forbidden:
            pass

    # ──────────────────────────────────────────────────────────────────────────
    # Grupos de comandos
    # ──────────────────────────────────────────────────────────────────────────

    verificar_group  = app_commands.Group(name="verificar", description="🔐 Gestiona el sistema de verificación.")
    panel_group      = app_commands.Group(name="panel",     description="Panel de verificación.",         parent=verificar_group)
    pregunta_group   = app_commands.Group(name="pregunta",  description="Preguntas de verificación.",     parent=verificar_group)
    opcion_group     = app_commands.Group(name="opcion",    description="Opciones de cada pregunta.",     parent=verificar_group)

    # ── /verificar panel crear ─────────────────────────────────────────────────

    @panel_group.command(name="crear", description="📌 Crea el panel de verificación en un canal.")
    @app_commands.describe(
        canal="Canal donde se publicará el panel.",
        titulo="Título del embed del panel.",
        descripcion="Descripción del panel.",
        banner="URL de imagen/banner.",
        color="Color hex (sin #, ej: 7C3AED).",
        boton="Texto del botón de verificación.",
    )
    @ticket_admin_check()
    async def panel_crear(
        self,
        interaction: discord.Interaction,
        canal: discord.TextChannel,
        titulo: Optional[str]        = None,
        descripcion: Optional[str]   = None,
        banner: Optional[str]        = None,
        color: Optional[str]         = None,
        boton: Optional[str]         = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        guild_id = interaction.guild_id
        cfg = await self.bot.db.get_verification_config(guild_id) or {}

        final_title  = titulo      or cfg.get("title")       or "✅ Verificación"
        final_desc   = descripcion or cfg.get("description") or "Haz clic en el botón para iniciar el proceso de verificación y obtener tus roles."
        final_banner = banner      or cfg.get("banner_url")
        final_color  = _parse_color(color or cfg.get("color"))
        final_btn    = boton       or cfg.get("button_label") or "✅ Verificarme"

        embed = discord.Embed(title=final_title, description=final_desc, color=final_color)
        if final_banner:
            embed.set_image(url=final_banner)
        if interaction.guild.icon:
            embed.set_footer(text=interaction.guild.name, icon_url=interaction.guild.icon.url)

        view = VerifyButtonView(guild_id, final_btn)

        try:
            msg = await canal.send(embed=embed, view=view)
        except discord.Forbidden:
            await interaction.followup.send("❌ Sin permisos para enviar en ese canal.", ephemeral=True)
            return

        # Guardar en DB
        await self.bot.db.set_verification_config(
            guild_id,
            channel_id   = canal.id,
            message_id   = msg.id,
            title        = final_title,
            description  = final_desc,
            banner_url   = final_banner,
            color        = (color or cfg.get("color") or "7C3AED").lstrip("#"),
            button_label = final_btn,
            enabled      = 1,
        )

        # Registrar la view persistente
        self.bot.add_view(view, message_id=msg.id)

        await interaction.followup.send(
            embed=discord.Embed(
                title="✅ Panel creado",
                description=f"Panel publicado en {canal.mention} → [ver panel]({msg.jump_url})",
                color=0x22C55E,
            )
        )

    # ── /verificar panel editar ────────────────────────────────────────────────

    @panel_group.command(name="editar", description="✏️ Edita el panel de verificación existente.")
    @app_commands.describe(
        titulo="Nuevo título.",
        descripcion="Nueva descripción.",
        banner="Nueva URL de banner.",
        color="Nuevo color hex.",
        boton="Nuevo texto del botón.",
    )
    @ticket_admin_check()
    async def panel_editar(
        self,
        interaction: discord.Interaction,
        titulo: Optional[str]      = None,
        descripcion: Optional[str] = None,
        banner: Optional[str]      = None,
        color: Optional[str]       = None,
        boton: Optional[str]       = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        guild_id = interaction.guild_id
        cfg = await self.bot.db.get_verification_config(guild_id)

        if not cfg or not cfg.get("message_id"):
            await interaction.followup.send(
                embed=discord.Embed(
                    title="⚠️ Sin panel",
                    description="Primero crea el panel con `/verificar panel crear`.",
                    color=0xF59E0B,
                )
            )
            return

        updates: dict = {}
        if titulo:      updates["title"]        = titulo
        if descripcion: updates["description"]  = descripcion
        if banner:      updates["banner_url"]   = banner
        if color:       updates["color"]        = color.lstrip("#")
        if boton:       updates["button_label"] = boton

        if updates:
            await self.bot.db.set_verification_config(guild_id, **updates)

        cfg = await self.bot.db.get_verification_config(guild_id)

        channel = interaction.guild.get_channel(cfg["channel_id"])
        if not channel:
            await interaction.followup.send("❌ El canal del panel ya no existe.", ephemeral=True)
            return

        try:
            msg = await channel.fetch_message(cfg["message_id"])
        except (discord.NotFound, discord.Forbidden):
            await interaction.followup.send("❌ Mensaje del panel no encontrado.", ephemeral=True)
            return

        embed = discord.Embed(
            title       = cfg["title"],
            description = cfg["description"],
            color       = _parse_color(cfg.get("color")),
        )
        if cfg.get("banner_url"):
            embed.set_image(url=cfg["banner_url"])
        if interaction.guild.icon:
            embed.set_footer(text=interaction.guild.name, icon_url=interaction.guild.icon.url)

        new_view = VerifyButtonView(guild_id, cfg.get("button_label") or "✅ Verificarme")
        await msg.edit(embed=embed, view=new_view)
        self.bot.add_view(new_view, message_id=msg.id)

        await interaction.followup.send(
            embed=discord.Embed(title="✅ Panel actualizado", color=0x22C55E)
        )

    # ── /verificar pregunta añadir ─────────────────────────────────────────────

    @pregunta_group.command(name="añadir", description="➕ Añade o edita una pregunta de verificación.")
    @app_commands.describe(
        numero="Posición de la pregunta (1-10).",
        texto="Texto de la pregunta.",
    )
    @ticket_admin_check()
    async def pregunta_anyadir(
        self,
        interaction: discord.Interaction,
        numero: app_commands.Range[int, 1, 10],
        texto: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        q_id = await self.bot.db.upsert_question(interaction.guild_id, numero, texto)
        await interaction.followup.send(
            embed=discord.Embed(
                title="✅ Pregunta guardada",
                description=f"**Pregunta {numero}** (ID `{q_id}`):\n> {texto}",
                color=0x22C55E,
            )
        )

    # ── /verificar pregunta borrar ─────────────────────────────────────────────

    @pregunta_group.command(name="borrar", description="🗑️ Elimina una pregunta y sus opciones.")
    @app_commands.describe(numero="Número de la pregunta a eliminar.")
    @ticket_admin_check()
    async def pregunta_borrar(
        self,
        interaction: discord.Interaction,
        numero: app_commands.Range[int, 1, 10],
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        ok = await self.bot.db.delete_question(interaction.guild_id, numero)
        if ok:
            embed = discord.Embed(title="✅ Pregunta eliminada", description=f"Pregunta {numero} y sus opciones eliminadas.", color=0x22C55E)
        else:
            embed = discord.Embed(title="❌ No encontrada", description=f"No existe pregunta en la posición {numero}.", color=0xEF4444)
        await interaction.followup.send(embed=embed)

    # ── /verificar pregunta ver ────────────────────────────────────────────────

    @pregunta_group.command(name="ver", description="👁️ Muestra todas las preguntas y sus opciones.")
    @ticket_admin_check()
    async def pregunta_ver(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        questions = await self.bot.db.get_questions(interaction.guild_id)

        if not questions:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="📋 Sin preguntas",
                    description="No hay preguntas configuradas. Usa `/verificar pregunta añadir`.",
                    color=0xF59E0B,
                )
            )
            return

        embed = discord.Embed(title="📋 Preguntas de Verificación", color=0x7C3AED)
        for q in questions:
            opts = await self.bot.db.get_options(q["id"])
            if opts:
                lines = []
                for o in opts:
                    role = interaction.guild.get_role(o["role_id"])
                    role_str = role.mention if role else f"`ID:{o['role_id']}`"
                    emoji_str = f"{o['option_emoji']} " if o.get("option_emoji") else ""
                    lines.append(f"  `[{o['id']}]` {emoji_str}{o['option_label']} → {role_str}")
                opts_text = "\n".join(lines)
            else:
                opts_text = "  _(sin opciones — usa `/verificar opcion añadir`)_"

            embed.add_field(
                name=f"Pregunta {q['question_order']}: {q['question_text']}",
                value=opts_text,
                inline=False,
            )

        await interaction.followup.send(embed=embed)

    # ── /verificar opcion añadir ───────────────────────────────────────────────

    @opcion_group.command(name="añadir", description="➕ Añade una opción a una pregunta.")
    @app_commands.describe(
        numero_pregunta="Número de la pregunta.",
        etiqueta="Texto de la opción (máx 100 chars).",
        rol="Rol que se asignará si el usuario elige esta opción.",
        emoji="Emoji de la opción (opcional).",
    )
    @ticket_admin_check()
    async def opcion_anyadir(
        self,
        interaction: discord.Interaction,
        numero_pregunta: app_commands.Range[int, 1, 10],
        etiqueta: app_commands.Range[str, 1, 100],
        rol: discord.Role,
        emoji: Optional[str] = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True)

        q = await self.bot.db.get_question_by_order(interaction.guild_id, numero_pregunta)
        if not q:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Pregunta no encontrada",
                    description=f"No existe pregunta {numero_pregunta}. Créala primero con `/verificar pregunta añadir`.",
                    color=0xEF4444,
                )
            )
            return

        opts = await self.bot.db.get_options(q["id"])
        if len(opts) >= 25:
            await interaction.followup.send(
                embed=discord.Embed(
                    title="❌ Límite alcanzado",
                    description="Máximo 25 opciones por pregunta (límite de Discord).",
                    color=0xEF4444,
                )
            )
            return

        opt_id = await self.bot.db.add_option(q["id"], etiqueta, emoji, rol.id)
        emoji_str = f"{emoji} " if emoji else ""
        await interaction.followup.send(
            embed=discord.Embed(
                title="✅ Opción añadida",
                description=(
                    f"**Pregunta {numero_pregunta}:** {q['question_text']}\n"
                    f"**Opción `[{opt_id}]`:** {emoji_str}{etiqueta} → {rol.mention}"
                ),
                color=0x22C55E,
            )
        )

    # ── /verificar opcion borrar ───────────────────────────────────────────────

    @opcion_group.command(name="borrar", description="🗑️ Elimina una opción por su ID.")
    @app_commands.describe(opcion_id="ID de la opción (visible en `/verificar pregunta ver`).")
    @ticket_admin_check()
    async def opcion_borrar(
        self,
        interaction: discord.Interaction,
        opcion_id: int,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        ok = await self.bot.db.delete_option(opcion_id)
        if ok:
            embed = discord.Embed(title="✅ Opción eliminada", description=f"Opción `{opcion_id}` eliminada.", color=0x22C55E)
        else:
            embed = discord.Embed(title="❌ No encontrada", description=f"No existe opción con ID `{opcion_id}`.", color=0xEF4444)
        await interaction.followup.send(embed=embed)

    # ── /verificar ver ─────────────────────────────────────────────────────────

    @verificar_group.command(name="ver", description="👁️ Muestra la configuración completa del panel.")
    @ticket_admin_check()
    async def verificar_ver(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        cfg = await self.bot.db.get_verification_config(interaction.guild_id)

        embed = discord.Embed(title="🔐 Configuración de Verificación", color=0x7C3AED)
        if not cfg:
            embed.description = "Sin configuración. Usa `/verificar panel crear` para empezar."
        else:
            canal = interaction.guild.get_channel(cfg.get("channel_id") or 0)
            embed.add_field(name="📢 Canal",   value=canal.mention if canal else "`No configurado`", inline=True)
            embed.add_field(name="🔔 Estado",  value="`Activo ✅`" if cfg.get("enabled") else "`Desactivado ❌`", inline=True)
            embed.add_field(name="🔘 Botón",   value=f"`{cfg.get('button_label', '✅ Verificarme')}`", inline=True)
            embed.add_field(name="📝 Título",  value=cfg.get("title", "—"), inline=False)
            embed.add_field(name="🖼️ Banner",  value=f"[Ver]({cfg['banner_url']})" if cfg.get("banner_url") else "`Ninguno`", inline=True)
            questions = await self.bot.db.get_questions(interaction.guild_id)
            embed.add_field(name="❓ Preguntas", value=f"`{len(questions)}`", inline=True)

        await interaction.followup.send(embed=embed)

    # ── /verificar test ────────────────────────────────────────────────────────

    @verificar_group.command(name="test", description="🧪 Prueba el flujo de verificación en tus DMs.")
    @ticket_admin_check()
    async def verificar_test(self, interaction: discord.Interaction) -> None:
        if interaction.user.id in self.active_sessions:
            await interaction.response.send_message(
                "Ya tienes una sesión activa. Termínala o espera a que expire.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            embed=discord.Embed(
                title="📨 Revisa tus DMs",
                description="Iniciando flujo de verificación de prueba…",
                color=0x7C3AED,
            ),
            ephemeral=True,
        )
        await self.start_verification(interaction.user if not hasattr(interaction.user, "guild") else interaction.guild.get_member(interaction.user.id))

    # ── /verificar desactivar ──────────────────────────────────────────────────

    @verificar_group.command(name="desactivar", description="🔕 Desactiva el panel de verificación.")
    @ticket_admin_check()
    async def verificar_desactivar(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.db.set_verification_config(interaction.guild_id, enabled=0)
        await interaction.followup.send(
            embed=discord.Embed(title="🔕 Verificación desactivada", color=0xF59E0B)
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
    await bot.add_cog(VerificationCog(bot))
