"""
config.py — Configuración central del bot Latin Universe Tickets.
Los valores sensibles se leen desde variables de entorno.
"""

import os

# ── Token del bot ──────────────────────────────────────────────────────────────
DISCORD_TOKEN: str = os.getenv("DISCORD_TOKEN", "")

# ── Base de datos ─────────────────────────────────────────────────────────────
DATABASE_PATH: str = "bot/database/tickets.db"

# ── Prefijo legacy (slash commands son el método principal) ───────────────────
BOT_PREFIX: str = "!"

# ── Guild de desarrollo (sincronización instantánea de slash commands) ────────
# Cambia a tu guild ID (int) para testing rápido; None = sincronización global
DEV_GUILD_ID: int | None = None
