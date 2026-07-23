"""
database/sqlite.py — Capa de acceso a datos con aiosqlite.
Todas las operaciones son async y seguras para multi-guild.
"""

import aiosqlite
import asyncio
from datetime import datetime
from typing import Optional

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DATABASE_PATH


class Database:
    """Gestor de base de datos SQLite para el sistema de tickets."""

    def __init__(self, path: str = DATABASE_PATH):
        self.path = path
        self._lock = asyncio.Lock()

    # ──────────────────────────────────────────────────────────────────────────
    # Inicialización
    # ──────────────────────────────────────────────────────────────────────────

    async def init(self) -> None:
        """Crea las tablas si no existen y aplica PRAGMA de rendimiento."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA foreign_keys=ON")

            # ── Tabla: tickets ────────────────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id    INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    channel_id  INTEGER NOT NULL UNIQUE,
                    category    TEXT    NOT NULL,
                    claimed_by  INTEGER,
                    created_at  TEXT    NOT NULL,
                    closed_at   TEXT,
                    status      TEXT    NOT NULL DEFAULT 'open'
                )
            """)

            # ── Tabla: ticket_categories ──────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS ticket_categories (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id            INTEGER NOT NULL,
                    category_name       TEXT    NOT NULL,
                    emoji               TEXT    NOT NULL DEFAULT '🎫',
                    description         TEXT    NOT NULL DEFAULT 'Abre un ticket en esta categoría',
                    discord_category_id INTEGER,
                    UNIQUE(guild_id, category_name)
                )
            """)

            # ── Tabla: ticket_roles ───────────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS ticket_roles (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id        INTEGER NOT NULL,
                    ticket_category TEXT    NOT NULL,
                    role_id         INTEGER NOT NULL,
                    UNIQUE(guild_id, ticket_category, role_id)
                )
            """)

            # ── Tabla: panel_config ───────────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS panel_config (
                    guild_id    INTEGER PRIMARY KEY,
                    title       TEXT    NOT NULL DEFAULT '🎫 Sistema de Tickets',
                    description TEXT    NOT NULL DEFAULT 'Selecciona una categoría del menú para abrir un ticket.',
                    banner      TEXT,
                    icon        TEXT,
                    color       TEXT    NOT NULL DEFAULT '5865F2',
                    footer      TEXT    NOT NULL DEFAULT 'Latin Universe • Sistema de Tickets',
                    channel_id  INTEGER,
                    message_id  INTEGER
                )
            """)

            # ── Tabla: guild_config (logs, admin_role, etc.) ──────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guild_config (
                    guild_id         INTEGER PRIMARY KEY,
                    logs_channel_id  INTEGER,
                    admin_role_id    INTEGER
                )
            """)
            # Migración: añadir admin_role_id si la columna no existe (DBs antiguas)
            try:
                await db.execute("ALTER TABLE guild_config ADD COLUMN admin_role_id INTEGER")
                await db.commit()
            except Exception:
                pass  # La columna ya existe

            # ── Tabla: welcome_config ─────────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS welcome_config (
                    guild_id    INTEGER PRIMARY KEY,
                    channel_id  INTEGER,
                    banner_url  TEXT,
                    message     TEXT    NOT NULL DEFAULT '¡Gracias por unirte! Lee las reglas y pásatela bien. 🎉',
                    enabled     INTEGER NOT NULL DEFAULT 1
                )
            """)

            # ── Tabla: verification_config ────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS verification_config (
                    guild_id     INTEGER PRIMARY KEY,
                    channel_id   INTEGER,
                    message_id   INTEGER,
                    title        TEXT    NOT NULL DEFAULT '✅ Verificación',
                    description  TEXT    NOT NULL DEFAULT 'Haz clic en el botón para iniciar la verificación y obtener tus roles.',
                    banner_url   TEXT,
                    color        TEXT    NOT NULL DEFAULT '7C3AED',
                    button_label TEXT    NOT NULL DEFAULT '✅ Verificarme',
                    enabled      INTEGER NOT NULL DEFAULT 1
                )
            """)

            # ── Tabla: verification_questions ─────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS verification_questions (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id       INTEGER NOT NULL,
                    question_order INTEGER NOT NULL,
                    question_text  TEXT    NOT NULL,
                    UNIQUE(guild_id, question_order)
                )
            """)

            # ── Tabla: verification_options ───────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS verification_options (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    question_id  INTEGER NOT NULL
                                 REFERENCES verification_questions(id) ON DELETE CASCADE,
                    option_label TEXT    NOT NULL,
                    option_emoji TEXT,
                    role_id      INTEGER NOT NULL
                )
            """)

            # ── Tabla: autorole_config ────────────────────────────────────────
            await db.execute("""
                CREATE TABLE IF NOT EXISTS autorole_config (
                    guild_id INTEGER PRIMARY KEY,
                    role_id  INTEGER NOT NULL
                )
            """)

            await db.commit()

    # ──────────────────────────────────────────────────────────────────────────
    # Tickets
    # ──────────────────────────────────────────────────────────────────────────

    async def create_ticket(
        self,
        guild_id: int,
        user_id: int,
        channel_id: int,
        category: str,
    ) -> int:
        """Crea un ticket y devuelve su ticket_id."""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """INSERT INTO tickets (guild_id, user_id, channel_id, category, created_at, status)
                   VALUES (?, ?, ?, ?, ?, 'open')""",
                (guild_id, user_id, channel_id, category, datetime.utcnow().isoformat()),
            )
            await db.commit()
            return cursor.lastrowid

    async def get_ticket_by_channel(self, channel_id: int) -> Optional[dict]:
        """Obtiene un ticket por su channel_id."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM tickets WHERE channel_id = ?", (channel_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def claim_ticket(self, channel_id: int, claimer_id: int) -> bool:
        """Marca un ticket como reclamado. Devuelve True si se modificó."""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE tickets SET claimed_by = ? WHERE channel_id = ? AND status = 'open'",
                (claimer_id, channel_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def close_ticket(self, channel_id: int) -> bool:
        """Cierra un ticket. Devuelve True si se modificó."""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                """UPDATE tickets SET status = 'closed', closed_at = ?
                   WHERE channel_id = ? AND status = 'open'""",
                (datetime.utcnow().isoformat(), channel_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_open_ticket_by_user(self, guild_id: int, user_id: int, category: str) -> Optional[dict]:
        """Comprueba si el usuario ya tiene un ticket abierto en esa categoría."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT * FROM tickets WHERE guild_id=? AND user_id=? AND category=? AND status='open'""",
                (guild_id, user_id, category),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    # ──────────────────────────────────────────────────────────────────────────
    # Categorías
    # ──────────────────────────────────────────────────────────────────────────

    async def get_categories(self, guild_id: int) -> list[dict]:
        """Devuelve todas las categorías configuradas para un guild."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM ticket_categories WHERE guild_id = ? ORDER BY id",
                (guild_id,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    async def get_category(self, guild_id: int, category_name: str) -> Optional[dict]:
        """Devuelve una categoría específica."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM ticket_categories WHERE guild_id=? AND category_name=?",
                (guild_id, category_name),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def create_category(
        self,
        guild_id: int,
        category_name: str,
        emoji: str,
        description: str,
        discord_category_id: Optional[int] = None,
    ) -> bool:
        """Crea una categoría. Devuelve True si se insertó, False si ya existe."""
        try:
            async with aiosqlite.connect(self.path) as db:
                await db.execute(
                    """INSERT INTO ticket_categories (guild_id, category_name, emoji, description, discord_category_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (guild_id, category_name, emoji, description, discord_category_id),
                )
                await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def update_category(
        self,
        guild_id: int,
        category_name: str,
        emoji: Optional[str] = None,
        description: Optional[str] = None,
        discord_category_id: Optional[int] = None,
    ) -> bool:
        """Actualiza campos de una categoría."""
        fields = []
        values = []
        if emoji is not None:
            fields.append("emoji = ?")
            values.append(emoji)
        if description is not None:
            fields.append("description = ?")
            values.append(description)
        if discord_category_id is not None:
            fields.append("discord_category_id = ?")
            values.append(discord_category_id)
        if not fields:
            return False
        values.extend([guild_id, category_name])
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                f"UPDATE ticket_categories SET {', '.join(fields)} WHERE guild_id=? AND category_name=?",
                values,
            )
            await db.commit()
            return cursor.rowcount > 0

    async def delete_category(self, guild_id: int, category_name: str) -> bool:
        """Elimina una categoría y sus roles asociados."""
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "DELETE FROM ticket_roles WHERE guild_id=? AND ticket_category=?",
                (guild_id, category_name),
            )
            cursor = await db.execute(
                "DELETE FROM ticket_categories WHERE guild_id=? AND category_name=?",
                (guild_id, category_name),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def set_category_discord_channel(
        self, guild_id: int, category_name: str, discord_category_id: int
    ) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE ticket_categories SET discord_category_id=? WHERE guild_id=? AND category_name=?",
                (discord_category_id, guild_id, category_name),
            )
            await db.commit()
            return cursor.rowcount > 0

    # ──────────────────────────────────────────────────────────────────────────
    # Roles de ticket
    # ──────────────────────────────────────────────────────────────────────────

    async def add_role(self, guild_id: int, ticket_category: str, role_id: int) -> bool:
        """Añade un rol a una categoría. Devuelve False si ya existía."""
        try:
            async with aiosqlite.connect(self.path) as db:
                await db.execute(
                    "INSERT INTO ticket_roles (guild_id, ticket_category, role_id) VALUES (?, ?, ?)",
                    (guild_id, ticket_category, role_id),
                )
                await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def remove_role(self, guild_id: int, ticket_category: str, role_id: int) -> bool:
        """Elimina un rol de una categoría."""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "DELETE FROM ticket_roles WHERE guild_id=? AND ticket_category=? AND role_id=?",
                (guild_id, ticket_category, role_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def get_roles(self, guild_id: int, ticket_category: str) -> list[int]:
        """Devuelve los role_ids configurados para una categoría."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT role_id FROM ticket_roles WHERE guild_id=? AND ticket_category=?",
                (guild_id, ticket_category),
            ) as cursor:
                rows = await cursor.fetchall()
                return [r["role_id"] for r in rows]

    # ──────────────────────────────────────────────────────────────────────────
    # Panel config
    # ──────────────────────────────────────────────────────────────────────────

    async def get_panel_config(self, guild_id: int) -> Optional[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM panel_config WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def upsert_panel_config(self, guild_id: int, **kwargs) -> None:
        """Crea o actualiza la configuración del panel."""
        existing = await self.get_panel_config(guild_id)
        async with aiosqlite.connect(self.path) as db:
            if not existing:
                await db.execute(
                    "INSERT INTO panel_config (guild_id) VALUES (?)", (guild_id,)
                )
                await db.commit()

            fields = [f"{k} = ?" for k in kwargs]
            values = list(kwargs.values()) + [guild_id]
            if fields:
                await db.execute(
                    f"UPDATE panel_config SET {', '.join(fields)} WHERE guild_id=?",
                    values,
                )
                await db.commit()

    async def get_all_panels(self) -> list[dict]:
        """Devuelve todos los paneles (para restaurar views al iniciar)."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM panel_config WHERE channel_id IS NOT NULL AND message_id IS NOT NULL"
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(r) for r in rows]

    # ──────────────────────────────────────────────────────────────────────────
    # Guild config (logs)
    # ──────────────────────────────────────────────────────────────────────────

    async def get_guild_config(self, guild_id: int) -> Optional[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM guild_config WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def set_logs_channel(self, guild_id: int, channel_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO guild_config (guild_id, logs_channel_id) VALUES (?, ?)
                   ON CONFLICT(guild_id) DO UPDATE SET logs_channel_id=excluded.logs_channel_id""",
                (guild_id, channel_id),
            )
            await db.commit()

    async def set_admin_role(self, guild_id: int, role_id: int) -> None:
        """Establece el rol con permisos de administrador del bot."""
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO guild_config (guild_id, admin_role_id) VALUES (?, ?)
                   ON CONFLICT(guild_id) DO UPDATE SET admin_role_id=excluded.admin_role_id""",
                (guild_id, role_id),
            )
            await db.commit()

    async def remove_admin_role(self, guild_id: int) -> None:
        """Elimina el rol de administrador del bot."""
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE guild_config SET admin_role_id=NULL WHERE guild_id=?",
                (guild_id,),
            )
            await db.commit()

    async def reset_guild(self, guild_id: int) -> None:
        """Elimina toda la configuración de un guild."""
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys=ON")
            for table in (
                "tickets", "ticket_categories", "ticket_roles",
                "panel_config", "guild_config", "welcome_config",
                "verification_questions",   # opciones se eliminan en cascade
                "verification_config",
                "autorole_config",
            ):
                await db.execute(f"DELETE FROM {table} WHERE guild_id=?", (guild_id,))
            await db.commit()

    # ──────────────────────────────────────────────────────────────────────────
    # Welcome config
    # ──────────────────────────────────────────────────────────────────────────

    async def get_welcome_config(self, guild_id: int) -> Optional[dict]:
        """Devuelve la configuración de bienvenida de un guild."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM welcome_config WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def set_welcome_config(self, guild_id: int, **kwargs) -> None:
        """Crea o actualiza la configuración de bienvenida (upsert)."""
        existing = await self.get_welcome_config(guild_id)
        async with aiosqlite.connect(self.path) as db:
            if not existing:
                await db.execute(
                    "INSERT INTO welcome_config (guild_id) VALUES (?)", (guild_id,)
                )
                await db.commit()
            if kwargs:
                fields = [f"{k} = ?" for k in kwargs]
                values = list(kwargs.values()) + [guild_id]
                await db.execute(
                    f"UPDATE welcome_config SET {', '.join(fields)} WHERE guild_id=?",
                    values,
                )
                await db.commit()

    # ──────────────────────────────────────────────────────────────────────────
    # Verification config
    # ──────────────────────────────────────────────────────────────────────────

    async def get_verification_config(self, guild_id: int) -> Optional[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM verification_config WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def set_verification_config(self, guild_id: int, **kwargs) -> None:
        existing = await self.get_verification_config(guild_id)
        async with aiosqlite.connect(self.path) as db:
            if not existing:
                await db.execute(
                    "INSERT INTO verification_config (guild_id) VALUES (?)", (guild_id,)
                )
                await db.commit()
            if kwargs:
                fields = [f"{k} = ?" for k in kwargs]
                values = list(kwargs.values()) + [guild_id]
                await db.execute(
                    f"UPDATE verification_config SET {', '.join(fields)} WHERE guild_id=?",
                    values,
                )
                await db.commit()

    async def get_all_verification_configs(self) -> list[dict]:
        """Devuelve todos los paneles de verificación (para restaurar views al arrancar)."""
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM verification_config WHERE message_id IS NOT NULL"
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    # ──────────────────────────────────────────────────────────────────────────
    # Verification questions
    # ──────────────────────────────────────────────────────────────────────────

    async def get_questions(self, guild_id: int) -> list[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM verification_questions WHERE guild_id=? ORDER BY question_order",
                (guild_id,),
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    async def get_question_by_order(self, guild_id: int, order: int) -> Optional[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM verification_questions WHERE guild_id=? AND question_order=?",
                (guild_id, order),
            ) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def upsert_question(self, guild_id: int, order: int, text: str) -> int:
        """Crea o actualiza una pregunta. Devuelve el id."""
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "UPDATE verification_questions SET question_text=? WHERE guild_id=? AND question_order=?",
                (text, guild_id, order),
            )
            if cursor.rowcount == 0:
                cursor = await db.execute(
                    "INSERT INTO verification_questions (guild_id, question_order, question_text) VALUES (?,?,?)",
                    (guild_id, order, text),
                )
            await db.commit()
            async with db.execute(
                "SELECT id FROM verification_questions WHERE guild_id=? AND question_order=?",
                (guild_id, order),
            ) as c:
                row = await c.fetchone()
                return row[0]

    async def delete_question(self, guild_id: int, order: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys=ON")
            cursor = await db.execute(
                "DELETE FROM verification_questions WHERE guild_id=? AND question_order=?",
                (guild_id, order),
            )
            await db.commit()
            return cursor.rowcount > 0

    # ──────────────────────────────────────────────────────────────────────────
    # Verification options
    # ──────────────────────────────────────────────────────────────────────────

    async def get_options(self, question_id: int) -> list[dict]:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM verification_options WHERE question_id=?", (question_id,)
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    async def add_option(
        self, question_id: int, label: str, emoji: Optional[str], role_id: int
    ) -> int:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "INSERT INTO verification_options (question_id, option_label, option_emoji, role_id) VALUES (?,?,?,?)",
                (question_id, label, emoji, role_id),
            )
            await db.commit()
            return cursor.lastrowid

    async def delete_option(self, option_id: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                "DELETE FROM verification_options WHERE id=?", (option_id,)
            )
            await db.commit()
            return cursor.rowcount > 0

    # ──────────────────────────────────────────────────────────────────────────
    # Auto-rol
    # ──────────────────────────────────────────────────────────────────────────

    async def get_autorole(self, guild_id: int) -> Optional[int]:
        """Devuelve el role_id del auto-rol, o None si no está configurado."""
        async with aiosqlite.connect(self.path) as db:
            async with db.execute(
                "SELECT role_id FROM autorole_config WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def set_autorole(self, guild_id: int, role_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                """INSERT INTO autorole_config (guild_id, role_id) VALUES (?,?)
                   ON CONFLICT(guild_id) DO UPDATE SET role_id=excluded.role_id""",
                (guild_id, role_id),
            )
            await db.commit()

    async def remove_autorole(self, guild_id: int) -> None:
        async with aiosqlite.connect(self.path) as db:
            await db.execute("DELETE FROM autorole_config WHERE guild_id=?", (guild_id,))
            await db.commit()
