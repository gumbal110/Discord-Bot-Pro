"""
utils/permissions.py — Comprobaciones de permisos para el sistema de tickets.
Solo los roles autorizados pueden reclamar/cerrar/gestionar tickets.
"""

import discord
from discord import app_commands
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from database.sqlite import Database


async def has_ticket_permission(
    member: discord.Member,
    category: str,
    db: "Database",
) -> bool:
    """
    Devuelve True si el miembro tiene algún rol autorizado para la categoría dada.
    Los administradores del servidor NO tienen acceso automático si no están en la lista.
    """
    role_ids = await db.get_roles(member.guild.id, category)
    if not role_ids:
        # Si no hay roles configurados, solo administradores del servidor pueden acceder
        return member.guild_permissions.administrator

    member_role_ids = {role.id for role in member.roles}
    return bool(member_role_ids & set(role_ids))


def is_admin(member: discord.Member) -> bool:
    """Devuelve True si el miembro tiene permisos de administrador."""
    return member.guild_permissions.administrator


async def is_ticket_admin(interaction: discord.Interaction) -> bool:
    """
    Check personalizado para comandos de administración del bot.
    Devuelve True si el usuario es administrador del servidor O tiene el rol admin del bot.
    """
    if not isinstance(interaction.user, discord.Member):
        return False

    # Administradores del servidor siempre tienen acceso
    if interaction.user.guild_permissions.administrator:
        return True

    # Verificar el rol de admin configurado en la DB
    db = interaction.client.db
    conf = await db.get_guild_config(interaction.guild_id)
    if conf and conf.get("admin_role_id"):
        member_role_ids = {r.id for r in interaction.user.roles}
        return conf["admin_role_id"] in member_role_ids

    return False


def ticket_admin_check():
    """Decorador de check para comandos de administración del bot de tickets."""
    async def predicate(interaction: discord.Interaction) -> bool:
        result = await is_ticket_admin(interaction)
        if not result:
            raise app_commands.CheckFailure(
                "No tienes permisos para usar este comando. "
                "Necesitas ser administrador del servidor o tener el rol configurado con `/ticket admin-role set`."
            )
        return True
    return app_commands.check(predicate)


async def can_manage_ticket(
    interaction: discord.Interaction,
    ticket: dict,
    db: "Database",
) -> bool:
    """
    Verifica si el usuario puede gestionar (reclamar/cerrar) un ticket.
    Requiere: rol autorizado en la categoría del ticket.
    """
    if not isinstance(interaction.user, discord.Member):
        return False
    return await has_ticket_permission(interaction.user, ticket["category"], db)
