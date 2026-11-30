import discord
from discord.ext import commands
import aiosqlite
import os
import re
import json
from utils.Tools import *

# ─── Constants ────────────────────────────────────────────────────────────────

EMBED_COLOR = 0x2b2d31
DB_PATH     = "db/tagrole.db"

EMOJIS = {
    'success': '<:Lovebite_Tick:1575858735887159316>',
    'error':   '<:crossout:1575858163004088370>',
    'warning': '<:warning:1474412006932222095>',
    'settings':'<:MekoSetting:1575867264031399968>',
    'tag':     '<:tagheartorange:1498299317381763175>',
}

OK_COLOR   = 0x57F287
ERR_COLOR  = 0xFF4444
WARN_COLOR = 0xFAA81A

# ─── Placeholder docs ─────────────────────────────────────────────────────────

PLACEHOLDER_DOCS = (
    "### 📌 Available Placeholders\n\n"
    "> `{user}` — Mentions the user\n"
    "> `{user_name}` — Username\n"
    "> `{user_id}` — User ID\n"
    "> `{user_nick}` — Server nickname\n"
    "> `{user_avatar}` — Avatar URL\n"
    "> `{role}` — Role mention\n"
    "> `{role_name}` — Role name\n"
    "> `{guild}` — Target guild name\n"
    "> `{server_name}` — Current server name\n"
    "> `{server_icon}` — Server icon URL\n\n"
    "-# Use these in any text field of the embed."
)

# ─── Embed helpers ────────────────────────────────────────────────────────────

def _ok_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=OK_COLOR)

def _err_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=ERR_COLOR)

def _warn_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=WARN_COLOR)

def _info_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=EMBED_COLOR)

# ─── Embed render helpers ─────────────────────────────────────────────────────

def _safe_fmt(text: str, ph: dict) -> str:
    if not text:
        return ""
    pl = {k.lower(): str(v) for k, v in ph.items()}
    return re.sub(
        r"\{(\w+)\}",
        lambda m: pl.get(m.group(1).lower(), f"{{{m.group(1)}}}"),
        text,
    )

def _make_ph(member=None, role=None, target_guild=None, example=False):
    if example:
        return {
            "user":        "@ExampleUser",
            "user_name":   "ExampleUser",
            "user_id":     "123456789",
            "user_nick":   "ExampleUser",
            "user_avatar": "https://cdn.discordapp.com/embed/avatars/0.png",
            "role":        "<@&000000000>",
            "role_name":   role.name if role else "TagRole",
            "guild":       target_guild.name if target_guild else "Target Guild",
            "server_name": target_guild.name if target_guild else "Target Guild",
            "server_icon": (target_guild.icon.url if target_guild and target_guild.icon
                            else "https://cdn.discordapp.com/embed/avatars/0.png"),
        }
    return {
        "user":        member.mention,
        "user_name":   member.name,
        "user_id":     str(member.id),
        "user_nick":   member.display_name,
        "user_avatar": member.display_avatar.url,
        "role":        role.mention if role else "",
        "role_name":   role.name    if role else "",
        "guild":       target_guild.name if target_guild else member.guild.name,
        "server_name": member.guild.name,
        "server_icon": (member.guild.icon.url if member.guild.icon
                        else "https://cdn.discordapp.com/embed/avatars/0.png"),
    }

def _default_embed(event: str) -> dict:
    if event == "add":
        return {
            "content":     None,
            "title":       "Guild Tag Added",
            "description": "> {user} has been given {role} for adding the guild tag in their profile.",
            "color":       0x23A55A,
            "author_name": None, "author_icon": None,
            "footer_text": "We value your contribution to our server!",
            "footer_icon": None,
            "thumbnail":   None, "image": None,
        }
    return {
        "content":     None,
        "title":       "Guild Tag Removed",
        "description": "> {user} has been removed from {role} for removing the guild tag from their profile.",
        "color":       0xF23F43,
        "author_name": None, "author_icon": None,
        "footer_text": "We hope you will come back.",
        "footer_icon": None,
        "thumbnail":   None, "image": None,
    }

def _build_log_embed(ed: dict, ph: dict) -> tuple[str | None, discord.Embed]:
    """Build (content, embed) for the tag log message."""
    raw_content = ed.get("content") or None
    content     = _safe_fmt(raw_content, ph) if raw_content else None

    color_val = ed.get("color") or EMBED_COLOR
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

    return content, embed

# ─── Primary guild helpers ────────────────────────────────────────────────────

def _get_pg_id(user_or_member) -> int | None:
    pg = getattr(user_or_member, "primary_guild", None)
    if pg is None:
        return None
    if not getattr(pg, "identity_enabled", False):
        return None
    pg_id = getattr(pg, "id", None)
    return int(pg_id) if pg_id is not None else None

# ─── Database ─────────────────────────────────────────────────────────────────

async def _init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tag_configs (
                guild_id        INTEGER PRIMARY KEY,
                target_guild_id INTEGER,
                role_id         INTEGER,
                add_message     TEXT,
                remove_message  TEXT,
                log_channel_id  INTEGER,
                embed_add       TEXT,
                embed_remove    TEXT
            )
        """)
        for col in ("embed_add", "embed_remove"):
            try:
                await db.execute(f"ALTER TABLE tag_configs ADD COLUMN {col} TEXT")
            except Exception:
                pass
        await db.commit()

async def _get_config(guild_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT target_guild_id, role_id, add_message, remove_message, "
            "log_channel_id, embed_add, embed_remove "
            "FROM tag_configs WHERE guild_id = ?",
            (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return None
    tgid, rid, am, rm, lcid, ea, er = row
    return {
        "target_guild_id":  tgid,
        "role_id":          rid,
        "add_message":      am,
        "remove_message":   rm,
        "log_channel_id":   lcid,
        "embed_add_raw":    ea,
        "embed_remove_raw": er,
        "embed_add":        json.loads(ea) if ea else _default_embed("add"),
        "embed_remove":     json.loads(er) if er else _default_embed("remove"),
    }

async def _get_all_configs() -> list[tuple]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT guild_id, target_guild_id, role_id, log_channel_id, embed_add, embed_remove "
            "FROM tag_configs"
        ) as cursor:
            return await cursor.fetchall()

async def _save_config(guild_id, target_guild_id, role_id, add_message, remove_message, log_channel_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO tag_configs
                (guild_id, target_guild_id, role_id, add_message, remove_message, log_channel_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                target_guild_id = excluded.target_guild_id,
                role_id         = excluded.role_id,
                add_message     = excluded.add_message,
                remove_message  = excluded.remove_message,
                log_channel_id  = excluded.log_channel_id
            """,
            (guild_id, target_guild_id, role_id, add_message, remove_message, log_channel_id),
        )
        await db.commit()

async def _save_embed(guild_id: int, event: str, ed: dict):
    col = "embed_add" if event == "add" else "embed_remove"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"UPDATE tag_configs SET {col} = ? WHERE guild_id = ?",
            (json.dumps(ed), guild_id)
        )
        await db.commit()

async def _delete_config(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM tag_configs WHERE guild_id = ?", (guild_id,))
        await db.commit()

async def _save_log_channel(guild_id: int, log_channel_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE tag_configs SET log_channel_id = ? WHERE guild_id = ?",
            (log_channel_id, guild_id),
        )
        await db.commit()

# ─── Embed Editor Modals ──────────────────────────────────────────────────────

class TEContentModal(discord.ui.Modal, title="Set Message Content"):
    inp = discord.ui.TextInput(
        label="Message Content (supports placeholders)",
        style=discord.TextStyle.paragraph,
        placeholder="e.g.  {user} just tagged up! 🎉",
        max_length=2000, required=False,
    )

    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("content"):
            self.inp.default = vr.ed["content"]

    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["content"] = self.inp.value or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TETitleModal(discord.ui.Modal, title="Set Title"):
    inp = discord.ui.TextInput(label="Title (supports placeholders)", max_length=256, required=False)

    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("title"):
            self.inp.default = vr.ed["title"]

    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["title"] = self.inp.value or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TEDescModal(discord.ui.Modal, title="Set Description"):
    inp = discord.ui.TextInput(
        label="Description (supports placeholders)",
        style=discord.TextStyle.paragraph, max_length=4000, required=False,
    )

    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.ed.get("description"):
            self.inp.default = vr.ed["description"]

    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["description"] = self.inp.value or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TEColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#23A55A", max_length=7)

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
                embed=_err_embed("### ❌ Invalid Color\n\n> Use a format like `#FF0000`."),
                ephemeral=True,
            )
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TEAuthorModal(discord.ui.Modal, title="Set Author"):
    author_name = discord.ui.TextInput(label="Author Name", max_length=256, required=False)
    author_icon = discord.ui.TextInput(
        label="Author Icon URL",
        placeholder="https://... or {user_avatar} / {server_icon}",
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
                embed=_err_embed(
                    "### ❌ Invalid Icon\n\n"
                    "> Use a URL or `{user_avatar}` / `{server_icon}`."
                ),
                ephemeral=True,
            )
        self.vr.ed["author_name"] = self.author_name.value or None
        self.vr.ed["author_icon"] = icon or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TEFooterModal(discord.ui.Modal, title="Set Footer"):
    footer_text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    footer_icon = discord.ui.TextInput(
        label="Footer Icon URL",
        placeholder="https://... or {user_avatar} / {server_icon}",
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
                embed=_err_embed(
                    "### ❌ Invalid Icon\n\n"
                    "> Use a URL or `{user_avatar}` / `{server_icon}`."
                ),
                ephemeral=True,
            )
        self.vr.ed["footer_text"] = self.footer_text.value or None
        self.vr.ed["footer_icon"] = icon or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)


class TEImagesModal(discord.ui.Modal, title="Set Images"):
    thumbnail = discord.ui.TextInput(
        label="Thumbnail URL",
        placeholder="https://... or {user_avatar} / {server_icon}",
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
                embed=_err_embed(
                    "### ❌ Invalid Thumbnail\n\n"
                    "> Use a URL or a placeholder like `{user_avatar}`."
                ),
                ephemeral=True,
            )
        if img and not img.startswith("http"):
            return await i.response.send_message(
                embed=_err_embed(
                    "### ❌ Invalid Image\n\n"
                    "> Must be a valid `https://` URL."
                ),
                ephemeral=True,
            )
        self.vr.ed["thumbnail"] = th  or None
        self.vr.ed["image"]     = img or None
        self.vr._build()
        await i.response.edit_message(embed=self.vr._status_embed(), view=self.vr)

# ─── Embed Editor View ────────────────────────────────────────────────────────

class TagEmbedEditorView(discord.ui.View):
    def __init__(self, guild_id: int, author_id: int, guild, target_guild, role,
                 event: str, ed: dict):
        super().__init__(timeout=600)
        self.guild_id     = guild_id
        self.author_id    = author_id
        self.guild        = guild
        self.target_guild = target_guild
        self.role         = role
        self.event        = event
        self.ed           = ed
        self._build()

    def _build(self):
        self.clear_items()
        S = discord.ButtonStyle.secondary
        G = discord.ButtonStyle.success
        D = discord.ButtonStyle.danger

        buttons = [
            ("Content",     S, "te_content", 0),
            ("Title",       S, "te_title",   0),
            ("Description", S, "te_desc",    0),
            ("Color",       S, "te_color",   0),
            ("Author",      S, "te_author",  0),
            ("Footer",      S, "te_footer",  1),
            ("Images",      S, "te_images",  1),
            ("Variables",   S, "te_vars",    1),
            ("Reset",       D, "te_reset",   1),
            ("Save",        G, "te_save",    2),
            ("Cancel",      D, "te_cancel",  2),
        ]
        cbs = {
            "te_content": self._cb_content,
            "te_title":   self._cb_title,
            "te_desc":    self._cb_desc,
            "te_color":   self._cb_color,
            "te_author":  self._cb_author,
            "te_footer":  self._cb_footer,
            "te_images":  self._cb_images,
            "te_vars":    self._cb_vars,
            "te_reset":   self._cb_reset,
            "te_save":    self._cb_save,
            "te_cancel":  self._cb_cancel,
        }
        for label, style, cid, row in buttons:
            btn = discord.ui.Button(label=label, style=style, custom_id=cid, row=row)
            btn.callback = cbs[cid]
            self.add_item(btn)

    def _status_embed(self) -> discord.Embed:
        ed        = self.ed
        event_lbl = "Added" if self.event == "add" else "Removed"
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"
        ph        = _make_ph(role=self.role, target_guild=self.target_guild, example=True)

        embed = discord.Embed(
            title=f"⚙️ Tag Embed Editor — Tag {event_lbl}",
            color=ed.get("color") or EMBED_COLOR,
        )

        status = (
            f"> **Content:** {(ed.get('content') or 'Not set')[:80]}\n"
            f"> **Title:** {(ed.get('title') or 'Not set')[:80]}\n"
            f"> **Description:** {(ed.get('description') or 'Not set')[:80]}\n"
            f"> **Color:** `{color_str}`\n"
            f"> **Author:** {ed.get('author_name') or 'Not set'}\n"
            f"> **Footer:** {ed.get('footer_text') or 'Not set'}\n"
            f"> **Thumbnail:** {'✅ Set' if ed.get('thumbnail') else 'Not set'}"
            f"  ·  **Image:** {'✅ Set' if ed.get('image') else 'Not set'}"
        )
        embed.add_field(name="Current Settings", value=status, inline=False)

        preview_lines = ["-# Variables like `{user}`, `{role}`, `{guild}` will be filled in."]
        if ed.get("content"):      preview_lines.append(f"📨 **Content:** {_safe_fmt(ed['content'], ph)[:120]}")
        if ed.get("author_name"):  preview_lines.append(f"👤 **Author:** {_safe_fmt(ed['author_name'], ph)}")
        if ed.get("title"):        preview_lines.append(f"**{_safe_fmt(ed['title'], ph)}**")
        if ed.get("description"):  preview_lines.append(_safe_fmt(ed["description"], ph)[:300])
        if ed.get("footer_text"):  preview_lines.append(f"-# Footer: {_safe_fmt(ed['footer_text'], ph)}")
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

    async def _cb_content(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEContentModal(self))

    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TETitleModal(self))

    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEDescModal(self))

    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEColorModal(self))

    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEAuthorModal(self))

    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEFooterModal(self))

    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(TEImagesModal(self))

    async def _cb_vars(self, i):
        if not await self._guard(i): return
        await i.response.send_message(
            embed=_info_embed(PLACEHOLDER_DOCS),
            ephemeral=True,
        )

    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self.ed = _default_embed(self.event)
        self._build()
        await i.response.edit_message(embed=self._status_embed(), view=self)

    async def _cb_save(self, i):
        if not await self._guard(i): return
        if not any(self.ed.get(k) for k in ("content", "title", "description")):
            return await i.response.send_message(
                embed=_err_embed(
                    "### ❌ Incomplete\n\n"
                    "> Set at least a **content**, **title**, or **description**."
                ),
                ephemeral=True,
            )
        await _save_embed(self.guild_id, self.event, self.ed)
        event_lbl = "Added" if self.event == "add" else "Removed"
        done_embed = discord.Embed(
            description=(
                f"### ✅ Saved!\n\n"
                f"> Tag **{event_lbl}** embed updated successfully."
            ),
            color=OK_COLOR,
        )
        await i.response.edit_message(embed=done_embed, view=None)

    async def _cb_cancel(self, i):
        if not await self._guard(i): return
        cancelled_embed = discord.Embed(
            description="### Cancelled\n\n> No changes were saved.",
            color=0x1A1818,
        )
        await i.response.edit_message(embed=cancelled_embed, view=None)

# ─── Edit Picker View ─────────────────────────────────────────────────────────

class TagEditPickerView(discord.ui.View):
    def __init__(self, guild_id, author_id, guild, target_guild, role, config, ctx):
        super().__init__(timeout=60)
        self.guild_id     = guild_id
        self.author_id    = author_id
        self.guild        = guild
        self.target_guild = target_guild
        self.role         = role
        self.config       = config
        self.ctx          = ctx
        self._build()

    def _build(self):
        self.clear_items()
        add_btn    = discord.ui.Button(label="Edit Tag Added Embed",   style=discord.ButtonStyle.success,   custom_id="tep_add",    row=0)
        remove_btn = discord.ui.Button(label="Edit Tag Removed Embed", style=discord.ButtonStyle.danger,    custom_id="tep_remove", row=0)
        cancel_btn = discord.ui.Button(label="Cancel",                 style=discord.ButtonStyle.secondary, custom_id="tep_cancel", row=0)
        add_btn.callback    = self._add
        remove_btn.callback = self._remove
        cancel_btn.callback = self._cancel
        self.add_item(add_btn)
        self.add_item(remove_btn)
        self.add_item(cancel_btn)

    def _picker_embed(self) -> discord.Embed:
        return discord.Embed(
            title="✏️ Edit Tag Role Embed",
            description=(
                "> Choose which event embed to customise.\n\n"
                "> **Tag Added** — sent when a member adds the guild tag.\n"
                "> **Tag Removed** — sent when a member removes the guild tag."
            ),
            color=EMBED_COLOR,
        )

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                embed=_err_embed("### ❌ Unauthorized\n\n> This doesn't belong to you."),
                ephemeral=True,
            )
            return False
        return True

    async def _open_editor(self, i: discord.Interaction, event: str):
        ed = (self.config["embed_add"] if event == "add" else self.config["embed_remove"]).copy()
        editor = TagEmbedEditorView(
            self.guild_id, self.author_id, self.guild,
            self.target_guild, self.role, event, ed,
        )
        await i.response.edit_message(embed=editor._status_embed(), view=editor)

    async def _add(self, i: discord.Interaction):
        if not await self._guard(i): return
        await self._open_editor(i, "add")

    async def _remove(self, i: discord.Interaction):
        if not await self._guard(i): return
        await self._open_editor(i, "remove")

    async def _cancel(self, i: discord.Interaction):
        if not await self._guard(i): return
        cancelled_embed = discord.Embed(
            description="### Cancelled\n\n> No changes were made.",
            color=0x1A1818,
        )
        await i.response.edit_message(embed=cancelled_embed, view=None)

# ─── Cog ──────────────────────────────────────────────────────────────────────

class TagRole(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(_init_db())

    # ── Core processing ───────────────────────────────────────────────────────

    async def _process_member(
        self,
        member: discord.Member,
        new_pg_id: int | None,
        old_pg_id: int | None,
    ):
        guild = member.guild

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT guild_id, role_id, log_channel_id, embed_add, embed_remove "
                "FROM tag_configs WHERE target_guild_id = ?",
                (guild.id,)
            ) as cursor:
                rows = await cursor.fetchall()

        for cfg_guild_id, role_id, log_channel_id, ea, er in rows:
            role        = guild.get_role(role_id)
            log_channel = guild.get_channel(log_channel_id)

            if not role or not log_channel:
                continue

            ed_add    = json.loads(ea) if ea else _default_embed("add")
            ed_remove = json.loads(er) if er else _default_embed("remove")

            has_tag = (new_pg_id == guild.id)
            had_tag = (old_pg_id == guild.id)

            if has_tag and role not in member.roles:
                try:
                    await member.add_roles(role, reason="Guild tag detected in profile")
                except (discord.Forbidden, discord.HTTPException) as exc:
                    print(f"[TagRole] Failed to add role to {member}: {exc}")
                    continue
                ph = _make_ph(member=member, role=role, target_guild=guild)
                try:
                    _content, _embed = _build_log_embed(ed_add, ph)
                    await log_channel.send(
                        content=_content or member.mention,
                        embed=_embed,
                    )
                except Exception as exc:
                    print(f"[TagRole] Failed to send add-log: {exc}")

            elif had_tag and not has_tag and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Guild tag removed from profile")
                except (discord.Forbidden, discord.HTTPException) as exc:
                    print(f"[TagRole] Failed to remove role from {member}: {exc}")
                    continue
                ph = _make_ph(member=member, role=role, target_guild=guild)
                try:
                    _content, _embed = _build_log_embed(ed_remove, ph)
                    await log_channel.send(
                        content=_content or member.mention,
                        embed=_embed,
                    )
                except Exception as exc:
                    print(f"[TagRole] Failed to send remove-log: {exc}")

    # ── Listeners ─────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_user_update(self, before: discord.User, after: discord.User):
        old_pg_id = _get_pg_id(before)
        new_pg_id = _get_pg_id(after)
        if old_pg_id == new_pg_id:
            return
        for guild in self.bot.guilds:
            member = guild.get_member(after.id)
            if member is None:
                continue
            await self._process_member(member, new_pg_id, old_pg_id)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        old_pg_id = _get_pg_id(before)
        new_pg_id = _get_pg_id(after)
        if old_pg_id == new_pg_id:
            return
        await self._process_member(after, new_pg_id, old_pg_id)

    # ── Commands ──────────────────────────────────────────────────────────────

    @commands.group(name="tagrole", invoke_without_command=True, aliases=["tr"],
                    help="Manage guild tag role system.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def _tagrole(self, ctx):
        config = await _get_config(ctx.guild.id)
        prefix = ctx.prefix

        embed = discord.Embed(
            title=f"{EMOJIS['tag']} Guild Tag Role System",
            description=(
                "Automatically assign roles based on guild tags in user profiles.\n\n"
                f"**Commands**\n"
                f"> `{prefix}tagrole setup <guild_id> <role_id> <log_channel_id>`\n"
                f"> `{prefix}tagrole config` — View current configuration\n"
                f"> `{prefix}tagrole channel <#channel>` — Update log channel\n"
                f"> `{prefix}tagrole edit` — Edit log embeds\n"
                f"> `{prefix}tagrole test [add|remove]` — Preview embeds\n"
                f"> `{prefix}tagrole disable` — Disable the system\n\n"
                f"**Variables:** `{{user}}` `{{role}}` `{{guild}}`"
            ),
            color=EMBED_COLOR,
        )

        if config:
            target_guild = self.bot.get_guild(config["target_guild_id"])
            role         = target_guild.get_role(config["role_id"]) if target_guild else None
            log_channel  = target_guild.get_channel(config["log_channel_id"]) if target_guild else None
            has_custom_add    = bool(config.get("embed_add_raw"))
            has_custom_remove = bool(config.get("embed_remove_raw"))
            status_block = (
                f"> **Status:** Active\n"
                f"> **Target Guild:** {target_guild.name if target_guild else 'Unknown'}\n"
                f"> **Role:** {role.mention if role else '`Unknown`'}\n"
                f"> **Log Channel:** {log_channel.mention if log_channel else '`Unknown`'}\n"
                f"> **Add Embed:** {'Custom ✅' if has_custom_add else 'Default'}\n"
                f"> **Remove Embed:** {'Custom ✅' if has_custom_remove else 'Default'}"
            )
        else:
            status_block = f"> **Status:** Not Configured\n> Use `{prefix}tagrole setup` to configure."

        embed.add_field(name="Current Status", value=status_block, inline=False)
        await ctx.send(embed=embed)

    @_tagrole.command(name="setup", help="Setup the guild tag role system.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _setup(self, ctx, target_guild_id: int, role_id: int, log_channel_id: int, *, messages: str = None):
        target_guild = self.bot.get_guild(target_guild_id)
        if not target_guild:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Invalid Guild\n\n"
                f"> The specified guild ID is invalid or the bot is not in that guild."
            ))

        role = target_guild.get_role(role_id)
        if not role:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Invalid Role\n\n"
                f"> The specified role ID does not exist in **{target_guild.name}**."
            ))

        log_channel = target_guild.get_channel(log_channel_id)
        if not log_channel:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Invalid Channel\n\n"
                f"> The specified log channel does not exist in **{target_guild.name}**."
            ))

        if messages is None:
            add_msg    = "**{user} has been given the role {role} for adding the guild tag in their profile.**"
            remove_msg = "**{user} has been removed from the role {role} for removing the guild tag in their profile.**"
        else:
            parts      = messages.split("|")
            add_msg    = parts[0].strip()
            remove_msg = parts[1].strip() if len(parts) > 1 else (
                "**{user} has been removed from the role {role} for removing the guild tag in their profile.**"
            )

        await _save_config(ctx.guild.id, target_guild_id, role_id, add_msg, remove_msg, log_channel_id)

        embed = discord.Embed(
            description=(
                f"### {EMOJIS['success']} Tag System Configured\n\n"
                f"> **Target Guild:** {target_guild.name}\n"
                f"> **Role:** {role.mention}\n"
                f"> **Log Channel:** {log_channel.mention}\n\n"
                f"> Use `{ctx.prefix}tagrole edit` to customise the embed appearance."
            ),
            color=OK_COLOR,
        )
        await ctx.reply(embed=embed)

    @_tagrole.command(name="config", help="View current tag role configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _config(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            return await ctx.reply(embed=_warn_embed(
                f"### {EMOJIS['warning']} Not Configured\n\n"
                f"> Tag role system is not configured.\n"
                f"> Use `{ctx.prefix}tagrole setup` to configure."
            ))

        target_guild = self.bot.get_guild(config["target_guild_id"])
        role         = target_guild.get_role(config["role_id"]) if target_guild else None
        log_channel  = target_guild.get_channel(config["log_channel_id"]) if target_guild else None
        has_custom_add    = bool(config.get("embed_add_raw"))
        has_custom_remove = bool(config.get("embed_remove_raw"))

        guild_display   = target_guild.name if target_guild else f"Unknown (`{config['target_guild_id']}`)"
        role_display    = role.mention if role else f"`Unknown ({config['role_id']})`"
        channel_display = log_channel.mention if log_channel else f"`Unknown ({config['log_channel_id']})`"

        embed = discord.Embed(
            title=f"{EMOJIS['tag']} Tag Role Configuration — {ctx.guild.name}",
            description=(
                f"> **Target Guild:** {guild_display}\n"
                f"> **Role:** {role_display}\n"
                f"> **Log Channel:** {channel_display}\n"
                f"> **Add Embed:** {'Custom ✅' if has_custom_add else 'Default'}\n"
                f"> **Remove Embed:** {'Custom ✅' if has_custom_remove else 'Default'}"
            ),
            color=EMBED_COLOR,
        )
        await ctx.reply(embed=embed)

    @_tagrole.command(name="disable", help="Disable the tag role system.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _disable(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            return await ctx.reply(embed=_warn_embed(
                f"### {EMOJIS['warning']} Not Configured\n\n> Tag role system is not configured."
            ))
        await _delete_config(ctx.guild.id)
        await ctx.reply(embed=_ok_embed(
            f"### {EMOJIS['success']} System Disabled\n\n"
            f"> Tag role system has been disabled for **{ctx.guild.name}**.\n"
            f"> Use `{ctx.prefix}tagrole setup` to re-enable."
        ))

    @_tagrole.command(name="channel", help="Update the log channel. Usage: tagrole channel <channel>")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _channel(self, ctx, channel: discord.TextChannel):
        config = await _get_config(ctx.guild.id)
        if not config:
            return await ctx.reply(embed=_warn_embed(
                f"### {EMOJIS['warning']} Not Configured\n\n"
                f"> Tag role system is not configured.\n"
                f"> Use `{ctx.prefix}tagrole setup` to configure."
            ))

        target_guild = self.bot.get_guild(config["target_guild_id"])

        if target_guild is None or channel.guild.id != target_guild.id:
            tg_name = target_guild.name if target_guild else f"ID {config['target_guild_id']}"
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Wrong Server\n\n"
                f"> The log channel must be in the target guild **{tg_name}**.\n"
                f"> Please mention or provide the ID of a channel from that server."
            ))

        await _save_log_channel(ctx.guild.id, channel.id)
        await ctx.reply(embed=_ok_embed(
            f"### {EMOJIS['success']} Log Channel Updated\n\n"
            f"> Tag role logs will now be sent to {channel.mention}."
        ))

    @_channel.error
    async def _channel_error(self, ctx, error):
        if isinstance(error, commands.MissingRequiredArgument):
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Missing Channel\n\n"
                f"> Please provide a channel mention or ID.\n"
                f"> Usage: `{ctx.prefix}tagrole channel <#channel>`"
            ))
        if isinstance(error, commands.ChannelNotFound):
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Channel Not Found\n\n"
                f"> Could not find that channel. Make sure the bot can see it."
            ))

    @_tagrole.command(name="test", help="Preview tag role embeds. Usage: tagrole test [add|remove]")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _test(self, ctx, event: str = "add"):
        event = event.lower()
        if event not in ("add", "remove"):
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Invalid Event\n\n> Use `add` or `remove`."
            ))

        config = await _get_config(ctx.guild.id)
        if not config:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Not Configured\n\n"
                f"> Use `{ctx.prefix}tagrole setup` first."
            ))

        target_guild = self.bot.get_guild(config["target_guild_id"])
        role         = target_guild.get_role(config["role_id"]) if target_guild else None
        log_channel  = target_guild.get_channel(config["log_channel_id"]) if target_guild else None

        if not log_channel:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} No Log Channel\n\n"
                f"> The configured log channel no longer exists."
            ))

        has_manage_roles = (
            target_guild is not None
            and role is not None
            and target_guild.me.guild_permissions.manage_roles
        )

        checks = (
            f"> **Target Guild:** {'✅ Found' if target_guild else '❌ Not Found'}\n"
            f"> **Role:** {'✅ Found' if role else '❌ Not Found'}\n"
            f"> **Log Channel:** {'✅ Found' if log_channel else '❌ Not Found'}\n"
            f"> **Bot Permissions:** {'✅ Sufficient' if has_manage_roles else '❌ Insufficient'}"
        )
        embed = discord.Embed(
            title=f"{EMOJIS['tag']} Configuration Test",
            description=f"{checks}\n\n> Preview sent to {log_channel.mention}.",
            color=EMBED_COLOR,
        )
        await ctx.reply(embed=embed)

        ph = _make_ph(member=ctx.author, role=role, target_guild=target_guild)
        ed = config["embed_add"] if event == "add" else config["embed_remove"]
        _content, _embed = _build_log_embed(ed, ph)
        await log_channel.send(
            content=_content or ctx.author.mention,
            embed=_embed,
        )

    @_tagrole.command(name="edit", help="Edit the tag role log embeds.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _edit(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            return await ctx.reply(embed=_err_embed(
                f"### {EMOJIS['error']} Not Configured\n\n"
                f"> Run `{ctx.prefix}tagrole setup` first."
            ))

        target_guild = self.bot.get_guild(config["target_guild_id"])
        role         = target_guild.get_role(config["role_id"]) if target_guild else None

        picker = TagEditPickerView(
            ctx.guild.id, ctx.author.id, ctx.guild,
            target_guild, role, config, ctx,
        )
        picker_embed = discord.Embed(
            title="✏️ Edit Tag Role Embed",
            description=(
                "> Choose which event embed to customise.\n\n"
                "> **Tag Added** — sent when a member adds the guild tag.\n"
                "> **Tag Removed** — sent when a member removes the guild tag."
            ),
            color=EMBED_COLOR,
        )
        await ctx.send(embed=picker_embed, view=picker)


async def setup(bot):
    await bot.add_cog(TagRole(bot))