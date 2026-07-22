# Latin Universe Tickets Bot

Bot de Discord premium de tickets para el servidor **Latin Universe**. Sistema modular y escalable con panel interactivo, categorías configurables, roles, logs y todos los comandos Slash necesarios.

## Run & Operate

- **Iniciar el bot:** El workflow `Bot: Latin Universe` ejecuta `python bot/main.py`
- **Instalar dependencias:** `pip3 install -r bot/requirements.txt`
- **Required env:** `DISCORD_TOKEN` — Token del bot obtenido desde Discord Developer Portal

## Stack

- Python 3.12+
- discord.py 2.x (slash commands, persistent views, UI components)
- aiosqlite (SQLite async)
- Arquitectura modular con cogs

## Where things live

```
bot/
├── main.py              # Punto de entrada, setup del bot
├── config.py            # Configuración (lee DISCORD_TOKEN del entorno)
├── config.example.py    # Ejemplo de configuración
├── requirements.txt     # Dependencias Python
├── database/
│   └── sqlite.py        # Toda la lógica de acceso a datos (SQLite)
├── cogs/
│   ├── tickets.py       # Vistas persistentes, creación de canales, claim/close
│   ├── commands.py      # Todos los slash commands (/ticket ...)
│   └── logs.py          # Sistema de logs al canal configurado
└── utils/
    ├── embeds.py        # Constructores de embeds Discord
    └── permissions.py   # Verificación de roles autorizados
```

## Comandos Slash disponibles

| Comando | Descripción |
|---|---|
| `/ticket setup` | Crea las 7 categorías predeterminadas |
| `/ticket config` | Muestra la configuración actual |
| `/ticket reset` | Elimina toda la configuración del servidor |
| `/ticket panel create` | Envía el panel con dropdown en el canal actual |
| `/ticket panel edit` | Edita el panel ya enviado |
| `/ticket category create` | Crea una categoría nueva |
| `/ticket category delete` | Elimina una categoría |
| `/ticket category list` | Lista todas las categorías y sus roles |
| `/ticket category roles` | Muestra roles de una categoría |
| `/ticket category add-role` | Asigna un rol a una categoría |
| `/ticket category remove-role` | Elimina un rol de una categoría |
| `/ticket category set` | Asigna categoría de Discord donde se crearán canales |
| `/ticket logs set` | Configura el canal de logs |

## Architecture decisions

- **Multi-guild:** Toda la DB tiene `guild_id` para soportar múltiples servidores.
- **Persistent views:** Los botones Reclamar/Cerrar se restauran tras reiniciar el bot re-editando los mensajes de panel con views frescas cargadas desde DB.
- **Permisos granulares:** Solo los roles configurados por categoría pueden ver/reclamar/cerrar tickets; ni los administradores tienen acceso automático.
- **Sin placeholders:** Todo el código es funcional y usa datos reales de la DB.
- **DEV_GUILD_ID:** Configurable en `config.py` para sincronización instantánea de slash commands en desarrollo.

## User preferences

- Bot en Python 3.12+, discord.py 2.x, SQLite
- Arquitectura limpia y modular
- Sistema estilo bot premium (Ticket Tool)
- Multi-guild, configurable completamente por comandos slash
