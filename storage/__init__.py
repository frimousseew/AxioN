from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite

DB_FOLDER = Path(__file__).resolve().parent.parent / "db"
DB_FOLDER.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_FOLDER / "dashboard.db"


def _to_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _from_json(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return {}


class JsonStorageTable:
    def __init__(self, table_name: str, defaults: dict[str, Any] | None = None, extra_columns: list[str] | None = None):
        self.table_name = table_name
        self.defaults = defaults or {}
        self.extra_columns = extra_columns or []
        self._initialized = False

    async def _ensure_table(self) -> None:
        if self._initialized:
            return
        extra = ", ".join(self.extra_columns)
        create_sql = (
            f"CREATE TABLE IF NOT EXISTS {self.table_name} ("
            "id INTEGER PRIMARY KEY, guild_id INTEGER UNIQUE, data TEXT"
            + (", " + extra if extra else "")
            + ")"
        )
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(create_sql)
            await db.commit()
        self._initialized = True

    async def _fetch_by_guild(self, guild_id: int) -> dict[str, Any] | None:
        await self._ensure_table()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(f"SELECT * FROM {self.table_name} WHERE guild_id = ?", (guild_id,)) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                result = dict(row)
                result.update(_from_json(result.pop("data")))
                return result

    async def _fetch_by_id(self, record_id: int) -> dict[str, Any] | None:
        await self._ensure_table()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(f"SELECT * FROM {self.table_name} WHERE id = ?", (record_id,)) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                result = dict(row)
                result.update(_from_json(result.pop("data")))
                return result

    async def get(self, guild_id: int) -> dict[str, Any] | None:
        return await self._fetch_by_guild(guild_id)

    async def insert(self, guild_id: int, **values: Any) -> dict[str, Any]:
        await self._ensure_table()
        existing = await self._fetch_by_guild(guild_id)
        if existing:
            return existing
        payload = {**self.defaults, **values}
        data = _to_json(payload)
        async with aiosqlite.connect(DB_PATH) as db:
            columns = ["guild_id", "data"] + [col.split()[0] for col in self.extra_columns]
            placeholders = ", ".join("?" for _ in columns)
            values_list = [guild_id, data]
            for column in self.extra_columns:
                name = column.split()[0]
                values_list.append(payload.get(name))
            cursor = await db.execute(
                f"INSERT OR REPLACE INTO {self.table_name} ({', '.join(columns)}) VALUES ({placeholders})",
                tuple(values_list),
            )
            await db.commit()
            record_id = cursor.lastrowid
            if record_id == 0:
                async with db.execute(f"SELECT id FROM {self.table_name} WHERE guild_id = ?", (guild_id,)) as cursor2:
                    row = await cursor2.fetchone()
                    record_id = row[0] if row else 0
        if self.table_name == "ticket_settings" and payload.get("ticket_module_id") is None:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    f"UPDATE {self.table_name} SET ticket_module_id = ? WHERE id = ?",
                    (record_id, record_id),
                )
                await db.commit()
            payload["ticket_module_id"] = record_id
        return {"id": record_id, "guild_id": guild_id, **payload}

    async def update(self, id: int, **values: Any) -> dict[str, Any] | None:
        row = await self._fetch_by_id(id)
        if not row:
            return None
        existing = {**self.defaults, **{k: v for k, v in row.items() if k not in ("id", "guild_id", *[col.split()[0] for col in self.extra_columns])}}
        merged = {**existing, **values}
        data = _to_json(merged)
        extra_updates = []
        extra_values = []
        for column in self.extra_columns:
            name = column.split()[0]
            if name in values:
                extra_updates.append(f"{name} = ?")
                extra_values.append(values[name])
        update_fragments = ["data = ?"] + extra_updates
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                f"UPDATE {self.table_name} SET {', '.join(update_fragments)} WHERE id = ?",
                tuple([data, *extra_values, id]),
            )
            await db.commit()
        return {"id": id, "guild_id": row["guild_id"], **merged}


class TicketStore:
    def __init__(self):
        self.table_name = "tickets"
        self._initialized = False

    async def _ensure_table(self) -> None:
        if self._initialized:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS tickets ("
                "id INTEGER PRIMARY KEY, guild_id INTEGER, ticket_module_id INTEGER, data TEXT"
                ")"
            )
            await db.commit()
        self._initialized = True

    async def insert(self, guild_id: int, ticket_module_id: int, **values: Any) -> dict[str, Any]:
        await self._ensure_table()
        payload = {**values}
        data = _to_json(payload)
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                "INSERT INTO tickets (guild_id, ticket_module_id, data) VALUES (?, ?, ?)",
                (guild_id, ticket_module_id, data),
            )
            await db.commit()
            record_id = cursor.lastrowid
        return {"id": record_id, "guild_id": guild_id, "ticket_module_id": ticket_module_id, **payload}

    async def gets(self, guild_id: int | None = None, ticket_module_id: int | None = None, closed: bool | None = None, deleted: bool | None = None) -> list[dict[str, Any]]:
        await self._ensure_table()
        where_clauses = []
        params: list[Any] = []
        if guild_id is not None:
            where_clauses.append("guild_id = ?")
            params.append(guild_id)
        if ticket_module_id is not None:
            where_clauses.append("ticket_module_id = ?")
            params.append(ticket_module_id)
        query = "SELECT * FROM tickets"
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(query, tuple(params)) as cursor:
                rows = await cursor.fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            data = _from_json(row["data"])
            if closed is not None and data.get("closed") != closed:
                continue
            if deleted is not None and data.get("deleted") != deleted:
                continue
            item = {"id": row["id"], "guild_id": row["guild_id"], "ticket_module_id": row["ticket_module_id"], **data}
            result.append(item)
        return result


async def _sync_anti_db(guild_id: int, enabled: bool) -> None:
    async with aiosqlite.connect("db/anti.db") as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS antinuke (guild_id INTEGER PRIMARY KEY, status BOOLEAN)"
        )
        await db.execute(
            "CREATE TABLE IF NOT EXISTS limit_settings (guild_id INTEGER, action_type TEXT, action_limit INTEGER, time_window INTEGER, PRIMARY KEY (guild_id, action_type))"
        )
        if enabled:
            await db.execute("INSERT OR REPLACE INTO antinuke (guild_id, status) VALUES (?, ?)", (guild_id, True))
        else:
            await db.execute("DELETE FROM antinuke WHERE guild_id = ?", (guild_id,))
        await db.commit()


async def _sync_automod_db(guild_id: int, data: dict[str, Any]) -> None:
    async with aiosqlite.connect("db/automod.db") as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS automod (guild_id INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0)"
        )
        await db.execute(
            "CREATE TABLE IF NOT EXISTS automod_punishments (guild_id INTEGER, event TEXT, punishment TEXT, PRIMARY KEY (guild_id, event))"
        )
        enabled = any(
            data.get(key)
            for key in (
                "antilink_enabled",
                "antispam_enabled",
                "antibadwords_enabled",
            )
        )
        if enabled:
            await db.execute("INSERT OR REPLACE INTO automod (guild_id, enabled) VALUES (?, 1)", (guild_id,))
        else:
            await db.execute("DELETE FROM automod WHERE guild_id = ?", (guild_id,))

        if data.get("antilink_enabled"):
            await db.execute("INSERT OR REPLACE INTO automod_punishments VALUES (?, ?, ?)", (guild_id, "Anti link", data.get("antispam_punishment", "Mute")))
        else:
            await db.execute("DELETE FROM automod_punishments WHERE guild_id = ? AND event = 'Anti link'", (guild_id,))

        if data.get("antispam_enabled"):
            await db.execute("INSERT OR REPLACE INTO automod_punishments VALUES (?, ?, ?)", (guild_id, "Anti spam", data.get("antispam_punishment", "Mute")))
        else:
            await db.execute("DELETE FROM automod_punishments WHERE guild_id = ? AND event = 'Anti spam'", (guild_id,))

        await db.commit()


async def _sync_welcome_db(guild_id: int, data: dict[str, Any]) -> None:
    async with aiosqlite.connect("db/welcome.db") as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS welcome ("
            "guild_id INTEGER PRIMARY KEY, welcome_type TEXT, welcome_message TEXT, channel_id INTEGER, embed_data TEXT, auto_delete_duration INTEGER"
            ")"
        )
        if not (data.get("welcome") or data.get("greet")):
            await db.execute("DELETE FROM welcome WHERE guild_id = ?", (guild_id,))
        else:
            channel_id = data.get("welcome_channel")
            message = data.get("welcome_message_content") or data.get("greet_message")
            if channel_id and message:
                if data.get("welcome_embed"):
                    await db.execute(
                        "INSERT OR REPLACE INTO welcome (guild_id, welcome_type, welcome_message, channel_id, embed_data) VALUES (?, ?, ?, ?, ?)",
                        (guild_id, "embed", message, channel_id, _to_json({"message": message}))
                    )
                else:
                    await db.execute(
                        "INSERT OR REPLACE INTO welcome (guild_id, welcome_type, welcome_message, channel_id, embed_data) VALUES (?, ?, ?, ?, ?)",
                        (guild_id, "simple", message, channel_id, None)
                    )
        await db.commit()


async def _sync_ticket_db(guild_id: int, data: dict[str, Any]) -> None:
    async with aiosqlite.connect("ticket.db") as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS ticket_settings ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id TEXT NOT NULL, module_id TEXT NOT NULL, enabled BOOLEAN DEFAULT 0, support_roles TEXT DEFAULT '[]', "
            "ticket_limit INTEGER DEFAULT 0, open_ticket_category_id INTEGER, closed_ticket_category_id INTEGER, ticket_panel_channel_id INTEGER, ticket_panel_message_id INTEGER, "
            "panel_style TEXT DEFAULT 'button', button_label TEXT DEFAULT 'Open Ticket', panel_title TEXT DEFAULT 'Support Tickets', panel_description TEXT DEFAULT 'Click below to open a ticket.', "
            "panel_footer TEXT DEFAULT ' Ticket System ', panel_thumbnail TEXT DEFAULT '', panel_color INTEGER DEFAULT 2895153, panel_image TEXT DEFAULT '', dropdown_options TEXT DEFAULT '[]', "
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(guild_id, module_id)"
            ")"
        )
        module_id = str(data.get("ticket_module_id") or data.get("id") or "")
        if not module_id:
            return
        await db.execute(
            "INSERT OR REPLACE INTO ticket_settings (guild_id, module_id, enabled, support_roles, ticket_limit, open_ticket_category_id, closed_ticket_category_id, ticket_panel_channel_id, ticket_panel_message_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                guild_id,
                module_id,
                int(bool(data.get("enabled"))),
                _to_json(data.get("support_roles", [])),
                int(data.get("ticket_limit", 1) or 1),
                data.get("open_ticket_category_id"),
                data.get("closed_ticket_category_id"),
                data.get("ticket_panel_channel_id"),
                data.get("ticket_panel_message_id"),
            ),
        )
        await db.commit()


guilds = JsonStorageTable(
    "guilds",
    defaults={"owner_id": None, "prefix": "!", "language": "en", "subscription": "free"},
)
automod = JsonStorageTable("automod", defaults={"antilink_enabled": False, "antispam_enabled": False, "antibadwords_enabled": False, "antispam_max_messages": 10, "antispam_max_interval": 30, "antispam_max_mentions": 5, "antispam_punishment": "Mute", "antispam_punishment_duration": 10})
antinuke_settings = JsonStorageTable(
    "antinuke_settings",
    defaults={"enabled": False, "type": "normal", "bypass_role_id": None, "anti_bot_add": False, "anti_bot_add_limit": 1, "anti_bot_add_punishment": "kick", "anti_channel_delete": False, "anti_role_delete": False, "anti_webhook_create": False, "anti_everyone_mention": False},
)
music = JsonStorageTable(
    "music",
    defaults={"default_volume": 80, "default_repeat": False, "default_autoplay": False},
)
command_access = JsonStorageTable("command_access", defaults={"disabled_commands": []})
giveaways_permissions = JsonStorageTable("giveaways_permissions", defaults={"required_role_id": None})
welcomer_settings = JsonStorageTable(
    "welcomer_settings",
    defaults={"welcome": False, "welcome_message": False, "welcome_embed": False, "autorole": False, "autonick": False, "greet": False, "welcome_channel": None, "autoroles": [], "autonick_format": None, "greet_channels": [], "welcome_message_content": None, "greet_message": None},
)
ticket_settings = JsonStorageTable(
    "ticket_settings",
    defaults={"enabled": False, "support_roles": [], "ticket_limit": 1, "open_ticket_category_id": None, "closed_ticket_category_id": None, "ticket_panel_channel_id": None, "ticket_panel_message_id": None, "ticket_panel_message_content": None, "ticket_panel_message_embed": {}, "close_ticket_message_content": None, "close_ticket_message_embed": {}, "ticket_module_id": None},
    extra_columns=["ticket_module_id INTEGER UNIQUE"],
)
tickets = TicketStore()

_original_insert = JsonStorageTable.insert
_original_update = JsonStorageTable.update

async def _patched_antinuke_update(self, id: int, **values: Any) -> dict[str, Any] | None:
    result = await _original_update(self, id=id, **values)
    if result and "enabled" in values:
        await _sync_anti_db(result["guild_id"], bool(result["enabled"]))
    return result

async def _patched_automod_update(self, id: int, **values: Any) -> dict[str, Any] | None:
    result = await _original_update(self, id=id, **values)
    if result:
        await _sync_automod_db(result["guild_id"], result)
    return result

async def _patched_ticket_insert(self, guild_id: int, **values: Any) -> dict[str, Any]:
    result = await _original_insert(self, guild_id=guild_id, **values)
    if self.table_name == "ticket_settings":
        await _sync_ticket_db(guild_id, result)
    return result

async def _patched_ticket_update(self, id: int, **values: Any) -> dict[str, Any] | None:
    result = await _original_update(self, id=id, **values)
    if result and self.table_name == "ticket_settings":
        await _sync_ticket_db(result["guild_id"], result)
    return result

async def _patched_welcomer_update(self, id: int, **values: Any) -> dict[str, Any] | None:
    result = await _original_update(self, id=id, **values)
    if result and self.table_name == "welcomer_settings":
        await _sync_welcome_db(result["guild_id"], result)
    return result

antinuke_settings.update = _patched_antinuke_update.__get__(antinuke_settings, JsonStorageTable)
automod.update = _patched_automod_update.__get__(automod, JsonStorageTable)
welcomer_settings.update = _patched_welcomer_update.__get__(welcomer_settings, JsonStorageTable)
ticket_settings.insert = _patched_ticket_insert.__get__(ticket_settings, JsonStorageTable)
ticket_settings.update = _patched_ticket_update.__get__(ticket_settings, JsonStorageTable)
