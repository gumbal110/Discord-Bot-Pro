"""
cogs/logs.py — Sistema de logs de tickets.
Envía registros de eventos al canal configurado.
"""

import discord
from discord.ext import commands
from typing import Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.embeds import build_log_embed


class LogsCog(commands.Cog):
    """Gestiona el envío de logs de eventos de tickets."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def send_log(
        self,
        guild: discord.Guild,
        event: str,
        ticket: dict,
        actor: Optional[discord.Member] = None,
        extra: Optional[str] = None,
    ) -> None:
        """
        Envía un log al canal configurado.

        :param guild: El servidor de Discord.
        :param event: Tipo de evento: 'create', 'claim', 'close'.
        :param ticket: Diccionario del ticket desde la DB.
        :param actor: Miembro que realizó la acción (opcional).
        :param extra: Texto adicional para el embed (opcional).
        """
        db = self.bot.db
        conf = await db.get_guild_config(guild.id)
        if not conf or not conf.get("logs_channel_id"):
            return  # No hay canal de logs configurado

        channel = guild.get_channel(conf["logs_channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return  # Canal no encontrado o tipo incorrecto

        embed = build_log_embed(event, ticket, actor, extra)
        try:
            await channel.send(embed=embed)
        except discord.Forbidden:
            pass  # Sin permisos para enviar en ese canal
        except discord.HTTPException:
            pass  # Error de red u otro fallo de API


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LogsCog(bot))
