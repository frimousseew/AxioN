import discord
from discord.ext import commands
import aiosqlite
import asyncio
import math
import json
import re
import time
import os
import random
from utils.Tools import *

# ── Constants ──────────────────────────────────────────────────────────────────

DB_PATH   = "db/level.db"
XP_MIN    = 15
XP_MAX    = 25
XP_CD     = 60        # seconds between XP gains per user
ACCENT    = 0x5865F2
OK_COLOR  = 0x57F287
ERR_COLOR = 0xFF4444

VARIABLE_DOCS = (
    "### 📌 Available Variables\n\n"
    "**User**\n"
    "> `{user}` — Mention  ·  `{username}` — Display name\n"
    "> `{tag}` — Full tag  ·  `{user_id}` — Numeric ID\n"
    "> `{user_avatar}` — Avatar URL\n"
    "> `{joined}` — Server join date  ·  `{created}` — Account creation date\n\n"
    "**Leveling**\n"
    "> `{level}` — New level reached  ·  `{xp}` — Total XP\n"
    "> `{xp_next}` — XP needed for next level  ·  `{rank}` — Server rank\n\n"
    "**Server**\n"
    "> `{guild}` — Server name  ·  `{guild_id}` — Server ID\n"
    "> `{member_count}` — Total member count  ·  `{server_icon}` — Server icon URL\n\n"
    "-# Variables work in: Title, Description, Author, Footer, Fields, "
    "Thumbnail URL, Image URL, and the plain-text Content message."
)

# ── XP math ────────────────────────────────────────────────────────────────────

def _xp_for_level(level: int) -> int:
    return int((level / 0.1) ** 2)

def _level_from_xp(xp: int) -> int:
    return int(0.1 * math.sqrt(xp))

def _xp_to_next(xp: int) -> int:
    cur  = _level_from_xp(xp)
    need = _xp_for_level(cur + 1)
    return max(need - xp, 0)

def _xp_progress_bar(xp: int, width: int = 20) -> str:
    cur       = _level_from_xp(xp)
    lvl_start = _xp_for_level(cur)
    lvl_end   = _xp_for_level(cur + 1)
    progress  = xp - lvl_start
    total     = lvl_end - lvl_start
    filled    = int(width * progress / total) if total else width
    bar       = "█" * filled + "░" * (width - filled)
    return f"`{bar}` {progress}/{total}"

# ── DB helpers ─────────────────────────────────────────────────────────────────

async def _db_fetchone(sql: str, params: tuple = ()):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(sql, params) as cur:
            return await cur.fetchone()

async def _db_fetchall(sql: str, params: tuple = ()):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(sql, params) as cur:
            return await cur.fetchall()

async def _db_execute(sql: str, params: tuple = ()):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(sql, params)
        await db.commit()

async def _db_executemany(sql: str, param_list: list):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executemany(sql, param_list)
        await db.commit()

# ── Embed helpers ──────────────────────────────────────────────────────────────

def _ok_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=OK_COLOR)

def _err_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=ERR_COLOR)

def _info_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=ACCENT)

# ── Variable substitution ──────────────────────────────────────────────────────

def _make_level_ph(member: discord.Member, level: int,
                   rank: int = 0, total_xp: int = 0) -> dict:
    from datetime import timezone
    xp_val      = total_xp or _xp_for_level(level)
    xp_next_val = _xp_to_next(xp_val)
    joined_str  = (member.joined_at.replace(tzinfo=timezone.utc).strftime("%d %b %Y")
                   if member.joined_at else "Unknown")
    created_str = member.created_at.replace(tzinfo=timezone.utc).strftime("%d %b %Y")
    return {
        "user":         member.mention,
        "username":     member.display_name,
        "tag":          str(member),
        "user_id":      str(member.id),
        "user_avatar":  str(member.display_avatar.url),
        "level":        str(level),
        "xp":           f"{xp_val:,}",
        "xp_next":      f"{xp_next_val:,}",
        "rank":         str(rank) if rank else "?",
        "guild":        member.guild.name,
        "guild_id":     str(member.guild.id),
        "member_count": str(member.guild.member_count),
        "server_icon":  str(member.guild.icon.url) if member.guild.icon else "",
        "joined":       joined_str,
        "created":      created_str,
    }

def _safe_fmt(text: str | None, ph: dict) -> str:
    if not text:
        return ""
    pl = {k.lower(): str(v) for k, v in ph.items()}
    return re.sub(
        r"\{(\w+)\}",
        lambda m: pl.get(m.group(1).lower(), f"{{{m.group(1)}}}"),
        text,
    )

# ── Default level-up data ──────────────────────────────────────────────────────

def _default_lvlup_data() -> dict:
    return {
        "content":     None,   # plain-text message sent outside the embed
        "title":       "Level Up!",
        "description": "Congratulations {user}! You reached **Level {level}** in **{guild}**!",
        "color":       ACCENT,
        "author_name": None,
        "author_icon": None,
        "footer_text": None,
        "footer_icon": None,
        "thumbnail":   None,
        "image":       None,
        "fields":      [],
    }

# ── Build level-up Embed ───────────────────────────────────────────────────────

def _build_lvlup_embed(ed: dict, member: discord.Member, level: int,
                       rank: int = 0, total_xp: int = 0) -> tuple[str | None, discord.Embed]:
    """Returns (content, embed) where content may be None."""
    ph        = _make_level_ph(member, level, rank=rank, total_xp=total_xp)
    color_val = ed.get("color") or ACCENT

    # Plain-text content (sent outside the embed)
    raw_content = ed.get("content") or None
    content     = _safe_fmt(raw_content, ph) if raw_content else None

    embed = discord.Embed(color=color_val)

    if ed.get("title"):
        embed.title = _safe_fmt(ed["title"], ph)

    if ed.get("description"):
        embed.description = _safe_fmt(ed["description"], ph)

    if ed.get("author_name"):
        author_icon = _safe_fmt(ed.get("author_icon") or "", ph).strip() or None
        embed.set_author(name=_safe_fmt(ed["author_name"], ph), icon_url=author_icon)

    if ed.get("footer_text"):
        footer_icon = _safe_fmt(ed.get("footer_icon") or "", ph).strip() or None
        embed.set_footer(text=_safe_fmt(ed["footer_text"], ph), icon_url=footer_icon)

    th_url = _safe_fmt(ed.get("thumbnail") or "", ph).strip()
    if th_url and th_url.startswith("http"):
        embed.set_thumbnail(url=th_url)

    img_url = _safe_fmt(ed.get("image") or "", ph).strip()
    if img_url and img_url.startswith("http"):
        embed.set_image(url=img_url)

    for f in ed.get("fields", []):
        embed.add_field(
            name=_safe_fmt(f["name"], ph),
            value=_safe_fmt(f["value"], ph),
            inline=f.get("inline", False),
        )

    return content, embed

# ══════════════════════════════════════════════════════════════════════════════
# ── Level-Up Message Modals ───────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class LvlContentModal(discord.ui.Modal, title="Set Plain-Text Content"):
    inp = discord.ui.TextInput(
        label="Message Content (supports variables)",
        placeholder="e.g.  Congrats {user}!! 🎉",
        style=discord.TextStyle.paragraph,
        max_length=2000, required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("content"):
            self.inp.default = vr.ed["content"]
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["content"] = self.inp.value or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlTitleModal(discord.ui.Modal, title="Set Title"):
    inp = discord.ui.TextInput(
        label="Title (supports {user}, {level}, etc.)",
        max_length=256, required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("title"):
            self.inp.default = vr.ed["title"]
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["title"] = self.inp.value or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlDescModal(discord.ui.Modal, title="Set Description"):
    inp = discord.ui.TextInput(
        label="Description (supports {user}, {level}, etc.)",
        style=discord.TextStyle.paragraph,
        max_length=4000, required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("description"):
            self.inp.default = vr.ed["description"]
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["description"] = self.inp.value or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlAuthorModal(discord.ui.Modal, title="Set Author"):
    author_name = discord.ui.TextInput(label="Author Name", max_length=256, required=False)
    author_icon = discord.ui.TextInput(
        label="Author Icon URL",
        placeholder="https://... or {user_avatar}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("author_name"): self.author_name.default = vr.ed["author_name"]
        if vr.ed.get("author_icon"): self.author_icon.default = vr.ed["author_icon"]
    async def on_submit(self, i: discord.Interaction):
        icon = self.author_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            return await i.response.send_message(
                embed=_err_embed("### ❌ Invalid Icon\n\n> Use a valid URL or `{user_avatar}`."),
                ephemeral=True,
            )
        self.vr.ed["author_name"] = self.author_name.value or None
        self.vr.ed["author_icon"] = icon or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlFooterModal(discord.ui.Modal, title="Set Footer"):
    footer_text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    footer_icon = discord.ui.TextInput(
        label="Footer Icon URL",
        placeholder="https://... or {user_avatar}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("footer_text"): self.footer_text.default = vr.ed["footer_text"]
        if vr.ed.get("footer_icon"): self.footer_icon.default = vr.ed["footer_icon"]
    async def on_submit(self, i: discord.Interaction):
        icon = self.footer_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            return await i.response.send_message(
                embed=_err_embed("### ❌ Invalid Icon\n\n> Use a valid URL or `{user_avatar}`."),
                ephemeral=True,
            )
        self.vr.ed["footer_text"] = self.footer_text.value or None
        self.vr.ed["footer_icon"] = icon or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#5865F2", max_length=7)
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("color"):
            self.color.default = f"#{vr.ed['color']:06X}"
    async def on_submit(self, i: discord.Interaction):
        try:
            self.vr.ed["color"] = int(self.color.value.strip("#"), 16)
        except ValueError:
            return await i.response.send_message(
                embed=_err_embed("### ❌ Invalid Color\n\n> Use a format like `#5865F2`."),
                ephemeral=True,
            )
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlImagesModal(discord.ui.Modal, title="Set Images"):
    thumbnail = discord.ui.TextInput(
        label="Thumbnail URL",
        placeholder="https://... or {user_avatar}",
        required=False,
    )
    image = discord.ui.TextInput(
        label="Banner / Image URL (optional)",
        placeholder="https://...",
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("thumbnail"): self.thumbnail.default = vr.ed["thumbnail"]
        if vr.ed.get("image"):     self.image.default     = vr.ed["image"]
    async def on_submit(self, i: discord.Interaction):
        th  = self.thumbnail.value.strip()
        img = self.image.value.strip()
        if th and not (th.startswith("http") or "{" in th):
            return await i.response.send_message(
                embed=_err_embed("### ❌ Invalid Thumbnail\n\n> Use a URL or `{user_avatar}`."),
                ephemeral=True,
            )
        if img and not (img.startswith("http") or "{" in img):
            return await i.response.send_message(
                embed=_err_embed("### ❌ Invalid Image\n\n> Use a URL or a placeholder like `{user_avatar}`."),
                ephemeral=True,
            )
        self.vr.ed["thumbnail"] = th or None
        self.vr.ed["image"]     = img or None
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class LvlAddFieldModal(discord.ui.Modal, title="Add Field"):
    name  = discord.ui.TextInput(label="Field Name", max_length=256)
    value = discord.ui.TextInput(
        label="Field Value",
        style=discord.TextStyle.paragraph,
        max_length=1024,
    )
    inline_flag = discord.ui.TextInput(
        label="Inline? (yes / no)",
        placeholder="no",
        max_length=3,
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["fields"].append({
            "name":   self.name.value,
            "value":  self.value.value,
            "inline": self.inline_flag.value.strip().lower() in ("yes", "y", "true"),
        })
        self.vr._rebuild()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


# ══════════════════════════════════════════════════════════════════════════════
# ── Level Edit Builder View ───────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class LevelEditView(discord.ui.View):
    MODE_EDITOR = "editor"
    MODE_FIELDS = "fields"

    def __init__(self, guild_id: int, author_id: int, ed: dict | None = None):
        super().__init__(timeout=600)
        self.guild_id  = guild_id
        self.author_id = author_id
        self.ed        = ed if ed is not None else _default_lvlup_data()
        self._mode     = self.MODE_EDITOR
        self._rebuild()

    # ── internal ──────────────────────────────────────────────────────────

    def _rebuild(self):
        self.clear_items()
        if self._mode == self.MODE_EDITOR:
            self._build_editor()
        else:
            self._build_fields()

    def _build_editor(self):
        S = discord.ButtonStyle.secondary
        G = discord.ButtonStyle.success
        D = discord.ButtonStyle.danger
        ed = self.ed

        # Row 0
        btn_content = discord.ui.Button(label="Content",     style=S, custom_id="le_content", row=0)
        btn_title   = discord.ui.Button(label="Title",       style=S, custom_id="le_title",   row=0)
        btn_desc    = discord.ui.Button(label="Description", style=S, custom_id="le_desc",    row=0)
        btn_color   = discord.ui.Button(label="Color",       style=S, custom_id="le_color",   row=0)

        # Row 1
        btn_author  = discord.ui.Button(label="Author",  style=S, custom_id="le_author",  row=1)
        btn_footer  = discord.ui.Button(label="Footer",  style=S, custom_id="le_footer",  row=1)
        btn_images  = discord.ui.Button(label="Images",  style=S, custom_id="le_images",  row=1)
        btn_fields  = discord.ui.Button(
            label=f"Fields ({len(ed.get('fields', []))})",
            style=G, custom_id="le_fields", row=1,
        )
        btn_vars    = discord.ui.Button(label="Variables", style=S, custom_id="le_vars", row=1)

        # Row 2
        btn_save    = discord.ui.Button(label="Save",    style=G, custom_id="le_save",    row=2)
        btn_reset   = discord.ui.Button(label="Reset",   style=D, custom_id="le_reset",   row=2)
        btn_discard = discord.ui.Button(label="Discard", style=D, custom_id="le_discard", row=2)

        cbs = {
            "le_content": self._cb_content, "le_title":   self._cb_title,
            "le_desc":    self._cb_desc,    "le_color":   self._cb_color,
            "le_author":  self._cb_author,  "le_footer":  self._cb_footer,
            "le_images":  self._cb_images,  "le_fields":  self._cb_fields,
            "le_vars":    self._cb_vars,    "le_save":    self._cb_save,
            "le_reset":   self._cb_reset,   "le_discard": self._cb_discard,
        }
        for btn in (btn_content, btn_title, btn_desc, btn_color, btn_author,
                    btn_footer, btn_images, btn_fields, btn_vars,
                    btn_save, btn_reset, btn_discard):
            btn.callback = cbs[btn.custom_id]
            self.add_item(btn)

    def _build_fields(self):
        fields = self.ed.get("fields", [])

        add_btn   = discord.ui.Button(label="Add Field", style=discord.ButtonStyle.success,   custom_id="lf_add",   row=0)
        clear_btn = discord.ui.Button(label="Clear All",  style=discord.ButtonStyle.danger,    custom_id="lf_clear", row=0)
        back_btn  = discord.ui.Button(label="← Back",     style=discord.ButtonStyle.secondary, custom_id="lf_back",  row=0)

        async def _add(i):
            if not await self._guard(i): return
            await i.response.send_modal(LvlAddFieldModal(self))
        async def _clear(i):
            if not await self._guard(i): return
            self.ed["fields"] = []
            self._rebuild()
            await i.response.edit_message(embed=self._status_embed(), view=self)
        async def _back(i):
            if not await self._guard(i): return
            self._mode = self.MODE_EDITOR
            self._rebuild()
            await i.response.edit_message(embed=self._status_embed(), view=self)

        add_btn.callback   = _add
        clear_btn.callback = _clear
        back_btn.callback  = _back
        for btn in (add_btn, clear_btn, back_btn):
            self.add_item(btn)

    def _status_embed(self) -> discord.Embed:
        """Build the editor status/preview embed."""
        ed        = self.ed
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"

        embed = discord.Embed(title="⚙️ Level-Up Message Editor", color=ed.get("color") or ACCENT)

        if self._mode == self.MODE_FIELDS:
            fields = ed.get("fields", [])
            lines = (
                "\n".join(
                    f"> **{i+1}.** `{f['name']}`: {f['value'][:60]}{'…' if len(f['value']) > 60 else ''}"
                    for i, f in enumerate(fields)
                )
                or "> No fields yet."
            )
            embed.description = f"### 📋 Fields Manager ({len(fields)})\n\n{lines}"
            return embed

        # Status
        content_preview = (ed.get("content") or "Not set")[:80]
        status = (
            f"> **Content:** {content_preview}\n"
            f"> **Title:** {ed.get('title') or 'Not set'}\n"
            f"> **Description:** {(ed.get('description') or 'Not set')[:80]}\n"
            f"> **Color:** `{color_str}`  ·  **Author:** {ed.get('author_name') or 'Not set'}\n"
            f"> **Footer:** {ed.get('footer_text') or 'Not set'}\n"
            f"> **Thumbnail:** {'✅ Set' if ed.get('thumbnail') else 'Not set'}"
            f"  ·  **Image:** {'✅ Set' if ed.get('image') else 'Not set'}\n"
            f"> **Fields:** `{len(ed.get('fields', []))}`"
        )
        embed.add_field(name="Current Settings", value=status, inline=False)

        # Preview
        preview_lines = ["-# Variables like `{user}`, `{level}`, `{xp}`, `{rank}`, `{guild}` will be filled in."]
        if ed.get("content"):   preview_lines.append(f"📨 **Content:** {ed['content'][:120]}")
        if ed.get("author_name"): preview_lines.append(f"👤 **Author:** {ed['author_name']}")
        if ed.get("title"):       preview_lines.append(f"**Title:** {ed['title']}")
        if ed.get("description"): preview_lines.append(ed["description"][:300])
        for f in ed.get("fields", [])[:3]:
            preview_lines.append(f"**{f['name']}** — {f['value'][:60]}")
        if ed.get("footer_text"): preview_lines.append(f"-# Footer: {ed['footer_text']}")
        embed.add_field(name="Preview", value="\n".join(preview_lines) or "Empty", inline=False)

        return embed

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                embed=_err_embed("### ❌ Unauthorized\n\n> This doesn't belong to you."),
                ephemeral=True,
            )
            return False
        return True

    # ── button callbacks ──────────────────────────────────────────────────

    async def _cb_content(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlContentModal(self))
    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlTitleModal(self))
    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlDescModal(self))
    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlColorModal(self))
    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlAuthorModal(self))
    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlFooterModal(self))
    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LvlImagesModal(self))

    async def _cb_fields(self, i):
        if not await self._guard(i): return
        self._mode = self.MODE_FIELDS
        self._rebuild()
        await i.response.edit_message(embed=self._status_embed(), view=self)

    async def _cb_vars(self, i: discord.Interaction):
        if not await self._guard(i): return
        await i.response.send_message(embed=_info_embed(VARIABLE_DOCS), ephemeral=True)

    async def _cb_save(self, i: discord.Interaction):
        if not await self._guard(i): return
        msg_json = json.dumps(self.ed)
        await _db_execute(
            "INSERT INTO config (guild_id, channel_id, msg_data, boost) VALUES (?, 0, ?, 0) "
            "ON CONFLICT(guild_id) DO UPDATE SET msg_data = excluded.msg_data",
            (self.guild_id, msg_json),
        )
        done_embed = discord.Embed(
            description=(
                "### ✅ Saved!\n\n"
                "> Level-up message configured successfully.\n"
                "-# It will be sent to the configured channel whenever a user levels up."
            ),
            color=OK_COLOR,
        )
        await i.response.edit_message(embed=done_embed, view=None)

    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self.ed    = _default_lvlup_data()
        self._mode = self.MODE_EDITOR
        self._rebuild()
        await i.response.edit_message(embed=self._status_embed(), view=self)

    async def _cb_discard(self, i):
        if not await self._guard(i): return
        cancelled_embed = discord.Embed(
            description="### Discarded\n\n> No changes were saved.",
            color=0x1A1818,
        )
        await i.response.edit_message(embed=cancelled_embed, view=None)


# ══════════════════════════════════════════════════════════════════════════════
# ── Leveling Cog ──────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class Level(commands.Cog):

    def __init__(self, bot):
        self.bot    = bot
        self.client = bot
        self._xp_cd: dict[tuple, float] = {}
        self.bot.loop.create_task(self._init_db())

    # ── DB init ───────────────────────────────────────────────────────────

    async def _init_db(self):
        os.makedirs("db", exist_ok=True)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS xp (
                    guild_id INTEGER,
                    user_id  INTEGER,
                    xp       INTEGER DEFAULT 0,
                    level    INTEGER DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )""")
            await db.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    guild_id   INTEGER PRIMARY KEY,
                    channel_id INTEGER DEFAULT 0,
                    msg_data   TEXT    DEFAULT NULL,
                    boost      REAL    DEFAULT 0
                )""")
            try:
                await db.execute("ALTER TABLE config ADD COLUMN boost REAL DEFAULT 0")
            except Exception:
                pass
            await db.execute("""
                CREATE TABLE IF NOT EXISTS rewards (
                    guild_id INTEGER,
                    level    INTEGER,
                    role_id  INTEGER,
                    PRIMARY KEY (guild_id, level, role_id)
                )""")
            await db.execute("""
                CREATE TABLE IF NOT EXISTS blacklist (
                    guild_id INTEGER,
                    user_id  INTEGER,
                    PRIMARY KEY (guild_id, user_id)
                )""")
            await db.commit()

    # ── Per-query helpers ─────────────────────────────────────────────────

    async def _get_xp_row(self, guild_id: int, user_id: int):
        return await _db_fetchone(
            "SELECT xp, level FROM xp WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )

    async def _get_config(self, guild_id: int):
        return await _db_fetchone(
            "SELECT channel_id, msg_data, boost FROM config WHERE guild_id=?",
            (guild_id,),
        )

    async def _get_boost(self, guild_id: int) -> float:
        cfg = await self._get_config(guild_id)
        return float(cfg[2] or 0) if cfg else 0.0

    async def _is_blacklisted(self, guild_id: int, user_id: int) -> bool:
        row = await _db_fetchone(
            "SELECT 1 FROM blacklist WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        return row is not None

    async def _get_rank(self, guild_id: int, user_id: int) -> int:
        rows = await _db_fetchall(
            "SELECT user_id FROM xp WHERE guild_id=? ORDER BY xp DESC",
            (guild_id,),
        )
        for i, (uid,) in enumerate(rows, 1):
            if uid == user_id:
                return i
        return 0

    def _is_admin(self, ctx: commands.Context) -> bool:
        return (ctx.author.guild_permissions.administrator
                or ctx.author.id == ctx.guild.owner_id)

    async def _ensure_config(self, guild_id: int) -> None:
        await _db_execute(
            "INSERT OR IGNORE INTO config (guild_id, channel_id, msg_data, boost) VALUES (?,0,NULL,0)",
            (guild_id,),
        )

    # ── on_message XP ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        guild_id = message.guild.id
        user_id  = message.author.id
        key      = (guild_id, user_id)
        now      = time.time()

        if now - self._xp_cd.get(key, 0) < XP_CD:
            return
        self._xp_cd[key] = now

        if await self._is_blacklisted(guild_id, user_id):
            return

        base_gained = random.randint(XP_MIN, XP_MAX)
        boost       = await self._get_boost(guild_id)
        gained      = int(base_gained * (1 + boost / 100)) if boost > 0 else base_gained

        row       = await self._get_xp_row(guild_id, user_id)
        old_xp    = row[0] if row else 0
        old_level = row[1] if row else 0
        new_xp    = old_xp + gained
        new_level = _level_from_xp(new_xp)

        await _db_execute("""
            INSERT INTO xp (guild_id, user_id, xp, level) VALUES (?,?,?,?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET xp=excluded.xp, level=excluded.level
        """, (guild_id, user_id, new_xp, new_level))

        if new_level > old_level:
            await self._handle_levelup(message, new_level, new_xp)

    async def _handle_levelup(self, message: discord.Message, level: int, xp: int):
        guild    = message.guild
        member   = message.author
        guild_id = guild.id

        # Role rewards
        reward_rows = await _db_fetchall(
            "SELECT role_id FROM rewards WHERE guild_id=? AND level=?",
            (guild_id, level),
        )
        for (role_id,) in reward_rows:
            role = guild.get_role(role_id)
            if role and role not in member.roles:
                try:
                    await member.add_roles(role, reason=f"Level {level} reward")
                except Exception:
                    pass

        cfg = await self._get_config(guild_id)
        if not cfg or not cfg[0]:
            return

        channel = guild.get_channel(cfg[0])
        if not channel:
            return

        rank              = await self._get_rank(guild_id, member.id)
        ed                = json.loads(cfg[1]) if cfg[1] else _default_lvlup_data()
        content, embed    = _build_lvlup_embed(ed, member, level, rank=rank, total_xp=xp)

        try:
            await channel.send(content=content, embed=embed)
        except Exception as e:
            print(f"[Level] Failed to send level-up message in guild {guild_id}: {e}")

    # ══════════════════════════════════════════════════════════════════════
    # ── Commands ──────────────────────────────────────────────────────────
    # ══════════════════════════════════════════════════════════════════════

    @commands.hybrid_group(
        name="level", aliases=["lvl", "xp"],
        invoke_without_command=True,
        help="Leveling system commands.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level(self, ctx: commands.Context):
        prefix = ctx.prefix
        embed  = discord.Embed(
            title="📊 Level Commands",
            description=(
                f"`{prefix}level stats [user]` — View level stats\n"
                f"`{prefix}level rank` — Your server rank\n"
                f"`{prefix}level lb` — XP leaderboard\n\n"
                f"`{prefix}level channel <#channel>` — Set announce channel *(Admin)*\n"
                f"`{prefix}level edit` — Customise level-up message *(Admin)*\n"
                f"`{prefix}level rewards add <level> <@role>` — Add role rewards *(Admin)*\n"
                f"`{prefix}level rewards list` — List rewards *(Admin)*\n"
                f"`{prefix}level rewards remove <level> <@role>` — Remove a reward *(Admin)*\n"
                f"`{prefix}level rewards reset` — Remove all rewards *(Admin)*\n"
                f"`{prefix}level setxp <user> <xp>` — Set a user's XP *(Admin)*\n"
                f"`{prefix}level add <user> <levels>` — Add levels *(Admin)*\n"
                f"`{prefix}level revoke <user> <level|all>` — Revoke levels *(Admin)*\n"
                f"`{prefix}level boost <percentage>` — Boost XP gain *(Admin)*\n"
                f"`{prefix}level boost reset` — Remove boost *(Admin)*\n"
                f"`{prefix}level blacklist add <user>` — Blacklist a user *(Admin)*\n"
                f"`{prefix}level blacklist remove <user>` — Remove blacklist *(Admin)*\n"
                f"`{prefix}level blacklist list` — View blacklisted users *(Admin)*\n"
                f"`{prefix}level config` — View current config *(Admin)*\n"
                f"`{prefix}level reset` — Reset all level config *(Admin)*\n"
                f"`{prefix}level test [user] [level]` — Preview level-up message *(Admin)*"
            ),
            color=ACCENT,
        )
        await ctx.send(embed=embed)

    # ── level stats ───────────────────────────────────────────────────────

    @level.command(name="stats", help="Check level stats of yourself or another user.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def level_stats(self, ctx: commands.Context, user: discord.Member = None):
        target = user or ctx.author
        row    = await self._get_xp_row(ctx.guild.id, target.id)
        xp     = row[0] if row else 0
        level  = row[1] if row else 0
        rank   = await self._get_rank(ctx.guild.id, target.id)

        embed = discord.Embed(
            title=f"📊 {target.display_name}'s Stats",
            description=(
                f"**Level:** `{level}`\n"
                f"**XP:** `{xp:,}`\n"
                f"**Rank:** `#{rank}`\n"
                f"**Progress:** {_xp_progress_bar(xp)}\n"
                f"**XP to next level:** `{_xp_to_next(xp):,}`"
            ),
            color=ACCENT,
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        await ctx.send(embed=embed)

    # ── level rank ────────────────────────────────────────────────────────

    @level.command(name="rank", help="Check your server rank.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def level_rank(self, ctx: commands.Context):
        rank   = await self._get_rank(ctx.guild.id, ctx.author.id)
        row    = await self._get_xp_row(ctx.guild.id, ctx.author.id)
        xp     = row[0] if row else 0
        lvl    = row[1] if row else 0
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        medal  = medals.get(rank, "🏅")
        embed  = discord.Embed(
            title=f"{medal} Server Rank",
            description=(
                f"**{ctx.author.display_name}** is ranked **#{rank}** in this server.\n"
                f"Level `{lvl}` · `{xp:,}` XP"
            ),
            color=ACCENT,
        )
        await ctx.send(embed=embed)

    # ── level lb ──────────────────────────────────────────────────────────

    @level.command(name="lb", aliases=["leaderboard"], help="View the XP leaderboard.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.guild)
    @commands.guild_only()
    async def level_lb(self, ctx: commands.Context):
        rows = await _db_fetchall(
            "SELECT user_id, xp, level FROM xp WHERE guild_id=? ORDER BY xp DESC LIMIT 50",
            (ctx.guild.id,),
        )
        if not rows:
            return await ctx.send(embed=_info_embed("No XP data for this server yet."))

        PER_PAGE = 10
        pages    = max(1, math.ceil(len(rows) / PER_PAGE))
        medals   = {0: "🥇", 1: "🥈", 2: "🥉"}

        def build_embed(page: int) -> discord.Embed:
            start = page * PER_PAGE
            chunk = rows[start:start + PER_PAGE]
            lines = []
            for idx, (uid, xp, lvl) in enumerate(chunk, start=start):
                rank   = idx + 1
                member = ctx.guild.get_member(uid)
                name   = member.display_name if member else f"Unknown ({uid})"
                medal  = medals.get(idx, "")
                lines.append(
                    f"`#{rank:>2}` {medal} **{name}**\n"
                    f"-# Level `{lvl}`  ·  `{xp:,}` XP"
                )
            embed = discord.Embed(
                title="🏆 XP Leaderboard",
                description="\n\n".join(lines),
                color=ACCENT,
            )
            embed.set_footer(text=f"Page {page+1}/{pages}  ·  {len(rows)} ranked members")
            return embed

        def build_view(page: int) -> discord.ui.View:
            v = discord.ui.View(timeout=120)
            prev_btn = discord.ui.Button(
                label="← Prev", style=discord.ButtonStyle.secondary,
                custom_id=f"lb_prev_{page}", disabled=(page == 0),
            )
            next_btn = discord.ui.Button(
                label="Next →", style=discord.ButtonStyle.secondary,
                custom_id=f"lb_next_{page}", disabled=(page >= pages - 1),
            )
            v.add_item(prev_btn)
            v.add_item(next_btn)
            return v

        msg  = await ctx.send(embed=build_embed(0), view=build_view(0))
        page = 0

        def check(inter: discord.Interaction) -> bool:
            return (inter.message and inter.message.id == msg.id
                    and inter.user.id == ctx.author.id)

        while True:
            try:
                inter = await self.bot.wait_for("interaction", check=check, timeout=120)
            except asyncio.TimeoutError:
                break
            cid = inter.data.get("custom_id", "")
            if cid == f"lb_prev_{page}" and page > 0:
                page -= 1
            elif cid == f"lb_next_{page}" and page < pages - 1:
                page += 1
            else:
                await inter.response.defer()
                continue
            await inter.response.edit_message(embed=build_embed(page), view=build_view(page))

    # ── level channel ─────────────────────────────────────────────────────

    @level.command(name="channel", help="Set the level-up announcement channel. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.guild)
    @commands.guild_only()
    async def level_channel(self, ctx: commands.Context, channel: discord.TextChannel = None):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))

        if channel:
            await _db_execute(
                "INSERT INTO config (guild_id, channel_id, msg_data, boost) VALUES (?,?,NULL,0) "
                "ON CONFLICT(guild_id) DO UPDATE SET channel_id=excluded.channel_id",
                (ctx.guild.id, channel.id),
            )
            return await ctx.send(embed=_ok_embed(
                f"### ✅ Channel Set\n\n"
                f"> Level-up announcements will now be sent to {channel.mention}."
            ))

        cfg        = await self._get_config(ctx.guild.id)
        current_ch = ctx.guild.get_channel(cfg[0]) if cfg and cfg[0] else None
        author_id  = ctx.author.id
        guild      = ctx.guild

        sel = discord.ui.ChannelSelect(
            placeholder="Select the level-up announce channel…",
            channel_types=[discord.ChannelType.text],
            custom_id="lc_select", min_values=1, max_values=1,
        )

        async def sel_cb(interaction: discord.Interaction):
            if interaction.user.id != author_id:
                return await interaction.response.send_message(
                    embed=_err_embed("### ❌\n\n> Not for you."), ephemeral=True
                )
            ch_id = int(interaction.data["values"][0])
            ch    = guild.get_channel(ch_id)
            await _db_execute(
                "INSERT INTO config (guild_id, channel_id, msg_data, boost) VALUES (?,?,NULL,0) "
                "ON CONFLICT(guild_id) DO UPDATE SET channel_id=excluded.channel_id",
                (guild.id, ch_id),
            )
            done_embed = discord.Embed(
                description=(
                    f"### ✅ Channel Set\n\n"
                    f"> Level-up announcements will be sent to {ch.mention if ch else f'<#{ch_id}>'}."
                ),
                color=OK_COLOR,
            )
            v = discord.ui.View()
            v.add_item(sel)
            await interaction.response.edit_message(embed=done_embed, view=None)

        sel.callback  = sel_cb
        current_str   = f"\n> **Current channel:** {current_ch.mention}" if current_ch else ""
        v             = discord.ui.View(timeout=120)
        v.add_item(sel)
        embed = discord.Embed(
            description=(
                f"### 📢 Select Announce Channel{current_str}\n\n"
                f"> Pick the channel where level-up messages will be sent."
            ),
            color=0x1A1818,
        )
        await ctx.send(embed=embed, view=v)

    # ── level edit ────────────────────────────────────────────────────────

    @level.command(name="edit", help="Customise the level-up announcement message. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.guild)
    @commands.guild_only()
    async def level_edit(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))

        cfg         = await self._get_config(ctx.guild.id)
        existing_ed = None
        if cfg and cfg[1]:
            try:
                existing_ed = json.loads(cfg[1])
            except Exception:
                existing_ed = None

        view = LevelEditView(guild_id=ctx.guild.id, author_id=ctx.author.id, ed=existing_ed)
        await ctx.send(embed=view._status_embed(), view=view)

    # ── level boost ───────────────────────────────────────────────────────

    @level.group(name="boost", invoke_without_command=True,
                 help="Boost XP gain for all members by a percentage. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_boost(self, ctx: commands.Context, percentage: float = None):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))

        if percentage is None:
            current = await self._get_boost(ctx.guild.id)
            status  = f"`{current:g}%` active" if current > 0 else "`None`"
            embed   = discord.Embed(
                title="⚡ XP Boost",
                description=(
                    f"**Current boost:** {status}\n\n"
                    f"`{ctx.prefix}level boost <percentage>` — Set boost (e.g. `50` = +50% XP)\n"
                    f"`{ctx.prefix}level boost reset` — Remove the active boost"
                ),
                color=ACCENT,
            )
            return await ctx.send(embed=embed)

        if percentage <= 0:
            return await ctx.send(embed=_err_embed(
                "### ❌ Invalid\n\n"
                "> Boost percentage must be greater than 0.\n"
                f"> Use `{ctx.prefix}level boost reset` to remove a boost."
            ))
        if percentage > 10000:
            return await ctx.send(embed=_err_embed("### ❌ Too High\n\n> Boost percentage cannot exceed `10000%`."))

        await self._ensure_config(ctx.guild.id)
        await _db_execute("UPDATE config SET boost=? WHERE guild_id=?", (percentage, ctx.guild.id))
        min_b = int(XP_MIN * (1 + percentage / 100))
        max_b = int(XP_MAX * (1 + percentage / 100))
        await ctx.send(embed=_ok_embed(
            f"### ✅ Boost Set\n\n"
            f"> XP boost set to **{percentage:g}%** for all members.\n"
            f"-# XP per message: `{XP_MIN}–{XP_MAX}` → `{min_b}–{max_b}` (boosted)"
        ))

    @level_boost.command(name="reset", help="Remove the active XP boost. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def boost_reset(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        current = await self._get_boost(ctx.guild.id)
        if current == 0:
            return await ctx.send(embed=_info_embed("There is no active XP boost to reset."))
        await self._ensure_config(ctx.guild.id)
        await _db_execute("UPDATE config SET boost=0 WHERE guild_id=?", (ctx.guild.id,))
        await ctx.send(embed=_ok_embed(
            f"### ✅ Boost Removed\n\n"
            f"> XP per message is back to `{XP_MIN}–{XP_MAX}`."
        ))

    # ── level rewards ─────────────────────────────────────────────────────

    @level.group(name="rewards", invoke_without_command=True,
                 help="Manage level-up role rewards.")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_rewards(self, ctx: commands.Context):
        embed = discord.Embed(
            title="🎁 Level Rewards",
            description=(
                f"`{ctx.prefix}level rewards add <level> <@role> ...` — Add role rewards\n"
                f"`{ctx.prefix}level rewards remove <level> <@role>` — Remove a role from a level\n"
                f"`{ctx.prefix}level rewards reset` — Remove all configured rewards\n"
                f"`{ctx.prefix}level rewards list` — View all rewards"
            ),
            color=ACCENT,
        )
        await ctx.send(embed=embed)

    @level_rewards.command(name="add", help="Add role reward(s) for a level. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def rewards_add(self, ctx: commands.Context, req_level: int,
                          roles: commands.Greedy[discord.Role]):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        if not roles:
            return await ctx.send(embed=_err_embed("### ❌ No Roles\n\n> Please mention at least one role."))
        if req_level < 1:
            return await ctx.send(embed=_err_embed("### ❌ Invalid Level\n\n> Level must be at least 1."))
        await _db_executemany(
            "INSERT OR REPLACE INTO rewards (guild_id, level, role_id) VALUES (?,?,?)",
            [(ctx.guild.id, req_level, role.id) for role in roles],
        )
        role_mentions = " ".join(r.mention for r in roles)
        await ctx.send(embed=_ok_embed(
            f"### ✅ Rewards Added\n\n"
            f"> {role_mentions} added as reward(s) for reaching **Level {req_level}**."
        ))

    @level_rewards.command(name="list", help="List all configured level rewards. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def rewards_list(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        rows = await _db_fetchall(
            "SELECT level, role_id FROM rewards WHERE guild_id=? ORDER BY level",
            (ctx.guild.id,),
        )
        embed = discord.Embed(title="🎁 Level Rewards", color=ACCENT)
        if not rows:
            embed.description = "> No rewards configured yet."
        else:
            from itertools import groupby
            lines = []
            for lvl, group in groupby(rows, key=lambda r: r[0]):
                role_mentions = " ".join(
                    ctx.guild.get_role(rid).mention if ctx.guild.get_role(rid) else f"`{rid}`"
                    for _, rid in group
                )
                lines.append(f"> **Level {lvl}** → {role_mentions}")
            embed.description = "\n".join(lines)
        await ctx.send(embed=embed)

    @level_rewards.command(name="remove", help="Remove a role reward from a level. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def rewards_remove(self, ctx: commands.Context, req_level: int,
                             roles: commands.Greedy[discord.Role]):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        if not roles:
            return await ctx.send(embed=_err_embed("### ❌ No Roles\n\n> Please mention at least one role to remove."))
        removed = []
        for role in roles:
            exists = await _db_fetchone(
                "SELECT 1 FROM rewards WHERE guild_id=? AND level=? AND role_id=?",
                (ctx.guild.id, req_level, role.id),
            )
            if exists:
                await _db_execute(
                    "DELETE FROM rewards WHERE guild_id=? AND level=? AND role_id=?",
                    (ctx.guild.id, req_level, role.id),
                )
                removed.append(role)
        if not removed:
            return await ctx.send(embed=_err_embed(
                f"### ❌ Not Found\n\n"
                f"> None of those roles were configured as rewards for **Level {req_level}**."
            ))
        role_mentions = " ".join(r.mention for r in removed)
        await ctx.send(embed=_ok_embed(
            f"### ✅ Rewards Removed\n\n"
            f"> {role_mentions} removed from rewards for **Level {req_level}**."
        ))

    @level_rewards.command(name="reset", help="Remove ALL configured level rewards. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def rewards_reset(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        row   = await _db_fetchone("SELECT COUNT(*) FROM rewards WHERE guild_id=?", (ctx.guild.id,))
        count = row[0] if row else 0
        if count == 0:
            return await ctx.send(embed=_info_embed("No rewards are configured yet — nothing to reset."))
        await _db_execute("DELETE FROM rewards WHERE guild_id=?", (ctx.guild.id,))
        await ctx.send(embed=_ok_embed(
            f"### ✅ Rewards Reset\n\n"
            f"> Removed all **{count}** configured reward(s) for this server."
        ))

    # ── level setxp ───────────────────────────────────────────────────────

    @level.command(name="setxp", help="Set a user's XP amount. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_setxp(self, ctx: commands.Context, user: discord.Member, xp: int):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        if xp < 0:
            return await ctx.send(embed=_err_embed("### ❌ Invalid\n\n> XP cannot be negative."))
        new_level = _level_from_xp(xp)
        await _db_execute("""
            INSERT INTO xp (guild_id, user_id, xp, level) VALUES (?,?,?,?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET xp=excluded.xp, level=excluded.level
        """, (ctx.guild.id, user.id, xp, new_level))
        await ctx.send(embed=_ok_embed(
            f"### ✅ XP Set\n\n"
            f"> Set {user.mention}'s XP to `{xp:,}` (Level `{new_level}`)."
        ))

    # ── level add ─────────────────────────────────────────────────────────

    @level.command(name="add", help="Add levels to a user. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_add(self, ctx: commands.Context, user: discord.Member, levels: int):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        if levels < 1:
            return await ctx.send(embed=_err_embed("### ❌ Invalid\n\n> Must add at least 1 level."))
        row       = await self._get_xp_row(ctx.guild.id, user.id)
        cur_xp    = row[0] if row else 0
        cur_level = _level_from_xp(cur_xp)
        new_level = cur_level + levels
        new_xp    = _xp_for_level(new_level)
        await _db_execute("""
            INSERT INTO xp (guild_id, user_id, xp, level) VALUES (?,?,?,?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET xp=excluded.xp, level=excluded.level
        """, (ctx.guild.id, user.id, new_xp, new_level))
        await ctx.send(embed=_ok_embed(
            f"### ✅ Levels Added\n\n"
            f"> Added **{levels}** level(s) to {user.mention}.\n"
            f"-# Level `{cur_level}` → `{new_level}`  ·  XP `{cur_xp:,}` → `{new_xp:,}`"
        ))

    # ── level revoke ──────────────────────────────────────────────────────

    @level.command(name="revoke", help="Revoke a user's level or reset their XP entirely. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_revoke(self, ctx: commands.Context, user: discord.Member,
                           level_or_all: str):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        guild_id = ctx.guild.id
        if level_or_all.lower() == "all":
            await _db_execute("DELETE FROM xp WHERE guild_id=? AND user_id=?", (guild_id, user.id))
            return await ctx.send(embed=_ok_embed(
                f"### ✅ XP Reset\n\n> Reset all XP and levels for {user.mention}."
            ))
        try:
            target_level = int(level_or_all)
        except ValueError:
            return await ctx.send(embed=_err_embed("### ❌ Invalid\n\n> Provide a level number or `all`."))
        if target_level < 1:
            return await ctx.send(embed=_err_embed("### ❌ Invalid\n\n> Level must be at least 1."))
        row     = await self._get_xp_row(guild_id, user.id)
        cur_xp  = row[0] if row else 0
        cur_lvl = _level_from_xp(cur_xp)
        if target_level > cur_lvl:
            return await ctx.send(embed=_err_embed(
                f"### ❌ Too High\n\n"
                f"> {user.mention} is only level `{cur_lvl}`, cannot revoke level `{target_level}`."
            ))
        new_level = max(cur_lvl - target_level, 0)
        new_xp    = _xp_for_level(new_level)
        await _db_execute("""
            INSERT INTO xp (guild_id, user_id, xp, level) VALUES (?,?,?,?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET xp=excluded.xp, level=excluded.level
        """, (guild_id, user.id, new_xp, new_level))
        await ctx.send(embed=_ok_embed(
            f"### ✅ Levels Revoked\n\n"
            f"> Revoked **{target_level}** level(s) from {user.mention}.\n"
            f"-# Level `{cur_lvl}` → `{new_level}`"
        ))

    # ── level blacklist ───────────────────────────────────────────────────

    @level.group(name="blacklist", invoke_without_command=True, help="Manage XP blacklist.")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_blacklist(self, ctx: commands.Context):
        embed = discord.Embed(
            title="🚫 XP Blacklist",
            description=(
                f"`{ctx.prefix}level blacklist add <user>` — Blacklist a user\n"
                f"`{ctx.prefix}level blacklist remove <user>` — Remove from blacklist\n"
                f"`{ctx.prefix}level blacklist list` — View blacklisted users"
            ),
            color=ACCENT,
        )
        await ctx.send(embed=embed)

    @level_blacklist.command(name="add", help="Blacklist a user from gaining XP. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def blacklist_add(self, ctx: commands.Context, user: discord.Member):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        if user.id == ctx.author.id:
            return await ctx.send(embed=_err_embed("### ❌ Invalid\n\n> You cannot blacklist yourself."))
        await _db_execute(
            "INSERT OR IGNORE INTO blacklist (guild_id, user_id) VALUES (?,?)",
            (ctx.guild.id, user.id),
        )
        await ctx.send(embed=_ok_embed(
            f"### ✅ Blacklisted\n\n> {user.mention} has been blacklisted from gaining XP."
        ))

    @level_blacklist.command(name="remove", help="Remove a user from the XP blacklist. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def blacklist_remove(self, ctx: commands.Context, user: discord.Member):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        await _db_execute(
            "DELETE FROM blacklist WHERE guild_id=? AND user_id=?",
            (ctx.guild.id, user.id),
        )
        await ctx.send(embed=_ok_embed(
            f"### ✅ Removed\n\n> {user.mention} has been removed from the XP blacklist."
        ))

    @level_blacklist.command(name="list", help="View all blacklisted users. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def blacklist_list(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        rows = await _db_fetchall(
            "SELECT user_id FROM blacklist WHERE guild_id=?", (ctx.guild.id,)
        )
        embed = discord.Embed(title="🚫 XP Blacklist", color=ACCENT)
        if not rows:
            embed.description = "> No users are currently blacklisted."
        else:
            lines = [f"> {idx}. <@{uid}> ( `{uid}` )" for idx, (uid,) in enumerate(rows, 1)]
            embed.description = "\n".join(lines)
        await ctx.send(embed=embed)

    # ── level config ──────────────────────────────────────────────────────

    @level.command(name="config", help="View the current level configuration. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    async def level_config(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))
        guild_id = ctx.guild.id
        cfg      = await self._get_config(guild_id)
        channel_id = cfg[0] if cfg else 0
        has_msg    = bool(cfg and cfg[1])
        boost      = float(cfg[2]) if cfg and cfg[2] else 0.0

        row          = await _db_fetchone("SELECT COUNT(*) FROM rewards WHERE guild_id=?", (guild_id,))
        reward_count = row[0] if row else 0
        row          = await _db_fetchone("SELECT COUNT(*) FROM blacklist WHERE guild_id=?", (guild_id,))
        bl_count     = row[0] if row else 0
        row          = await _db_fetchone("SELECT COUNT(*) FROM xp WHERE guild_id=?", (guild_id,))
        user_count   = row[0] if row else 0

        ch_str    = f"<#{channel_id}>" if channel_id else "`Not set`"
        boost_str = f"`{boost:g}%`" if boost > 0 else "`None`"
        min_b     = int(XP_MIN * (1 + boost / 100)) if boost > 0 else XP_MIN
        max_b     = int(XP_MAX * (1 + boost / 100)) if boost > 0 else XP_MAX
        xp_range  = (
            f"`{XP_MIN}–{XP_MAX}` → `{min_b}–{max_b}` (boosted)"
            if boost > 0 else f"`{XP_MIN}–{XP_MAX}`"
        )
        embed = discord.Embed(
            title=f"⚙️ Level Config — {ctx.guild.name}",
            description=(
                f"> **Announce Channel:** {ch_str}\n"
                f"> **Custom Message:** {'✅ Set' if has_msg else '❌ Not set (using default)'}\n"
                f"> **XP Boost:** {boost_str}\n"
                f"> **Reward Roles:** `{reward_count}` configured\n"
                f"> **Blacklisted Users:** `{bl_count}`\n"
                f"> **Tracked Users:** `{user_count}`\n\n"
                f"-# XP per message: {xp_range}  ·  Cooldown: `{XP_CD}s`"
            ),
            color=ACCENT,
        )
        await ctx.send(embed=embed)

    # ── level reset ───────────────────────────────────────────────────────

    @level.command(name="reset", aliases=["disable"],
                   help="Reset ALL leveling configuration for this server. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.guild)
    @commands.guild_only()
    async def level_reset(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))

        guild_id   = ctx.guild.id
        cfg        = await self._get_config(guild_id)
        reward_row = await _db_fetchone("SELECT COUNT(*) FROM rewards WHERE guild_id=?", (guild_id,))
        bl_row     = await _db_fetchone("SELECT COUNT(*) FROM blacklist WHERE guild_id=?", (guild_id,))
        reward_count = reward_row[0] if reward_row else 0
        bl_count     = bl_row[0] if bl_row else 0

        if cfg is None and reward_count == 0 and bl_count == 0:
            return await ctx.send(embed=_info_embed(
                f"There is no leveling configuration set up for this server yet.\n"
                f"-# Use `{ctx.prefix}level channel` to get started."
            ))

        summary_lines = []
        if cfg:
            if cfg[0]: summary_lines.append(f"> **Announce channel:** <#{cfg[0]}>")
            if cfg[1]: summary_lines.append("> **Custom level-up message:** will be removed")
            boost = float(cfg[2] or 0)
            if boost > 0: summary_lines.append(f"> **XP boost:** `{boost:g}%` will be removed")
        if reward_count > 0:
            summary_lines.append(f"> **Role rewards:** `{reward_count}` {'entry' if reward_count == 1 else 'entries'}")
        if bl_count > 0:
            summary_lines.append(f"> **Blacklisted users:** `{bl_count}` {'entry' if bl_count == 1 else 'entries'}")
        summary_lines.append("> -# User XP data is **not** affected.")

        yes_btn = discord.ui.Button(label="Confirm Reset", style=discord.ButtonStyle.danger,    custom_id="lr_yes", row=0)
        no_btn  = discord.ui.Button(label="Cancel",        style=discord.ButtonStyle.secondary, custom_id="lr_no",  row=0)
        confirm_view = discord.ui.View(timeout=60)
        confirm_view.add_item(yes_btn)
        confirm_view.add_item(no_btn)

        async def yes_cb(interaction: discord.Interaction):
            if interaction.user.id != ctx.author.id:
                return await interaction.response.send_message(
                    embed=_err_embed("### ❌\n\n> Not for you."), ephemeral=True
                )
            await _db_execute("DELETE FROM config WHERE guild_id=?",    (guild_id,))
            await _db_execute("DELETE FROM rewards WHERE guild_id=?",   (guild_id,))
            await _db_execute("DELETE FROM blacklist WHERE guild_id=?", (guild_id,))
            done_embed = discord.Embed(
                description=(
                    "### ✅ Config Reset\n\n"
                    "> All leveling settings for this server have been cleared.\n"
                    f"-# Use `{ctx.prefix}level channel` to reconfigure."
                ),
                color=OK_COLOR,
            )
            await interaction.response.edit_message(embed=done_embed, view=None)

        async def no_cb(interaction: discord.Interaction):
            if interaction.user.id != ctx.author.id:
                return await interaction.response.send_message(
                    embed=_err_embed("### ❌\n\n> Not for you."), ephemeral=True
                )
            cancelled_embed = discord.Embed(
                description="### Cancelled\n\n> No changes were made.",
                color=0x1A1818,
            )
            await interaction.response.edit_message(embed=cancelled_embed, view=None)

        yes_btn.callback = yes_cb
        no_btn.callback  = no_cb

        embed = discord.Embed(
            title=f"⚠️ Reset Level Configuration?",
            description=(
                f"This will permanently clear the following settings for **{ctx.guild.name}**:\n\n"
                + "\n".join(summary_lines)
            ),
            color=ERR_COLOR,
        )
        await ctx.send(embed=embed, view=confirm_view)

    # ── level test ────────────────────────────────────────────────────────

    @level.command(name="test", help="Preview the level-up message. (Admin)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.guild)
    @commands.guild_only()
    async def level_test(self, ctx: commands.Context,
                         user: discord.Member = None,
                         level: int = None):
        if not self._is_admin(ctx):
            return await ctx.send(embed=_err_embed("### ❌ No Permission\n\n> Only administrators can use this command."))

        target   = user or ctx.author
        guild_id = ctx.guild.id
        cfg      = await self._get_config(guild_id)

        if not cfg or not cfg[0]:
            return await ctx.send(embed=_err_embed(
                f"### ❌ No Channel\n\n"
                f"> No announce channel set. Use `{ctx.prefix}level channel` first."
            ))

        if level is not None:
            test_level = max(1, level)
            test_xp    = _xp_for_level(test_level)
        else:
            row        = await self._get_xp_row(guild_id, target.id)
            test_xp    = row[0] if row else _xp_for_level(5)
            test_level = _level_from_xp(test_xp) or 5

        rank = await self._get_rank(guild_id, target.id)
        if rank == 0:
            rank = 1

        ed                 = json.loads(cfg[1]) if cfg[1] else _default_lvlup_data()
        content, embed_msg = _build_lvlup_embed(ed, target, test_level, rank=rank, total_xp=test_xp)

        announce_channel = ctx.guild.get_channel(cfg[0])
        if not announce_channel:
            return await ctx.send(embed=_err_embed(
                "### ❌ Channel Gone\n\n"
                "> The configured announce channel no longer exists. Please set a new one."
            ))

        try:
            await announce_channel.send(content=content, embed=embed_msg)
        except Exception as e:
            return await ctx.send(embed=_err_embed(
                f"### ❌ Failed\n\n"
                f"> Could not send test message to {announce_channel.mention}.\n"
                f"-# Error: `{e}`"
            ))

        embed = discord.Embed(
            title="Level-Up Test Sent",
            description=(
                f"> Preview sent to {announce_channel.mention}.\n"
                f"-# Simulating level **{test_level}** for {target.mention} — no XP was changed."
            ),
            color=0xFEE75C,
        )
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Level(bot))