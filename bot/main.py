"""
main.py — Punto de entrada del bot Latin Universe Tickets.
Inicializa la base de datos, carga los cogs y sincroniza los slash commands.
"""

import asyncio
import logging
import os
import sys

import discord
from discord.ext import commands

# Ajustar el path para imports relativos desde cualquier directorio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import DISCORD_TOKEN, BOT_PREFIX, DEV_GUILD_ID
from database.sqlite import Database

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("LatinUniverseBot")

# ── Cogs a cargar ──────────────────────────────────────────────────────────────
COGS = [
    "cogs.logs",
    "cogs.tickets",
    "cogs.commands",
    "cogs.welcome",
    "cogs.embed_sender",
    "cogs.verification",
]


# ──────────────────────────────────────────────────────────────────────────────
# Bot
# ──────────────────────────────────────────────────────────────────────────────

class LatinUniverseBot(commands.Bot):
    """Bot principal de Latin Universe."""

    def __init__(self):
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True  # Necesario para resolver miembros en el contexto de tickets

        super().__init__(
            command_prefix=BOT_PREFIX,
            intents=intents,
            help_command=None,  # Desactivar el comando help por defecto
        )

        self.db = Database()

    async def setup_hook(self) -> None:
        """Inicialización asíncrona: DB, cogs y sincronización de comandos."""
        # 1. Inicializar base de datos
        try:
            await self.db.init()
            logger.info("Base de datos inicializada correctamente.")
        except Exception as exc:
            logger.critical(
                "Error FATAL al inicializar la base de datos. El bot no puede arrancar.",
                exc_info=True,   # imprime el traceback completo en consola
            )
            raise SystemExit(1) from exc

        # 2. Cargar cogs
        for cog in COGS:
            try:
                await self.load_extension(cog)
                logger.info(f"Cog cargado: {cog}")
            except Exception as e:
                logger.error(f"Error al cargar cog {cog}: {e}", exc_info=True)

        # 3. Sincronizar slash commands
        if DEV_GUILD_ID:
            dev_guild = discord.Object(id=DEV_GUILD_ID)
            self.tree.copy_global_to(guild=dev_guild)
            await self.tree.sync(guild=dev_guild)
            logger.info(f"Comandos sincronizados en el servidor de desarrollo ({DEV_GUILD_ID}).")
        else:
            await self.tree.sync()
            logger.info("Comandos sincronizados globalmente (puede tardar hasta 1 hora en propagarse).")

    async def on_ready(self) -> None:
        """Evento cuando el bot está listo y conectado a Discord."""
        logger.info(f"Bot conectado como {self.user} (ID: {self.user.id})")
        logger.info(f"Servidores activos: {len(self.guilds)}")

        # Presencia del bot
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="los tickets de Latin Universe",
            ),
            status=discord.Status.online,
        )

    async def on_guild_join(self, guild: discord.Guild) -> None:
        """Cuando el bot entra a un nuevo servidor."""
        logger.info(f"Nuevo servidor: {guild.name} (ID: {guild.id})")

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        """Manejo global de errores de comandos legacy (no slash)."""
        if isinstance(error, commands.CommandNotFound):
            return  # Ignorar comandos no encontrados
        logger.error(f"Error en comando: {error}", exc_info=True)

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: discord.app_commands.AppCommandError,
    ) -> None:
        """Manejo global de errores en slash commands."""
        msg = str(error)

        if isinstance(error, discord.app_commands.MissingPermissions):
            msg = "No tienes los permisos necesarios para usar este comando."
        elif isinstance(error, discord.app_commands.BotMissingPermissions):
            msg = f"El bot necesita los siguientes permisos: `{', '.join(error.missing_permissions)}`"
        elif isinstance(error, discord.app_commands.CommandOnCooldown):
            msg = f"Espera {error.retry_after:.1f} segundos antes de usar este comando de nuevo."

        logger.error(f"Error en slash command: {error}", exc_info=True)

        embed = discord.Embed(
            title="❌ Error",
            description=msg,
            color=discord.Color.red(),
        )

        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass  # Evitar errores secundarios


# ──────────────────────────────────────────────────────────────────────────────
# Inicio
# ──────────────────────────────────────────────────────────────────────────────

async def main() -> None:
    if not DISCORD_TOKEN:
        logger.critical(
            "No se encontró el DISCORD_TOKEN. "
            "Configura la variable de entorno DISCORD_TOKEN y reinicia el bot."
        )
        return

    bot = LatinUniverseBot()
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
