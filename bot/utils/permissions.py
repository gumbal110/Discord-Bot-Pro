"""
utils/permissions.py — Comprobaciones de permisos para el sistema de tickets.
Solo los roles autorizados pueden reclamar/cerrar/gestionar tickets.
"""

import discord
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
