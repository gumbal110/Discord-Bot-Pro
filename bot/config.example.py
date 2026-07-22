# ============================================================
# config.example.py — Copia este archivo como config.py
# y rellena los valores según tu configuración.
# ============================================================

import os

# Token del bot de Discord (obtenido desde Discord Developer Portal)
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "TU_TOKEN_AQUI")

# Ruta de la base de datos SQLite
DATABASE_PATH = "bot/database/tickets.db"

# Prefijo del bot (para comandos legacy, no slash)
BOT_PREFIX = "!"

# ID del servidor de desarrollo (para sincronizar comandos slash más rápido)
# Ponlo a None para sincronizar globalmente (puede tardar hasta 1 hora)
DEV_GUILD_ID = None  # Ejemplo: 123456789012345678
