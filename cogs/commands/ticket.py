import discord
from discord.ext import commands
from discord import MediaGalleryItem
from discord.ui import (
    LayoutView, Container, Section, TextDisplay, Separator, Thumbnail,
    MediaGallery,                         # FIX 2: was missing
)
import datetime
import traceback
import sys
import asyncio
import io
import re
import json
import sqlite3
import os

# ─────────────────────────── EMOJIS ─────────────────────────── #

class Emoji:
    TICKET      = "<:MekoTicket:1575933768991121468> "
    ENABLED     = "<:Lovebite_Tick:1575858735887159316> "
    DISABLED    = "<:crossx:1531646651163217920> :"
    ENABLED_BUNDLE  = "<:Lovebite_Tick:1575858735887159316> "
    DISABLED_BUNDLE = "<:crossx:1531646651163217920> "
    ID          = "<:MekoSearch:1575935992005664899> "
    GUILD       = "<:MekoServer:1575876741946146877> "
    ROLE        = "<:MekoRoleYellow:1575877476889006122> "
    LIMIT       = "<:MekoLogs:1575876651315761293> "
    CATEGORY    = "<:MekoCategory:1575933777429930118> "
    CHANNEL     = "<:MekoChannel:1575877763565625475> "
    MESSAGE     = "<:MekoFastMessage:1575933771453304884> "
    CREATE      = "<:MekoAdd:1575933783910256670> "
    DELETE      = "<:Delete1:1575933786619772938> "
    PREVIOUS    = "<:MekoArrowLeft:1575933810703335627> "
    NEXT        = "<:MekoArrowRight:1575933797185224725> "
    STOP        = "<:stop:1575933813488484432> "
    BACK        = "<:MekoDoubleArrowLeft:1575933816097476699> "
    LOCK        = "<:icons_locked:1575933819033362482> "
    UNLOCK      = "<:k_unlock:1575933821650735144> "
    CLAIM       = "<:MekoOwner:1575881536572629092> "
    CLOSE       = "<a:close:1575933826172198994> "
    REOPEN      = "<:welcome:1575933829028389066> "
    TRANSCRIPT  = "<:Sticker:1531645954812285100>  "
    SUCCESS     = "<:Lovebite_Tick:1575858735887159316> "
    ERROR       = "<:crossx:1531646651163217920> "
    INFO        = "<:information_source:1575869212755496970> "
    SETTINGS    = "<:MekoDeveloper:1575876956459896953> "

emoji = Emoji()

# ─────────────────────────── CONSTANTS ─────────────────────────── #

EMBED_COLOR             = 0x2B2D31
PLACEHOLDER_AVATAR      = "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"
MAX_CATEGORIES          = 15
DB_PATH                 = "ticket.db"

# ─────────────────────────── HELPERS ─────────────────────────── #

def _random_color():
    import random
    return random.randint(0x000000, 0xFFFFFF)

def _support_roles_parse(value):
    if isinstance(value, list):
        out = []
        for r in value:
            try:
                out.append(int(r))
            except Exception:
                continue
        return out
    if isinstance(value, str):
        out = []
        for r in value.split():
            try:
                out.append(int(r))
            except Exception:
                continue
        return out
    return []

def parse_role_ids(input_text: str) -> list[int]:
    role_ids = []
    if not input_text:
        return role_ids
    for role_id_str in re.findall(r'<@&(\d+)>', input_text):
        rid = int(role_id_str)
        if rid not in role_ids:
            role_ids.append(rid)
    for role_id_str in re.findall(r'(\d{17,19})', input_text):
        rid = int(role_id_str)
        if rid not in role_ids:
            role_ids.append(rid)
    return role_ids

def _safe_parse_datetime(value, fallback=None) -> datetime.datetime:
    if fallback is None:
        fallback = datetime.datetime.utcnow()
    if isinstance(value, datetime.datetime):
        return value
    if not isinstance(value, str) or not value.strip():
        return fallback
    stripped = value.strip()
    if not stripped or stripped in ('[]', '{}', 'null', 'None'):
        return fallback
    try:
        return datetime.datetime.fromisoformat(stripped)
    except (ValueError, TypeError):
        return fallback

def _safe_parse_json(value, fallback=None):
    if fallback is None:
        fallback = []
    if isinstance(value, (list, dict)):
        return value
    if not isinstance(value, str) or not value.strip():
        return fallback
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return fallback

def _tcv2(
    content: str,
    footer: str = "-#  Ticket System ",
    thumbnail_url: str = None,
    color: int = EMBED_COLOR,
) -> LayoutView:
    """Standard Components V2 card used throughout the ticket system."""
    if thumbnail_url:
        section = Section(
            TextDisplay(content),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(url=thumbnail_url),
                description="Thumbnail",
            ),
        )
    else:
        section = TextDisplay(content)

    container = Container(section, Separator(), TextDisplay(footer), accent_color=color)
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view

def _embed_to_content(embed: discord.Embed | None) -> str:
    if not embed:
        return ""
    lines = []
    if embed.title:
        lines.append(f"## {embed.title}")
    if embed.description:
        lines.append(embed.description)
    for field in embed.fields:
        field_name  = (field.name  or "").strip()
        field_value = (field.value or "").strip()
        if field_name:
            lines.append(f"**{field_name}**")
        if field_value:
            lines.append(field_value)
    footer_text = getattr(embed.footer, "text", None)
    if footer_text:
        lines.append(f"-# {footer_text}")
    return "\n".join(lines)[:1900]

# ─────────────────────────── DATABASE ─────────────────────────── #

class _TicketDatabase:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS ticket_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id TEXT NOT NULL,
                module_id TEXT NOT NULL,
                enabled BOOLEAN DEFAULT 0,
                support_roles TEXT DEFAULT '[]',
                ticket_limit INTEGER DEFAULT 0,
                open_ticket_category_id INTEGER,
                closed_ticket_category_id INTEGER,
                ticket_panel_channel_id INTEGER,
                ticket_panel_message_id INTEGER,
                panel_style TEXT DEFAULT 'button',
                button_label TEXT DEFAULT 'Open Ticket',
                panel_title TEXT DEFAULT 'Support Tickets',
                panel_description TEXT DEFAULT 'Click below to open a ticket.',
                panel_footer TEXT DEFAULT ' Ticket System ',
                panel_thumbnail TEXT DEFAULT '',
                panel_color INTEGER DEFAULT 2895153,
                panel_image TEXT DEFAULT '',
                dropdown_options TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(guild_id, module_id)
            )
        ''')

        existing_cols = [row[1] for row in cursor.execute("PRAGMA table_info(ticket_settings)").fetchall()]
        migrations = [
            ("panel_title",       "TEXT DEFAULT 'Support Tickets'"),
            ("panel_description", "TEXT DEFAULT 'Click below to open a ticket.'"),
            ("panel_footer",      "TEXT DEFAULT ' Ticket System '"),
            ("panel_thumbnail",   "TEXT DEFAULT ''"),
            ("panel_color",       "INTEGER DEFAULT 2895153"),
            ("panel_image",       "TEXT DEFAULT ''"),
            ("dropdown_options",  "TEXT DEFAULT '[]'"),
        ]
        for col, col_def in migrations:
            if col not in existing_cols:
                cursor.execute(f"ALTER TABLE ticket_settings ADD COLUMN {col} {col_def}")

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER NOT NULL,
                ticket_module_id INTEGER NOT NULL,
                guild_id TEXT NOT NULL,
                channel_id INTEGER NOT NULL,
                creator_id INTEGER NOT NULL,
                closed BOOLEAN DEFAULT 0,
                closed_by INTEGER,
                closed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                category_label TEXT DEFAULT ''
            )
        ''')

        ticket_cols = [row[1] for row in cursor.execute("PRAGMA table_info(tickets)").fetchall()]
        if "category_label" not in ticket_cols:
            cursor.execute("ALTER TABLE tickets ADD COLUMN category_label TEXT DEFAULT ''")

        cursor.execute(
            "UPDATE ticket_settings SET created_at = ? WHERE created_at IS NULL OR created_at = '[]' OR length(created_at) < 10",
            (datetime.datetime.utcnow().isoformat(),)
        )

        conn.commit()
        conn.close()

    def _row_to_module(self, row) -> dict:
        def _safe(index, default=None):
            try:
                v = row[index]
                return v if v is not None else default
            except IndexError:
                return default

        return {
            "id":                        _safe(0),
            "guild_id":                  _safe(1),
            "module_id":                 _safe(2),
            "enabled":                   bool(_safe(3, 0)),
            "support_roles":             _safe_parse_json(_safe(4), []),
            "ticket_limit":              _safe(5, 0),
            "open_ticket_category_id":   _safe(6),
            "closed_ticket_category_id": _safe(7),
            "ticket_panel_channel_id":   _safe(8),
            "ticket_panel_message_id":   _safe(9),
            "panel_style":               _safe(10, "button"),
            "button_label":              _safe(11, "Open Ticket"),
            "panel_title":               _safe(12, "Support Tickets"),
            "panel_description":         _safe(13, "Click below to open a ticket."),
            "panel_footer":              _safe(14, " Ticket System "),
            "panel_thumbnail":           _safe(15, ""),
            "panel_color":               _safe(16, EMBED_COLOR),
            "panel_image":               _safe(17, ""),
            "dropdown_options":          _safe_parse_json(_safe(18), []),
            "created_at":                _safe_parse_datetime(_safe(19)),
        }

    def get_settings(self, guild_id: str) -> dict[str, dict]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM ticket_settings WHERE guild_id = ?', (guild_id,))
        rows = cursor.fetchall()
        conn.close()
        result = {}
        for row in rows:
            try:
                mod = self._row_to_module(row)
                result[mod["module_id"]] = mod
            except Exception as e:
                print(f"[_TicketDatabase.get_settings] Skipping malformed row: {e}")
        return result

    def get_module(self, guild_id: str, module_id: str) -> dict | None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM ticket_settings WHERE guild_id = ? AND module_id = ?', (guild_id, module_id))
        row = cursor.fetchone()
        conn.close()
        if not row:
            return None
        try:
            return self._row_to_module(row)
        except Exception as e:
            print(f"[_TicketDatabase.get_module] Error parsing row: {e}")
            return None

    def insert_module(self, guild_id: str) -> str:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT MAX(CAST(module_id AS INTEGER)) FROM ticket_settings WHERE guild_id = ?', (guild_id,))
        result = cursor.fetchone()
        next_id = 1 if result[0] is None else int(result[0]) + 1
        module_id = str(next_id)
        cursor.execute(
            'INSERT INTO ticket_settings (guild_id, module_id, created_at) VALUES (?, ?, ?)',
            (guild_id, module_id, datetime.datetime.utcnow().isoformat())
        )
        conn.commit()
        conn.close()
        return module_id

    def update_module(self, guild_id: str, module_id: str, **kwargs):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        if 'support_roles' in kwargs:
            kwargs['support_roles'] = json.dumps(kwargs['support_roles'])
        if 'dropdown_options' in kwargs:
            kwargs['dropdown_options'] = json.dumps(kwargs['dropdown_options'])
        fields = ', '.join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values()) + [guild_id, module_id]
        cursor.execute(f'UPDATE ticket_settings SET {fields} WHERE guild_id = ? AND module_id = ?', values)
        conn.commit()
        conn.close()

    def delete_module(self, guild_id: str, module_id: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM ticket_settings WHERE guild_id = ? AND module_id = ?', (guild_id, module_id))
        conn.commit()
        conn.close()

    def get_ticket_by_channel(self, guild_id: str, channel_id: int) -> dict | None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM tickets WHERE guild_id = ? AND channel_id = ?', (guild_id, channel_id))
        row = cursor.fetchone()
        conn.close()
        return self._row_to_ticket(row) if row else None

    def _row_to_ticket(self, row) -> dict:
        def _safe(index, default=None):
            try:
                v = row[index]
                return v if v is not None else default
            except IndexError:
                return default

        return {
            "id":               _safe(0),
            "ticket_id":        _safe(1),
            "ticket_module_id": _safe(2),
            "guild_id":         _safe(3),
            "channel_id":       _safe(4),
            "creator_id":       _safe(5),
            "closed":           bool(_safe(6, 0)),
            "closed_by":        _safe(7),
            "closed_at":        _safe_parse_datetime(_safe(8)) if _safe(8) else None,
            "created_at":       _safe_parse_datetime(_safe(9)),
            "category_label":   _safe(10, ""),
        }

    def get_ticket(self, guild_id: str, module_id: int, ticket_id: int) -> dict | None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            'SELECT * FROM tickets WHERE guild_id = ? AND ticket_module_id = ? AND ticket_id = ?',
            (guild_id, module_id, ticket_id)
        )
        row = cursor.fetchone()
        conn.close()
        return self._row_to_ticket(row) if row else None

    def insert_ticket(self, guild_id: str, module_id: str, channel_id: int, creator_id: int, category_label: str = None) -> dict:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT MAX(ticket_id) FROM tickets WHERE guild_id = ?', (guild_id,))
        result = cursor.fetchone()
        ticket_id = 1 if result[0] is None else result[0] + 1
        now = datetime.datetime.utcnow().isoformat()
        cursor.execute(
            'INSERT INTO tickets (ticket_id, ticket_module_id, guild_id, channel_id, creator_id, category_label, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (ticket_id, int(module_id), guild_id, channel_id, creator_id, category_label or "", now),
        )
        conn.commit()
        conn.close()
        return {
            "ticket_id":        ticket_id,
            "ticket_module_id": int(module_id),
            "guild_id":         guild_id,
            "channel_id":       channel_id,
            "creator_id":       creator_id,
            "closed":           False,
            "closed_by":        None,
            "closed_at":        None,
            "created_at":       datetime.datetime.utcnow(),
            "category_label":   category_label,
        }

    def close_ticket(self, guild_id: str, channel_id: int, closed_by_id: int):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            'UPDATE tickets SET closed = 1, closed_by = ?, closed_at = ? WHERE guild_id = ? AND channel_id = ?',
            (closed_by_id, datetime.datetime.utcnow().isoformat(), guild_id, channel_id)
        )
        conn.commit()
        conn.close()

    def delete_ticket(self, guild_id: str, channel_id: int):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM tickets WHERE guild_id = ? AND channel_id = ?', (guild_id, channel_id))
        conn.commit()
        conn.close()

    def user_open_count(self, guild_id: str, module_id: str, user_id: int) -> int:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            'SELECT COUNT(*) FROM tickets WHERE guild_id = ? AND ticket_module_id = ? AND creator_id = ? AND closed = 0',
            (guild_id, int(module_id), user_id)
        )
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else 0

    def get_all_tickets(self, guild_id: str) -> list[dict]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM tickets WHERE guild_id = ?', (guild_id,))
        rows = cursor.fetchall()
        conn.close()
        return [self._row_to_ticket(row) for row in rows]

    def get_all_modules(self) -> list[dict]:
        """Return every module row across all guilds (used for view restoration)."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM ticket_settings')
        rows = cursor.fetchall()
        conn.close()
        result = []
        for row in rows:
            try:
                result.append(self._row_to_module(row))
            except Exception:
                pass
        return result

    def get_all_tickets_global(self) -> list[dict]:
        """Return every ticket row across all guilds (used for view restoration)."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM tickets')
        rows = cursor.fetchall()
        conn.close()
        return [self._row_to_ticket(row) for row in rows]


_store = _TicketDatabase(DB_PATH)

# ─────────────────────────── STAFF CHECK HELPER ─────────────────────────── #

def _is_staff(interaction: discord.Interaction, module_id: str) -> bool:
    member = interaction.user
    if member.guild_permissions.administrator:
        return True
    mod = _store.get_module(str(interaction.guild.id), module_id)
    if not mod:
        return False
    allowed_ids = set(_support_roles_parse(mod.get("support_roles", [])))
    if not allowed_ids:
        return False
    user_role_ids = {r.id for r in member.roles}
    return bool(user_role_ids.intersection(allowed_ids))

# ─────────────────────────── PANEL VIEW ─────────────────────────── #

class TicketPanelView(discord.ui.LayoutView):
    def __init__(self, cog, module_id: str, guild_id: int, settings: dict):
        super().__init__(timeout=None)
        self.cog       = cog
        self.module_id = module_id
        self.guild_id  = guild_id
        self._build(settings)

    def _build(self, settings: dict):
        self.clear_items()

        panel_style  = settings.get("panel_style", "button") or "button"
        button_label = settings.get("button_label", "Open Ticket") or "Open Ticket"
        thumb_url    = settings.get("panel_thumbnail", "") or ""
        color        = settings.get("panel_color", EMBED_COLOR) or EMBED_COLOR
        footer_text  = settings.get("panel_footer", " Ticket System ") or " Ticket System "
        image_url    = settings.get("panel_image", "") or ""

        title       = settings.get("panel_title", "Support Tickets") or "Support Tickets"
        description = settings.get("panel_description", "Click below to open a ticket.") or "Click below to open a ticket."
        header_text = f"### {title}\n\n{description}"

        if thumb_url and thumb_url.startswith(("http://", "https://")):
            section = Section(
                TextDisplay(header_text),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=thumb_url),
                    description="Panel",
                ),
            )
        else:
            section = TextDisplay(header_text)

        # ── Build ONLY the control that matches the current style ──
        if panel_style == "dropdown":
            dropdown_options = settings.get("dropdown_options", []) or []
            if not dropdown_options:
                dropdown_options = [
                    {"label": "General Support", "description": "Open a general support ticket", "emoji": "🎫", "value": "general"}
                ]

            select_options = []
            for opt in dropdown_options[:25]:
                kwargs = dict(
                    label=opt.get("label", "Support")[:100],
                    value=opt.get("value", opt.get("label", "support"))[:100],
                )
                if opt.get("description"):
                    kwargs["description"] = opt["description"][:100]
                if opt.get("emoji"):
                    kwargs["emoji"] = opt["emoji"]
                select_options.append(discord.SelectOption(**kwargs))

            select = discord.ui.Select(
                placeholder="Select Ticket Type",
                custom_id=f"ticket_panel_select_{self.module_id}",
                min_values=1,
                max_values=1,
                options=select_options,
            )
            select.callback = self._select_callback
            control_row = discord.ui.ActionRow(select)
        else:
            btn = discord.ui.Button(
                label=button_label,
                style=discord.ButtonStyle.primary,
                emoji="<:MekoTicket:1575933768991121468>",
                custom_id=f"create_ticket_{self.module_id}",
            )
            btn.callback = self._button_callback
            control_row = discord.ui.ActionRow(btn)

        container_children: list = [section, Separator()]

        # FIX 2: use imported MediaGallery / MediaGalleryItem instead of discord.ui.MediaGallery
        if image_url and image_url.startswith(("http://", "https://")):
            container_children.append(
                MediaGallery(MediaGalleryItem(media=discord.UnfurledMediaItem(url=image_url)))
            )
            container_children.append(Separator())

        container_children.append(control_row)

        if footer_text:
            container_children.append(TextDisplay(f"-# {footer_text}"))

        container = Container(*container_children, accent_color=color)
        self.add_item(container)

    async def _select_callback(self, interaction: discord.Interaction):
        selected_value = (interaction.data or {}).get("values", [""])[0]
        mod = _store.get_module(str(interaction.guild.id), self.module_id)
        category_label = selected_value
        if mod:
            for opt in mod.get("dropdown_options", []):
                if opt.get("value") == selected_value or opt.get("label") == selected_value:
                    category_label = opt.get("label", selected_value)
                    break
        await self.cog._open_ticket(interaction, self.module_id, category_label=category_label)
        
        # FIX 5: Refresh the panel view after ticket creation to reset dropdown selection
        if interaction.message and mod:
            try:
                fresh_view = TicketPanelView(self.cog, self.module_id, self.guild_id, mod)
                await interaction.message.edit(view=fresh_view)
            except Exception:
                pass

    async def _button_callback(self, interaction: discord.Interaction):
        await self.cog._open_ticket(interaction, self.module_id)


# ─────────────────────────── TICKET ACTIONS VIEW ─────────────────────────── #

class TicketActionsView(discord.ui.LayoutView):
    def __init__(
        self,
        cog,
        channel_id: int,
        module_id: str,
        ticket_number: int = 0,
        creator: discord.Member = None,
        category_label: str = None,
        pings: list[str] = None,
    ):
        super().__init__(timeout=None)
        self.cog        = cog
        self.channel_id = channel_id
        self.module_id  = module_id
        self._build(ticket_number, creator, category_label, pings)

    def _build(
        self,
        ticket_number: int,
        creator: discord.Member = None,
        category_label: str = None,
        pings: list[str] = None,
    ):
        self.clear_items()
        t_num = f"{ticket_number:04d}" if ticket_number else "????"
        thumb = creator.display_avatar.url if creator else PLACEHOLDER_AVATAR
        cat_line = f"\n> **Category:** {category_label}" if category_label else ""

        lock_btn       = discord.ui.Button(label="Lock",       emoji=emoji.LOCK,       custom_id=f"t_lock_{self.channel_id}",       style=discord.ButtonStyle.secondary)
        unlock_btn     = discord.ui.Button(label="Unlock",     emoji=emoji.UNLOCK,     custom_id=f"t_unlock_{self.channel_id}",     style=discord.ButtonStyle.secondary)
        claim_btn      = discord.ui.Button(label="Claim",      emoji=emoji.CLAIM,      custom_id=f"t_claim_{self.channel_id}",      style=discord.ButtonStyle.primary)
        transcript_btn = discord.ui.Button(label="Transcript", emoji=emoji.TRANSCRIPT, custom_id=f"t_transcript_{self.channel_id}", style=discord.ButtonStyle.primary)
        close_btn      = discord.ui.Button(label="Close",      emoji=emoji.CLOSE,      custom_id=f"t_close_{self.channel_id}",      style=discord.ButtonStyle.danger)
        delete_btn     = discord.ui.Button(label="Delete",     emoji=emoji.DELETE,     custom_id=f"t_delete_{self.channel_id}",     style=discord.ButtonStyle.danger)

        lock_btn.callback       = self._lock
        unlock_btn.callback     = self._unlock
        claim_btn.callback      = self._claim
        transcript_btn.callback = self._transcript
        close_btn.callback      = self._close
        delete_btn.callback     = self._delete

        container_children = []

        if pings:
            container_children.append(TextDisplay(" ".join(pings)))
            container_children.append(Separator())

        container_children += [
            Section(
                TextDisplay(
                    f"### {emoji.TICKET} Ticket #{t_num}{cat_line}\n\n"
                    f"> Thank you for reaching out. Our staff have been notified.\n"
                    f"> Please describe your issue in as much detail as possible."
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=thumb),
                    description="Ticket",
                ),
            ),
            Separator(),
            discord.ui.ActionRow(lock_btn, unlock_btn, claim_btn, transcript_btn),
            discord.ui.ActionRow(close_btn, delete_btn),
            TextDisplay("-#  Staff use the buttons above to manage this ticket "),
        ]

        container = Container(*container_children, accent_color=EMBED_COLOR)
        self.add_item(container)

    async def _staff_check(self, interaction: discord.Interaction) -> bool:
        if _is_staff(interaction, self.module_id):
            return True
        await interaction.response.send_message(
            view=_tcv2(
                f"### {emoji.ERROR} Staff Only\n\n"
                f"> Only staff members or administrators can use ticket controls."
            ),
            ephemeral=True,
        )
        return False

    async def _lock(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        t = _store.get_ticket_by_channel(str(interaction.guild.id), interaction.channel.id)
        if not t:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Error\n\n> Could not find ticket data."), ephemeral=True
            )
        creator = interaction.guild.get_member(t["creator_id"])
        if creator:
            await interaction.channel.set_permissions(creator, send_messages=False)
        await interaction.response.send_message(
            view=_tcv2(
                f"### {emoji.LOCK} Ticket Locked\n\n> Locked by {interaction.user.mention}.",
                thumbnail_url=interaction.user.display_avatar.url,
            )
        )

    async def _unlock(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        t = _store.get_ticket_by_channel(str(interaction.guild.id), interaction.channel.id)
        if not t:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Error\n\n> Could not find ticket data."), ephemeral=True
            )
        creator = interaction.guild.get_member(t["creator_id"])
        if creator:
            await interaction.channel.set_permissions(creator, send_messages=True)
        await interaction.response.send_message(
            view=_tcv2(
                f"### {emoji.UNLOCK} Ticket Unlocked\n\n> Unlocked by {interaction.user.mention}.",
                thumbnail_url=interaction.user.display_avatar.url,
            )
        )

    async def _claim(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.send_message(
            view=_tcv2(
                f"### {emoji.CLAIM} Ticket Claimed\n\n> Claimed by {interaction.user.mention}.",
                thumbnail_url=interaction.user.display_avatar.url,
            )
        )

    async def _transcript(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        await _send_transcript_dm(interaction.user, interaction.channel)
        await interaction.followup.send(
            view=_tcv2(f"### {emoji.SUCCESS} Transcript Sent\n\n> Check your DMs for the transcript."),
            ephemeral=True,
        )

    async def _close(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        t = _store.get_ticket_by_channel(str(interaction.guild.id), interaction.channel.id)
        if not t:
            return await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} Error\n\n> Could not find ticket data."), ephemeral=True
            )
        await self.cog._perform_close(
            guild=interaction.guild,
            channel=interaction.channel,
            ticket_data=t,
            closed_by=interaction.user,
        )
        self.stop()

    async def _delete(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        t = _store.get_ticket_by_channel(str(interaction.guild.id), interaction.channel.id)
        if t and not t.get("closed"):
            await self.cog._perform_close(
                guild=interaction.guild,
                channel=interaction.channel,
                ticket_data=t,
                closed_by=interaction.user,
            )
        await interaction.followup.send(
            view=_tcv2(f"### {emoji.DELETE} Deleting\n\n> This ticket channel will be deleted in **10 seconds**."),
            ephemeral=True,
        )
        await asyncio.sleep(10)
        if t:
            _store.delete_ticket(str(interaction.guild.id), self.channel_id)
        try:
            await interaction.channel.delete()
        except Exception:
            pass
        self.stop()


# ─────────────────────────── CLOSED TICKET ACTIONS VIEW ─────────────────────────── #

class ClosedTicketActionsView(discord.ui.LayoutView):
    def __init__(self, cog, channel_id: int, module_id: str, closed_by: discord.Member = None):
        super().__init__(timeout=None)
        self.cog        = cog
        self.channel_id = channel_id
        self.module_id  = module_id
        self._build(closed_by)

    def _build(self, closed_by: discord.Member = None):
        self.clear_items()
        thumb       = closed_by.display_avatar.url if closed_by else PLACEHOLDER_AVATAR
        closer_text = closed_by.mention if closed_by else "Staff"

        reopen_btn     = discord.ui.Button(label="Reopen",     emoji=emoji.REOPEN,     custom_id=f"tc_reopen_{self.channel_id}",     style=discord.ButtonStyle.success)
        transcript_btn = discord.ui.Button(label="Transcript", emoji=emoji.TRANSCRIPT, custom_id=f"tc_transcript_{self.channel_id}", style=discord.ButtonStyle.primary)
        delete_btn     = discord.ui.Button(label="Delete",     emoji=emoji.DELETE,     custom_id=f"tc_delete_{self.channel_id}",     style=discord.ButtonStyle.danger)

        reopen_btn.callback     = self._reopen
        transcript_btn.callback = self._transcript
        delete_btn.callback     = self._delete

        container = Container(
            Section(
                TextDisplay(
                    f"### {emoji.LOCK} Ticket Closed\n\n"
                    f"> Closed by {closer_text}.\n"
                    f"> Use the buttons below to reopen, save a transcript, or delete this ticket."
                ),
                accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumb), description="Closed"),
            ),
            Separator(),
            discord.ui.ActionRow(reopen_btn, transcript_btn, delete_btn),
            TextDisplay("-#  Ticket System "),
            accent_color=0x5865F2,
        )

        self.add_item(container)

    async def _staff_check(self, interaction: discord.Interaction) -> bool:
        if _is_staff(interaction, self.module_id):
            return True
        await interaction.response.send_message(
            view=_tcv2(
                f"### {emoji.ERROR} Staff Only\n\n"
                f"> Only staff members or administrators can use ticket controls."
            ),
            ephemeral=True,
        )
        return False

    async def _reopen(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        t = _store.get_ticket_by_channel(str(interaction.guild.id), self.channel_id)
        mod = _store.get_module(str(interaction.guild.id), self.module_id)

        # Move channel back to open category
        if mod and mod.get("open_ticket_category_id"):
            orig_cat = interaction.guild.get_channel(int(mod["open_ticket_category_id"]))
            if orig_cat:
                await interaction.channel.edit(category=orig_cat)

        # Restore ticket creator permissions
        if t:
            creator = interaction.guild.get_member(t["creator_id"])
            if creator:
                await interaction.channel.set_permissions(creator, view_channel=True, send_messages=True)

            # Rename channel back to open format
            creator_name = (creator.name if creator else "unknown")[:15].lower()
            try:
                await interaction.channel.edit(
                    name=f"ticket-{t.get('ticket_id', 0):04d}-{creator_name}"
                )
            except Exception:
                pass

        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "UPDATE tickets SET closed=0, closed_by=NULL, closed_at=NULL WHERE guild_id=? AND channel_id=?",
            (str(interaction.guild.id), self.channel_id),
        )
        conn.commit()
        conn.close()

        await interaction.channel.send(
            view=_tcv2(
                f"### {emoji.REOPEN} Ticket Reopened\n\n> Reopened by {interaction.user.mention}.",
                thumbnail_url=interaction.user.display_avatar.url,
            )
        )
        ticket_number = t.get("ticket_id", 0) if t else 0
        creator_obj   = interaction.guild.get_member(t["creator_id"]) if t else None
        cat_label     = t.get("category_label") if t else None
        await interaction.channel.send(
            view=TicketActionsView(self.cog, self.channel_id, self.module_id, ticket_number, creator_obj, cat_label)
        )
        try:
            await interaction.message.edit(view=None)
        except Exception:
            pass
        self.stop()

    async def _transcript(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        success = await _send_transcript_dm(interaction.user, interaction.channel)
        if success:
            await interaction.followup.send(
                view=_tcv2(f"### {emoji.SUCCESS} Transcript Sent\n\n> Check your DMs for the transcript."),
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} DM Failed\n\n> Could not send transcript. Please enable DMs from server members."),
                ephemeral=True,
            )

    async def _delete(self, interaction: discord.Interaction):
        if not await self._staff_check(interaction):
            return
        await interaction.response.defer(ephemeral=True)
        try:
            await interaction.followup.send(
                view=_tcv2(f"### {emoji.DELETE} Deleting\n\n> This ticket channel will be deleted in **10 seconds**."),
                ephemeral=True,
            )
        except Exception:
            pass
        await asyncio.sleep(10)
        _store.delete_ticket(str(interaction.guild.id), self.channel_id)
        try:
            await interaction.channel.delete()
        except Exception:
            pass


# ─────────────────────────── TRANSCRIPT HELPER ─────────────────────────── #

async def _send_transcript_dm(user: discord.Member, channel: discord.TextChannel) -> bool:
    try:
        messages = [m async for m in channel.history(limit=None, oldest_first=True)]
        content  = f"Transcript for ticket: {channel.name}\n"
        content += f"Generated at: {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
        content += "=" * 60 + "\n\n"
        for m in messages:
            ts = m.created_at.strftime('%Y-%m-%d %H:%M:%S')
            attachments = ""
            if m.attachments:
                attachments = " [Attachments: " + ", ".join(a.url for a in m.attachments) + "]"
            content += f"[{ts}] {m.author.display_name} ({m.author.id}): {m.clean_content}{attachments}\n"
        file = discord.File(io.BytesIO(content.encode()), filename=f"transcript-{channel.name}.txt")
        await user.send(content=f"📄 Transcript for **{channel.name}**", file=file)
        return True
    except Exception:
        return False


# ─────────────────────────── PANEL EMBED EDITOR ─────────────────────────── #

class PanelEmbedEditorModal(discord.ui.Modal, title="Edit Panel Embed"):
    def __init__(self, mod: dict, edit_view: "TicketModuleEditView"):
        super().__init__()
        self.edit_view = edit_view

        existing_color = mod.get("panel_color", EMBED_COLOR) or EMBED_COLOR

        self.panel_title = discord.ui.TextInput(
            label="Title",
            placeholder="e.g. Support Tickets",
            default=(mod.get("panel_title") or "Support Tickets")[:100],
            required=False,
            max_length=100,
        )
        self.panel_description = discord.ui.TextInput(
            label="Description",
            placeholder="e.g. Select a department below to open a ticket.",
            default=(mod.get("panel_description") or "Click below to open a ticket.")[:2000],
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=2000,
        )
        self.panel_footer = discord.ui.TextInput(
            label="Footer Text",
            placeholder="e.g.  Ticket System ",
            default=(mod.get("panel_footer") or " Ticket System ")[:200],
            required=False,
            max_length=200,
        )
        self.panel_thumbnail = discord.ui.TextInput(
            label="Thumbnail URL (top-right corner)",
            placeholder="https://example.com/image.png (leave blank for none)",
            default=(mod.get("panel_thumbnail") or "")[:500],
            required=False,
            max_length=500,
        )
        self.panel_color_hex = discord.ui.TextInput(
            label="Accent Color (Hex)",
            placeholder="e.g. #2B2D31",
            default=f"#{existing_color:06X}",
            required=False,
            max_length=10,
        )

        self.add_item(self.panel_title)
        self.add_item(self.panel_description)
        self.add_item(self.panel_footer)
        self.add_item(self.panel_thumbnail)
        self.add_item(self.panel_color_hex)

    async def on_submit(self, interaction: discord.Interaction):
        color_str = self.panel_color_hex.value.strip().lstrip("#")
        try:
            color_int = int(color_str, 16)
        except ValueError:
            color_int = EMBED_COLOR

        thumb = self.panel_thumbnail.value.strip()
        if thumb and not thumb.startswith(("http://", "https://")):
            thumb = ""

        await interaction.response.defer()
        _store.update_module(
            str(interaction.guild.id),
            self.edit_view.module_id,
            panel_title=self.panel_title.value.strip() or "Support Tickets",
            panel_description=self.panel_description.value.strip() or "Click below to open a ticket.",
            panel_footer=self.panel_footer.value.strip() or " Ticket System ",
            panel_thumbnail=thumb,
            panel_color=color_int,
        )
        await self.edit_view._refresh(interaction)


# ─────────────────────────── PANEL IMAGE EDITOR ─────────────────────────── #

class PanelImageEditorModal(discord.ui.Modal, title="Set Panel Image"):
    """Separate modal for the large panel image (shown below description)."""

    def __init__(self, mod: dict, edit_view: "TicketModuleEditView"):
        super().__init__()
        self.edit_view = edit_view

        self.panel_image = discord.ui.TextInput(
            label="Image URL (banner below description)",
            placeholder="https://example.com/banner.png (leave blank to remove)",
            default=(mod.get("panel_image") or "")[:500],
            required=False,
            max_length=500,
        )
        self.add_item(self.panel_image)

    async def on_submit(self, interaction: discord.Interaction):
        image_url = self.panel_image.value.strip()
        if image_url and not image_url.startswith(("http://", "https://")):
            image_url = ""
        await interaction.response.defer()
        _store.update_module(
            str(interaction.guild.id),
            self.edit_view.module_id,
            panel_image=image_url,
        )
        await self.edit_view._refresh(interaction)


# ─────────────────────────── DROPDOWN OPTIONS EDITOR ─────────────────────────── #

class DropdownOptionModal(discord.ui.Modal, title="Add Dropdown Option"):
    def __init__(self, manage_view: "ManageDropdownOptionsView"):
        super().__init__()
        self.manage_view = manage_view

        self.opt_label = discord.ui.TextInput(
            label="Label",
            placeholder="e.g. Help & Support",
            max_length=100,
        )
        self.opt_description = discord.ui.TextInput(
            label="Description",
            placeholder="e.g. General inquiries & assistance.",
            required=False,
            max_length=100,
        )
        self.opt_emoji = discord.ui.TextInput(
            label="Emoji",
            placeholder="e.g. 🎫 or <:custom:12345>",
            required=False,
            max_length=50,
        )
        self.add_item(self.opt_label)
        self.add_item(self.opt_description)
        self.add_item(self.opt_emoji)

    async def on_submit(self, interaction: discord.Interaction):
        mod  = _store.get_module(str(interaction.guild.id), self.manage_view.module_id)
        opts = list(mod.get("dropdown_options", []) or [])
        label = self.opt_label.value.strip()
        if not label:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Invalid\n\n> Label cannot be empty."), ephemeral=True
            )
        value = re.sub(r'[^a-z0-9_]', '', label.lower().replace(" ", "_"))[:100] or f"opt_{len(opts)}"
        new_opt = {"label": label, "value": value}
        desc = self.opt_description.value.strip()
        em   = self.opt_emoji.value.strip()
        if desc:
            new_opt["description"] = desc
        if em:
            new_opt["emoji"] = em
        opts.append(new_opt)
        await interaction.response.defer()
        _store.update_module(str(interaction.guild.id), self.manage_view.module_id, dropdown_options=opts)
        self.manage_view._build()
        if interaction.message is not None:
            await interaction.message.edit(view=self.manage_view)
        else:
            await interaction.edit_original_response(view=self.manage_view)


class ManageDropdownOptionsView(discord.ui.LayoutView):
    def __init__(self, cog, ctx: commands.Context, module_id: str, parent_view: "TicketModuleEditView"):
        super().__init__(timeout=60)
        self.cog         = cog
        self.ctx         = ctx
        self.module_id   = module_id
        self.parent_view = parent_view
        self._build()

    def _build(self):
        self.clear_items()
        mod  = _store.get_module(str(self.ctx.guild.id), self.module_id)
        opts = mod.get("dropdown_options", []) if mod else []

        lines = [f"### {emoji.SETTINGS} Dropdown Options\n"]
        if not opts:
            lines.append("> No options configured yet.")
        else:
            for i, opt in enumerate(opts, 1):
                em = opt.get("emoji", "")
                lines.append(f"> **{i}.** {em} **{opt['label']}** — {opt.get('description', '')}")

        add_btn  = discord.ui.Button(label="Add Option", style=discord.ButtonStyle.green,   emoji=emoji.CREATE, custom_id="ddo_add")
        clr_btn  = discord.ui.Button(label="Clear All",  style=discord.ButtonStyle.red,     emoji=emoji.DELETE, custom_id="ddo_clear")
        back_btn = discord.ui.Button(label="Back",       style=discord.ButtonStyle.blurple, emoji=emoji.BACK,   custom_id="ddo_back")

        add_btn.callback  = self._add
        clr_btn.callback  = self._clear
        back_btn.callback = self._back

        container = Container(accent_color=EMBED_COLOR)
        container.add_item(TextDisplay("\n".join(lines)))
        container.add_item(Separator())
        container.add_item(discord.ui.ActionRow(add_btn, clr_btn, back_btn))

        if opts:
            remove_select = discord.ui.Select(
                placeholder="Select an option to remove",
                custom_id="ddo_remove",
                options=[
                    discord.SelectOption(label=opt["label"], value=str(i), description=opt.get("description", ""))
                    for i, opt in enumerate(opts)
                ],
            )
            remove_select.callback = self._remove
            container.add_item(discord.ui.ActionRow(remove_select))

        self.add_item(container)

    async def _add(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this."), ephemeral=True
            )
        await interaction.response.send_modal(DropdownOptionModal(self))

    async def _clear(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this."), ephemeral=True
            )
        await interaction.response.defer()
        _store.update_module(str(self.ctx.guild.id), self.module_id, dropdown_options=[])
        self._build()
        await interaction.message.edit(view=self)

    async def _remove(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this."), ephemeral=True
            )
        idx = int((interaction.data or {}).get("values", ["0"])[0])
        mod = _store.get_module(str(self.ctx.guild.id), self.module_id)
        opts = list(mod.get("dropdown_options", []) or [])
        if 0 <= idx < len(opts):
            opts.pop(idx)
        await interaction.response.defer()
        _store.update_module(str(self.ctx.guild.id), self.module_id, dropdown_options=opts)
        self._build()
        await interaction.message.edit(view=self)

    async def _back(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this."), ephemeral=True
            )
        await interaction.response.defer()
        # FIX: rebuild parent with its own summary content
        self.parent_view._rebuild(summary_text=_embed_to_content(self.parent_view._make_embed()))
        await interaction.message.edit(view=self.parent_view)


# ─────────────────────────── TICKET SETUP VIEW ─────────────────────────── #

class TicketSetupView(discord.ui.LayoutView):
    def __init__(self, cog, ctx: commands.Context):
        super().__init__(timeout=80)
        self.cog          = cog
        self.ctx          = ctx
        self.current_page = 0
        self.cancelled    = False

    def _settings_cache(self) -> dict:
        return _store.get_settings(str(self.ctx.guild.id))

    def _make_embed(self) -> discord.Embed:
        cache = self._settings_cache()
        embed = discord.Embed(title="Ticket Setup", description="Here you can setup the ticket system\n\n", color=0x57F287)
        embed.set_author(
            name=self.ctx.guild.name,
            icon_url=self.ctx.guild.icon.url if self.ctx.guild.icon else self.ctx.bot.user.display_avatar.url,
        )
        if not cache:
            embed.description += "**No ticket module is setup yet.**"
            embed.set_footer(text="Page 1/1")
        else:
            if self.current_page >= len(cache):
                self.current_page = len(cache) - 1
            mod_id   = list(cache.keys())[self.current_page]
            mod_data = cache[mod_id]
            roles_text   = ", ".join(f"<@&{r}>" for r in _support_roles_parse(mod_data.get("support_roles", []))) or "`Not Set Yet`"
            open_cat     = mod_data.get("open_ticket_category_id")
            closed_cat   = mod_data.get("closed_ticket_category_id")
            panel_ch     = mod_data.get("ticket_panel_channel_id")
            panel_msg    = mod_data.get("ticket_panel_message_id")
            panel_style  = (mod_data.get("panel_style", "button") or "button").capitalize()
            button_label = mod_data.get("button_label", "Open Ticket") or "Open Ticket"
            opts_count   = len(mod_data.get("dropdown_options", []) or [])
            _t_lim      = mod_data.get("ticket_limit", 0)
            _lim_str    = "Unlimited" if _t_lim == 0 else str(_t_lim)
            embed.description += (
                f"> {emoji.ID} **Module ID:** `{mod_id}`\n"
                f"> {emoji.TICKET} **Enabled:** {emoji.ENABLED_BUNDLE if mod_data.get('enabled') else emoji.DISABLED_BUNDLE}\n"
                f"> {emoji.GUILD} **Guild ID:** `{mod_data.get('guild_id')}`\n"
                f"> {emoji.ROLE} **Support Roles:** {roles_text}\n"
                f"> {emoji.LIMIT} **Ticket Limit:** `{_lim_str}`\n"
                f"> {emoji.MESSAGE} **Panel Style:** `{panel_style}`\n"
                f"> {emoji.MESSAGE} **Button Label:** `{button_label}`\n"
                f"> {emoji.MESSAGE} **Dropdown Options:** `{opts_count}`\n"
                f"> {emoji.CATEGORY} **Open Category:** {f'<#{open_cat}>' if open_cat else '`Not Set Yet`'}\n"
                f"> {emoji.CATEGORY} **Closed Category:** {f'<#{closed_cat}>' if closed_cat else '`Not Set Yet`'}\n"
                f"> {emoji.CHANNEL} **Panel Channel:** {f'<#{panel_ch}>' if panel_ch else '`Not Set Yet`'}\n"
                f"> {emoji.MESSAGE} **Panel Message:** "
                + (f"[Click Here](https://discord.com/channels/{self.ctx.guild.id}/{panel_ch}/{panel_msg})" if panel_msg else "`Not Set Yet`")
                + "\n"
            )
            embed.set_footer(text=f"Page {self.current_page + 1}/{len(cache)}")
        return embed

    def _rebuild(self, disabled: bool = False, summary_text: str = "") -> "TicketSetupView":
        self.clear_items()
        cache = self._settings_cache()

        prev_btn = discord.ui.Button(label="Previous", style=discord.ButtonStyle.blurple, emoji=emoji.PREVIOUS, disabled=(self.current_page <= 0),                                                custom_id="nav_prev")
        stop_btn = discord.ui.Button(label="Stop",     style=discord.ButtonStyle.red,     emoji=emoji.STOP,     disabled=(len(cache) <= 1),                                                        custom_id="nav_stop")
        next_btn = discord.ui.Button(label="Next",     style=discord.ButtonStyle.blurple, emoji=emoji.NEXT,     disabled=(self.current_page >= len(cache) - 1 or len(cache) <= 1),                 custom_id="nav_next")
        prev_btn.callback = self._prev
        stop_btn.callback = self._stop
        next_btn.callback = self._next

        create_btn = discord.ui.Button(label="Create",      style=discord.ButtonStyle.green, emoji=emoji.CREATE, custom_id="act_create")
        delete_btn = discord.ui.Button(label="Delete This", style=discord.ButtonStyle.red,   emoji=emoji.DELETE, custom_id="act_delete")
        create_btn.callback = self._create
        delete_btn.callback = self._delete

        container = Container(accent_color=EMBED_COLOR)
        if summary_text:
            container.add_item(TextDisplay(summary_text))
            container.add_item(Separator())

        container.add_item(discord.ui.ActionRow(prev_btn, stop_btn, next_btn))
        container.add_item(discord.ui.ActionRow(create_btn, delete_btn))

        if cache:
            edit_select = discord.ui.Select(
                placeholder="Select a ticket module to edit",
                options=[discord.SelectOption(label=f"Module {mid}", value=mid) for mid in cache],
                min_values=1, max_values=1, custom_id="edit_select",
            )
            edit_select.callback = self._edit_select
            container.add_item(discord.ui.ActionRow(edit_select))

        if disabled:
            for comp in container.children:
                if hasattr(comp, "children"):
                    for child in comp.children:
                        if hasattr(child, "disabled"):
                            child.disabled = True
                elif hasattr(comp, "disabled"):
                    comp.disabled = True

        self.add_item(container)
        return self

    def _auth(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.ctx.author.id

    async def _prev(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        self.current_page -= 1
        self._rebuild(summary_text=_embed_to_content(self._make_embed()))
        await interaction.response.edit_message(view=self)

    async def _stop(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        self.cancelled = True
        self._rebuild(disabled=True, summary_text=_embed_to_content(self._make_embed()))
        await interaction.response.edit_message(view=self)
        self.stop()

    async def _next(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        self.current_page += 1
        self._rebuild(summary_text=_embed_to_content(self._make_embed()))
        await interaction.response.edit_message(view=self)

    async def _create(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        new_module_id = _store.insert_module(str(self.ctx.guild.id))
        edit_view = TicketModuleEditView(self.cog, self.ctx, new_module_id)
        edit_view._rebuild(summary_text=_embed_to_content(edit_view._make_embed()))
        await interaction.message.edit(view=edit_view)

    async def _delete(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        cache = self._settings_cache()
        if not cache:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Nothing to delete\n\n> No modules exist."), ephemeral=True
            )
        await interaction.response.defer()
        mod_id   = list(cache.keys())[self.current_page]
        mod_data = cache.get(mod_id, {})
        try:
            panel_ch = self.ctx.guild.get_channel(mod_data.get("ticket_panel_channel_id"))
            if panel_ch and mod_data.get("ticket_panel_message_id"):
                try:
                    msg = await panel_ch.fetch_message(mod_data["ticket_panel_message_id"])
                    await msg.delete()
                except Exception:
                    pass
        except Exception:
            pass
        _store.delete_module(str(self.ctx.guild.id), mod_id)
        if self.current_page > 0:
            self.current_page -= 1
        self._rebuild(summary_text=_embed_to_content(self._make_embed()))
        await interaction.message.edit(view=self)

    async def _edit_select(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        selected = (interaction.data or {}).get("values", [])
        if not selected:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} No Selection\n\n> No module selected."), ephemeral=True
            )
        mod_id   = selected[0]
        mod_data = _store.get_module(str(self.ctx.guild.id), mod_id)
        if not mod_data:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.defer()
        edit_view = TicketModuleEditView(self.cog, self.ctx, mod_id)
        edit_view._rebuild(summary_text=_embed_to_content(edit_view._make_embed()))
        await interaction.message.edit(view=edit_view)


# ─────────────────────────── MODULE EDIT VIEW ─────────────────────────── #

class TicketModuleEditView(discord.ui.LayoutView):
    def __init__(self, cog, ctx: commands.Context, module_id: str):
        super().__init__(timeout=80)
        self.cog       = cog
        self.ctx       = ctx
        self.module_id = module_id

    def _mod(self) -> dict | None:
        return _store.get_module(str(self.ctx.guild.id), self.module_id)

    def _make_embed(self) -> discord.Embed:
        mod = self._mod()
        if not mod:
            return discord.Embed(title=f"Edit Module {self.module_id}", description="Module not found.", color=0xFF0000)
        embed = discord.Embed(title=f"Edit Ticket Module {self.module_id}", description="Configure this ticket module below.", color=0x57F287)
        roles_text   = ", ".join(f"<@&{r}>" for r in _support_roles_parse(mod.get("support_roles", []))) or "`Not Set Yet`"
        panel_style  = (mod.get("panel_style", "button") or "button").capitalize()
        button_label = mod.get("button_label", "Open Ticket") or "Open Ticket"
        opts_count   = len(mod.get("dropdown_options", []) or [])
        panel_image  = mod.get("panel_image") or ""
        _t_limit     = mod.get("ticket_limit", 0)
        _limit_disp  = "`Unlimited`" if _t_limit == 0 else f"`{_t_limit}` per user"
        embed.add_field(name="Enabled",           value=f"{emoji.ENABLED_BUNDLE if mod.get('enabled') else emoji.DISABLED_BUNDLE}", inline=True)
        embed.add_field(name="Ticket Limit",      value=_limit_disp, inline=True)
        embed.add_field(name="Panel Style",       value=f"`{panel_style}`", inline=True)
        embed.add_field(name="Button Label",      value=f"`{button_label}`", inline=True)
        embed.add_field(name="Dropdown Options",  value=f"`{opts_count}` configured", inline=True)
        embed.add_field(name="Panel Image", value="`Set`" if panel_image else "`Not Set`", inline=True)
        embed.add_field(name="\u200b",            value="\u200b", inline=False)
        open_cat   = mod.get("open_ticket_category_id")
        closed_cat = mod.get("closed_ticket_category_id")
        panel_ch   = mod.get("ticket_panel_channel_id")
        panel_msg  = mod.get("ticket_panel_message_id")
        embed.add_field(name="Open Category",   value=f"<#{open_cat}>" if open_cat else "`Not Set Yet`", inline=True)
        embed.add_field(name="Closed Category", value=f"<#{closed_cat}>" if closed_cat else "`Not Set Yet`", inline=True)
        embed.add_field(name="\u200b",          value="\u200b", inline=False)
        embed.add_field(name="Panel Channel",   value=f"<#{panel_ch}>" if panel_ch else "`Not Set Yet`", inline=True)
        embed.add_field(
            name="Panel Message",
            value=(f"[Click Here](https://discord.com/channels/{self.ctx.guild.id}/{panel_ch}/{panel_msg})" if panel_msg else "`Not Set Yet`"),
            inline=True,
        )
        embed.add_field(name="\u200b",        value="\u200b", inline=False)
        embed.add_field(name="Support Roles", value=roles_text, inline=True)
        embed.add_field(name="Panel Title",   value=f"`{mod.get('panel_title', 'Support Tickets') or 'Support Tickets'}`", inline=True)
        embed.add_field(name="Panel Color",   value=f"`#{(mod.get('panel_color') or EMBED_COLOR):06X}`", inline=True)
        created = mod.get("created_at")
        if created and isinstance(created, datetime.datetime):
            ts = int(created.timestamp())
            embed.add_field(name="Created At", value=f"<t:{ts}:F>", inline=True)
        embed.set_footer(
            text=f"Module: {self.module_id}",
            icon_url=self.ctx.guild.icon.url if self.ctx.guild.icon else self.ctx.bot.user.display_avatar.url,
        )
        embed.set_author(
            name=self.ctx.guild.name,
            icon_url=self.ctx.guild.icon.url if self.ctx.guild.icon else self.ctx.bot.user.display_avatar.url,
        )
        return embed

    def _rebuild(self, disabled: bool = False, summary_text: str = "") -> "TicketModuleEditView":
        self.clear_items()
        mod = self._mod()

        # FIX 3: determine style once so we can grey-out irrelevant controls
        is_dropdown = (mod.get("panel_style", "button") or "button") == "dropdown" if mod else False

        toggle_btn = discord.ui.Button(
            label="Enable" if not (mod and mod.get("enabled")) else "Disable",
            style=discord.ButtonStyle.green if not (mod and mod.get("enabled")) else discord.ButtonStyle.gray,
            emoji=emoji.ENABLED if not (mod and mod.get("enabled")) else emoji.DISABLED,
            custom_id="mod_toggle",
        )
        limit_btn = discord.ui.Button(label="Set Limit",    style=discord.ButtonStyle.blurple, emoji=emoji.LIMIT,    custom_id="mod_limit")
        style_btn = discord.ui.Button(label="Toggle Style", style=discord.ButtonStyle.blurple, emoji=emoji.SETTINGS, custom_id="mod_style")
        back_btn  = discord.ui.Button(label="Back",         style=discord.ButtonStyle.red,     emoji=emoji.BACK,     custom_id="mod_back")
        toggle_btn.callback = self._toggle
        limit_btn.callback  = self._set_limit
        style_btn.callback  = self._toggle_style
        back_btn.callback   = self._back

        # FIX 3: Button Label only usable in button mode; Dropdown Options only in dropdown mode
        button_label_btn = discord.ui.Button(
            label="Set Button Text",
            style=discord.ButtonStyle.blurple if not is_dropdown else discord.ButtonStyle.gray,
            emoji=emoji.MESSAGE,
            custom_id="mod_button_label",
            disabled=is_dropdown,                   # ← greyed out when dropdown style
        )
        edit_embed_btn = discord.ui.Button(
            label="Edit Panel Embed",
            style=discord.ButtonStyle.blurple,
            emoji=emoji.SETTINGS,
            custom_id="mod_edit_embed",
        )
        manage_opts_btn = discord.ui.Button(
            label="Dropdown Options",
            style=discord.ButtonStyle.blurple if is_dropdown else discord.ButtonStyle.gray,
            emoji=emoji.TICKET,
            custom_id="mod_dropdown_opts",
            disabled=not is_dropdown,               # ← greyed out when button style
        )
        set_image_btn = discord.ui.Button(
            label="Set Image",
            style=discord.ButtonStyle.blurple,
            emoji=emoji.MESSAGE,
            custom_id="mod_set_image",
        )
        button_label_btn.callback = self._set_button_label
        edit_embed_btn.callback   = self._edit_embed
        manage_opts_btn.callback  = self._manage_dropdown_opts
        set_image_btn.callback    = self._set_image

        has_panel_ch = bool(mod and mod.get("ticket_panel_channel_id"))
        send_panel_btn = discord.ui.Button(
            label="Send Panel",
            style=discord.ButtonStyle.green,
            emoji=emoji.MESSAGE,
            custom_id="mod_send_panel",
            disabled=not has_panel_ch,
        )
        send_panel_btn.callback = self._send_panel

        open_cat_select = discord.ui.ChannelSelect(channel_types=[discord.ChannelType.category], placeholder="Select a Category for Open Tickets",   max_values=1, min_values=0, custom_id="mod_open_cat")
        open_cat_select.callback = self._open_cat

        closed_cat_select = discord.ui.ChannelSelect(channel_types=[discord.ChannelType.category], placeholder="Select a Category for Closed Tickets", max_values=1, min_values=0, custom_id="mod_closed_cat")
        closed_cat_select.callback = self._closed_cat

        panel_ch_select = discord.ui.ChannelSelect(channel_types=[discord.ChannelType.text], placeholder="Select a Channel for Ticket Panel",         max_values=1, min_values=0, custom_id="mod_panel_ch")
        panel_ch_select.callback = self._panel_ch

        support_roles_select = discord.ui.RoleSelect(placeholder="Select Support Roles", max_values=10, min_values=0, custom_id="mod_support_roles")
        support_roles_select.callback = self._support_roles

        container = Container(accent_color=EMBED_COLOR)
        if summary_text:
            container.add_item(TextDisplay(summary_text))
            container.add_item(Separator())

        container.add_item(discord.ui.ActionRow(toggle_btn, limit_btn, style_btn, back_btn))
        container.add_item(discord.ui.ActionRow(button_label_btn, edit_embed_btn, manage_opts_btn, set_image_btn))
        container.add_item(discord.ui.ActionRow(send_panel_btn))
        container.add_item(discord.ui.ActionRow(open_cat_select))
        container.add_item(discord.ui.ActionRow(closed_cat_select))
        container.add_item(discord.ui.ActionRow(panel_ch_select))
        container.add_item(discord.ui.ActionRow(support_roles_select))

        if disabled:
            for comp in container.children:
                if hasattr(comp, "children"):
                    for child in comp.children:
                        if hasattr(child, "disabled"):
                            child.disabled = True
                elif hasattr(comp, "disabled"):
                    comp.disabled = True

        self.add_item(container)
        return self

    def _auth(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.ctx.author.id

    async def _refresh(self, interaction: discord.Interaction):
        self._rebuild(summary_text=_embed_to_content(self._make_embed()))
        if interaction.message is not None:
            await interaction.message.edit(view=self)
        else:
            await interaction.edit_original_response(view=self)

    async def _back(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        setup_view = TicketSetupView(self.cog, self.ctx)
        setup_view._rebuild(summary_text=_embed_to_content(setup_view._make_embed()))
        await interaction.message.edit(view=setup_view)

    async def _toggle(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.defer()
        _store.update_module(str(self.ctx.guild.id), self.module_id, enabled=not mod.get("enabled", False))
        await self._refresh(interaction)

    async def _toggle_style(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.defer()
        current_style = (mod.get("panel_style", "button") or "button")
        new_style = "dropdown" if current_style == "button" else "button"
        _store.update_module(str(self.ctx.guild.id), self.module_id, panel_style=new_style)
        await self._refresh(interaction)

    async def _set_limit(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )

        mod_id        = self.module_id
        edit_ref      = self
        ctx_ref       = self.ctx
        current_limit = mod.get("ticket_limit", 0)

        class LimitModal(discord.ui.Modal, title="Set Ticket Limit"):
            def __init__(self_modal):
                super().__init__()
                self_modal.limit_field = discord.ui.TextInput(
                    label="Tickets per user (0 = unlimited)",
                    placeholder="0 = unlimited, 1 = one at a time, etc.",
                    default=str(current_limit),
                    required=True,
                )
                self_modal.add_item(self_modal.limit_field)

            async def on_submit(self_modal, interaction: discord.Interaction):
                try:
                    new_limit = int(self_modal.limit_field.value)
                    if new_limit < 0:
                        raise ValueError
                except ValueError:
                    return await interaction.response.send_message(
                        view=_tcv2(f"### {emoji.ERROR} Invalid\n\n> Ticket limit must be 0 (unlimited) or a positive integer."), ephemeral=True
                    )
                await interaction.response.defer()
                _store.update_module(str(ctx_ref.guild.id), mod_id, ticket_limit=new_limit)
                await edit_ref._refresh(interaction)

        await interaction.response.send_modal(LimitModal())

    async def _set_button_label(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )

        mod_id        = self.module_id
        edit_ref      = self
        ctx_ref       = self.ctx
        current_label = mod.get("button_label", "Open Ticket")

        class ButtonLabelModal(discord.ui.Modal, title="Set Button Label"):
            def __init__(self_modal):
                super().__init__()
                self_modal.label_field = discord.ui.TextInput(
                    label="Button label",
                    placeholder="e.g. Open Ticket",
                    default=str(current_label),
                    required=True,
                    max_length=80,
                )
                self_modal.add_item(self_modal.label_field)

            async def on_submit(self_modal, interaction: discord.Interaction):
                label = self_modal.label_field.value.strip()
                if not label:
                    return await interaction.response.send_message(
                        view=_tcv2(f"### {emoji.ERROR} Invalid\n\n> Button label cannot be empty."), ephemeral=True
                    )
                await interaction.response.defer()
                _store.update_module(str(ctx_ref.guild.id), mod_id, button_label=label)
                await edit_ref._refresh(interaction)

        await interaction.response.send_modal(ButtonLabelModal())

    async def _edit_embed(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.send_modal(PanelEmbedEditorModal(mod, self))

    async def _set_image(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.send_modal(PanelImageEditorModal(mod, self))

    async def _manage_dropdown_opts(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        opts_view = ManageDropdownOptionsView(self.cog, self.ctx, self.module_id, self)
        await interaction.message.edit(view=opts_view)

    async def _send_panel(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        if not mod:
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Module not found."), ephemeral=True
            )
        await interaction.response.defer()
        panel_ch = self.ctx.guild.get_channel(mod.get("ticket_panel_channel_id"))
        if not panel_ch:
            return await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} Error\n\n> Panel channel not found. Please select a channel first."), ephemeral=True
            )
        if mod.get("ticket_panel_message_id"):
            try:
                old_msg = await panel_ch.fetch_message(mod["ticket_panel_message_id"])
                await old_msg.delete()
            except Exception:
                pass

        # FIX 4: build fresh view from current mod data, then register it for persistence
        panel_view = TicketPanelView(self.cog, self.module_id, self.ctx.guild.id, mod)
        msg = await panel_ch.send(view=panel_view)
        _store.update_module(str(self.ctx.guild.id), self.module_id, ticket_panel_message_id=msg.id)

        # Register the newly sent panel view so its callbacks survive bot restarts
        self.cog.bot.add_view(panel_view, message_id=msg.id)

        await self._refresh(interaction)

    async def _open_cat(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        values = (interaction.data or {}).get("values", [])
        new_id = int(values[0]) if values else None
        _store.update_module(str(self.ctx.guild.id), self.module_id, open_ticket_category_id=new_id)
        await self._refresh(interaction)

    async def _closed_cat(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        values = (interaction.data or {}).get("values", [])
        new_id = int(values[0]) if values else None
        _store.update_module(str(self.ctx.guild.id), self.module_id, closed_ticket_category_id=new_id)
        await self._refresh(interaction)

    async def _panel_ch(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        mod = self._mod()
        await interaction.response.defer()
        values = (interaction.data or {}).get("values", [])
        new_id = int(values[0]) if values else None
        if mod and mod.get("ticket_panel_channel_id") and mod.get("ticket_panel_message_id"):
            try:
                old_ch = self.ctx.guild.get_channel(mod["ticket_panel_channel_id"])
                if old_ch:
                    old_msg = await old_ch.fetch_message(mod["ticket_panel_message_id"])
                    await old_msg.delete()
            except Exception:
                pass
        _store.update_module(str(self.ctx.guild.id), self.module_id, ticket_panel_channel_id=new_id, ticket_panel_message_id=None)
        await self._refresh(interaction)

    async def _support_roles(self, interaction: discord.Interaction):
        if not self._auth(interaction):
            return await interaction.response.send_message(
                view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
            )
        await interaction.response.defer()
        new_roles = [int(rid) for rid in (interaction.data or {}).get("values", []) if str(rid).isdigit()]
        _store.update_module(str(self.ctx.guild.id), self.module_id, support_roles=new_roles)
        await self._refresh(interaction)


# ─────────────────────────── COG ─────────────────────────── #

class TicketSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # FIX 4: Re-register ALL persistent views so interactions survive bot restarts
    async def cog_load(self):
        try:
            all_modules = _store.get_all_modules()
            for mod in all_modules:
                msg_id = mod.get("ticket_panel_message_id")
                if msg_id:
                    view = TicketPanelView(self, mod["module_id"], int(mod["guild_id"]), mod)
                    self.bot.add_view(view, message_id=int(msg_id))

            all_tickets = _store.get_all_tickets_global()
            for t in all_tickets:
                channel_id = t.get("channel_id")
                module_id  = str(t.get("ticket_module_id", ""))
                if t.get("closed"):
                    view = ClosedTicketActionsView(self, channel_id, module_id)
                    self.bot.add_view(view)
                else:
                    view = TicketActionsView(
                        self,
                        channel_id,
                        module_id,
                        t.get("ticket_id", 0),
                        None,                          # member not available at load time
                        t.get("category_label", ""),
                        pings=None,
                    )
                    self.bot.add_view(view)

        except Exception as e:
            print(f"[cog_load] Failed to restore persistent views: {e}")

    async def _safe_send(self, ctx: commands.Context, **kwargs):
        try:
            return await ctx.send(**kwargs)
        except discord.NotFound:
            if ctx.channel:
                return await ctx.channel.send(**kwargs)
            raise

    async def _perform_close(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        ticket_data: dict,
        closed_by: discord.Member,
    ):
        creator    = guild.get_member(ticket_data.get("creator_id"))
        ticket_id  = ticket_data.get("ticket_id", 0)
        creator_name = (creator.name if creator else "unknown")[:15].lower()

        # FIX 1: Rename the channel to reflect closed state
        try:
            await channel.edit(name=f"closed-{ticket_id:04d}-{creator_name}")
        except Exception:
            pass

        if creator:
            try:
                await channel.set_permissions(creator, send_messages=False, view_channel=False)
            except Exception:
                pass

        mod = _store.get_module(str(guild.id), str(ticket_data.get("ticket_module_id", "")))
        if mod and mod.get("closed_ticket_category_id"):
            closed_cat = guild.get_channel(mod["closed_ticket_category_id"])
            if closed_cat:
                try:
                    await channel.edit(category=closed_cat)
                except Exception:
                    pass

        _store.close_ticket(str(guild.id), channel.id, closed_by.id)
        module_id = str(ticket_data.get("ticket_module_id", ""))
        await channel.send(
            view=ClosedTicketActionsView(self, channel.id, module_id, closed_by=closed_by)
        )

    async def _open_ticket(
        self,
        interaction: discord.Interaction,
        module_id: str,
        category_label: str = None,
    ):
        await interaction.response.defer(ephemeral=True)
        guild, user = interaction.guild, interaction.user
        mod = _store.get_module(str(guild.id), module_id)
        if not mod:
            return await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} Not Found\n\n> Ticket module not found."), ephemeral=True
            )
        if not mod.get("enabled"):
            return await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} Disabled\n\n> This ticket module is currently disabled."), ephemeral=True
            )

        open_count = _store.user_open_count(str(guild.id), module_id, user.id)
        limit      = mod.get("ticket_limit", 0)
        if limit >= 1 and open_count >= limit:
            return await interaction.followup.send(
                view=_tcv2(
                    f"### {emoji.ERROR} Ticket Limit Reached\n\n"
                    f"> You already have **{open_count}** open ticket(s) in this module.\n"
                    f"> The limit is **{limit}**. Please close one before opening another.",
                    thumbnail_url=user.display_avatar.url,
                ),
                ephemeral=True,
            )

        open_cat_id = mod.get("open_ticket_category_id")
        open_cat    = guild.get_channel(int(open_cat_id)) if open_cat_id else None

        support_role_ids = _support_roles_parse(mod.get("support_roles", []))
        all_tickets      = _store.get_all_tickets(str(guild.id))
        t_num            = len(all_tickets) + 1

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user:               discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            guild.me:           discord.PermissionOverwrite(view_channel=True, manage_channels=True, manage_messages=True, send_messages=True),
        }

        pings = [user.mention]
        for rid in support_role_ids:
            role = guild.get_role(rid)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
                if role.mention not in pings:
                    pings.append(role.mention)

        cat_slug = ""
        if category_label:
            cat_slug = "-" + re.sub(r'[^a-z0-9]', '', category_label.lower())[:15]

        try:
            ch = await guild.create_text_channel(
                name=f"ticket-{t_num:04d}{cat_slug}-{user.name.lower()[:15]}",
                category=open_cat,
                overwrites=overwrites,
            )
        except Exception as e:
            return await interaction.followup.send(
                view=_tcv2(f"### {emoji.ERROR} Failed\n\n> Could not create ticket channel: `{e}`"),
                ephemeral=True,
            )

        _store.insert_ticket(str(guild.id), module_id, ch.id, user.id, category_label)

        actions_view = TicketActionsView(
            self,
            ch.id,
            module_id,
            t_num,
            user,
            category_label,
            pings=pings,
        )
        await ch.send(
            view=actions_view,
            allowed_mentions=discord.AllowedMentions(roles=True, users=True),
        )
        # Register the new ticket actions view for persistence
        self.bot.add_view(actions_view)

        await interaction.followup.send(
            view=_tcv2(
                f"### {emoji.SUCCESS} Ticket Created\n\n> Your ticket has been created: {ch.mention}",
                thumbnail_url=user.display_avatar.url,
            ),
            ephemeral=True,
        )

    # ── Commands ──────────────────────────────────────────────────────────

    @commands.hybrid_group(name="ticket", help="Set of commands to manage tickets", aliases=["tickets"], with_app_command=True)
    async def ticket(self, ctx: commands.Context):
        embed = discord.Embed(title="Ticket Commands", description="Use these commands to manage tickets", color=_random_color())
        if hasattr(ctx.command, "commands"):
            for cmd in ctx.command.commands:
                embed.description += f"\n\n`{ctx.prefix}{ctx.command.name} {cmd.name}` : {cmd.help}"
        await ctx.send(embed=embed)

    @ticket.command(name="setup", help="Setup the ticket system in the current server", with_app_command=True)
    @commands.has_permissions(administrator=True)
    async def ticket_setup(self, ctx: commands.Context):
        try:
            if ctx.interaction and not ctx.interaction.response.is_done():
                await ctx.defer()
            view = TicketSetupView(self, ctx)
            view._rebuild(summary_text=_embed_to_content(view._make_embed()))
            msg  = await ctx.send(view=view)
            timeout = 80
            while not view.cancelled:
                timeout -= 1
                if timeout <= 0:
                    view._rebuild(disabled=True)
                    try:
                        await msg.edit(view=view)
                    except Exception:
                        pass
                    break
                await asyncio.sleep(1)
        except Exception as e:
            print(f"[ticket_setup] Error: {e}\n{''.join(traceback.format_tb(sys.exc_info()[2]))}")

    @ticket.command(name="close", help="Close a ticket", with_app_command=True)
    @commands.has_permissions(administrator=True)
    async def ticket_close(self, ctx: commands.Context, module_id: int = None, ticket_id: int = None):
        try:
            if ctx.interaction and not ctx.interaction.response.is_done():
                await ctx.defer()
            if module_id is None and ticket_id is None:
                ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
                if not ticket_data:
                    return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
            else:
                ticket_data = _store.get_ticket(str(ctx.guild.id), module_id, ticket_id)
                if not ticket_data:
                    return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> Ticket not found."))
            if ticket_data.get("closed"):
                return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Already Closed\n\n> Ticket `{ticket_data.get('ticket_id')}` is already closed."))
            ch = ctx.guild.get_channel(ticket_data.get("channel_id")) or ctx.channel
            await self._perform_close(guild=ctx.guild, channel=ch, ticket_data=ticket_data, closed_by=ctx.author)
            await self._safe_send(ctx, view=_tcv2(f"### {emoji.SUCCESS} Success\n\n> Ticket closed successfully."))
        except Exception as e:
            print(f"[ticket_close] Error: {e}\n{''.join(traceback.format_tb(sys.exc_info()[2]))}")

    @ticket.command(name="delete", help="Delete a closed ticket channel", with_app_command=True)
    @commands.has_permissions(administrator=True)
    async def ticket_delete(self, ctx: commands.Context, module_id: int = None, ticket_id: int = None):
        try:
            if ctx.interaction and not ctx.interaction.response.is_done():
                await ctx.defer()
            if module_id is None and ticket_id is None:
                ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
                if not ticket_data:
                    return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
            else:
                ticket_data = _store.get_ticket(str(ctx.guild.id), module_id, ticket_id)
                if not ticket_data:
                    return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> Ticket not found."))
            if not ticket_data.get("closed"):
                return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Not Closed\n\n> Ticket `{ticket_data.get('ticket_id')}` must be closed before deletion."))

            async def _confirm_delete(interaction: discord.Interaction):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        view=_tcv2(f"### {emoji.ERROR} Unauthorized\n\n> You cannot use this button."), ephemeral=True
                    )
                await interaction.response.defer()
                ch = interaction.guild.get_channel(ticket_data.get("channel_id"))
                _store.delete_ticket(str(interaction.guild.id), ticket_data.get("channel_id"))
                if ch:
                    try:
                        await ch.delete()
                    except Exception:
                        pass
                await interaction.message.edit(
                    view=_tcv2(f"### {emoji.SUCCESS} Deleted\n\n> Ticket channel has been deleted."),
                )

            del_btn = discord.ui.Button(label="Delete Channel", style=discord.ButtonStyle.red, emoji=emoji.DELETE)
            del_btn.callback = _confirm_delete
            container = Container(
                TextDisplay(f"### {emoji.DELETE} Delete Confirmation\n\nDo you want to delete this ticket channel?"),
                discord.ui.ActionRow(del_btn),
                accent_color=0xFF0000,
            )
            confirm_view = LayoutView(timeout=30)
            confirm_view.add_item(container)
            await self._safe_send(ctx, view=confirm_view)
        except Exception as e:
            print(f"[ticket_delete] Error: {e}\n{''.join(traceback.format_tb(sys.exc_info()[2]))}")

    @ticket.command(name="lock", help="Lock a ticket channel", with_app_command=True)
    @commands.has_permissions(manage_channels=True)
    async def ticket_lock(self, ctx: commands.Context):
        ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
        if not ticket_data:
            return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
        creator = ctx.guild.get_member(ticket_data.get("creator_id"))
        if creator:
            await ctx.channel.set_permissions(creator, send_messages=False)
        await self._safe_send(ctx, view=_tcv2(
            f"### {emoji.LOCK} Locked\n\n> Ticket locked by {ctx.author.mention}.",
            thumbnail_url=ctx.author.display_avatar.url,
        ))

    @ticket.command(name="unlock", help="Unlock a ticket channel", with_app_command=True)
    @commands.has_permissions(manage_channels=True)
    async def ticket_unlock(self, ctx: commands.Context):
        ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
        if not ticket_data:
            return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
        creator = ctx.guild.get_member(ticket_data.get("creator_id"))
        if creator:
            await ctx.channel.set_permissions(creator, send_messages=True)
        await self._safe_send(ctx, view=_tcv2(
            f"### {emoji.UNLOCK} Unlocked\n\n> Ticket unlocked by {ctx.author.mention}.",
            thumbnail_url=ctx.author.display_avatar.url,
        ))

    @ticket.command(name="claim", help="Claim a ticket", with_app_command=True)
    @commands.has_permissions(manage_channels=True)
    async def ticket_claim(self, ctx: commands.Context):
        ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
        if not ticket_data:
            return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
        await self._safe_send(ctx, view=_tcv2(
            f"### {emoji.CLAIM} Claimed\n\n> Ticket claimed by {ctx.author.mention}.",
            thumbnail_url=ctx.author.display_avatar.url,
        ))

    @ticket.command(name="transcript", help="Generate a transcript of this ticket", with_app_command=True)
    @commands.has_permissions(manage_channels=True)
    async def ticket_transcript(self, ctx: commands.Context):
        ticket_data = _store.get_ticket_by_channel(str(ctx.guild.id), ctx.channel.id)
        if not ticket_data:
            return await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} Error\n\n> This is not a ticket channel."))
        success = await _send_transcript_dm(ctx.author, ctx.channel)
        if success:
            await self._safe_send(ctx, view=_tcv2(f"### {emoji.SUCCESS} Transcript Sent\n\n> Check your DMs for the transcript."))
        else:
            await self._safe_send(ctx, view=_tcv2(f"### {emoji.ERROR} DM Failed\n\n> Please enable DMs to receive the transcript."))

    @ticket.command(name="list", help="List all open tickets in this server", with_app_command=True)
    @commands.has_permissions(manage_channels=True)
    async def ticket_list(self, ctx: commands.Context):
        tickets      = _store.get_all_tickets(str(ctx.guild.id))
        open_tickets = [t for t in tickets if not t.get("closed")]
        embed        = discord.Embed(title="Open Tickets", color=_random_color())
        if not open_tickets:
            embed.description = "No open tickets."
        else:
            lines = []
            for t in open_tickets:
                ch         = ctx.guild.get_channel(t.get("channel_id"))
                ch_display = ch.mention if ch else f"`(id: {t.get('channel_id')})`"
                cat        = f" [{t.get('category_label')}]" if t.get("category_label") else ""
                lines.append(f"#{t.get('ticket_id', '?'):04d}{cat} — {ch_display} — <@{t.get('creator_id')}>")
            embed.description = "\n".join(lines)
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(TicketSystem(bot))