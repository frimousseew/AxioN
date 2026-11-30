import discord
from discord.ext import commands
import aiosqlite
import os
import re
import json
from utils.Tools import *

# --- DATABASE PATHS ---
VANITY_DB = "db/vanity.db"

# ─── Placeholder Docs ────────────────────────────────────────────────────────

PLACEHOLDER_DOCS = (
    "**Available Placeholders**\n\n"
    "`{user}` — Mentions the user\n"
    "`{user_name}` — Username\n"
    "`{user_id}` — User ID\n"
    "`{user_nick}` — Server nickname\n"
    "`{user_avatar}` — Avatar URL\n"
    "`{role}` — Role mention\n"
    "`{role_name}` — Role name\n"
    "`{vanity}` — The matched vanity string\n"
    "`{server_name}` — Server name\n"
    "`{server_id}` — Server ID\n"
    "`{server_membercount}` — Member count\n"
    "`{server_icon}` — Server icon URL\n\n"
    "-# Use these in any text field of the embed or the content message."
)

# ─── Helpers ─────────────────────────────────────────────────────────────────

def _make_embed(description: str, color: int = 0x1A1818, title: str = None) -> discord.Embed:
    embed = discord.Embed(description=description, color=color)
    if title:
        embed.title = title
    return embed

def _safe_fmt(text: str, ph: dict) -> str:
    if not text:
        return ""
    pl = {k.lower(): str(v) for k, v in ph.items()}
    return re.sub(
        r"\{(\w+)\}",
        lambda m: pl.get(m.group(1).lower(), f"{{{m.group(1)}}}"),
        text,
    )

def _make_ph(member=None, guild=None, role=None, vanity="", example=False):
    if example:
        g = guild
        return {
            "user":               "@ExampleUser",
            "user_name":          "ExampleUser",
            "user_id":            "123456789",
            "user_nick":          "ExampleUser",
            "user_avatar":        "https://cdn.discordapp.com/embed/avatars/0.png",
            "role":               "<@&000000000>",
            "role_name":          role.name if role else "VanityRole",
            "vanity":             vanity or ".gg/example",
            "server_name":        g.name if g else "Your Server",
            "server_id":          str(g.id) if g else "000000000",
            "server_membercount": str(g.member_count) if g else "100",
            "server_icon":        (g.icon.url if g and g.icon
                                   else "https://cdn.discordapp.com/embed/avatars/0.png"),
        }
    return {
        "user":               member.mention,
        "user_name":          member.name,
        "user_id":            str(member.id),
        "user_nick":          member.display_name,
        "user_avatar":        member.display_avatar.url,
        "role":               role.mention if role else "",
        "role_name":          role.name    if role else "",
        "vanity":             vanity,
        "server_name":        member.guild.name,
        "server_id":          str(member.guild.id),
        "server_membercount": str(member.guild.member_count),
        "server_icon":        (member.guild.icon.url if member.guild.icon
                               else "https://cdn.discordapp.com/embed/avatars/0.png"),
    }

def _default_embed_data(event: str) -> dict:
    if event == "add":
        return {
            "title":       "Vanity Role Added",
            "description": "> {user} has been given {role} for using `{vanity}` in their status!",
            "color":       0x23A55A,
            "author_name": None, "author_icon": None,
            "footer_text": None, "footer_icon": None,
            "thumbnail":   None, "image":       None,
            "content":     None,  # plain message sent outside the embed
        }
    return {
        "title":       "Vanity Role Removed",
        "description": "> {user} no longer has `{vanity}` in their status. {role} has been removed.",
        "color":       0xF23F43,
        "author_name": None, "author_icon": None,
        "footer_text": None, "footer_icon": None,
        "thumbnail":   None, "image":       None,
        "content":     None,  # plain message sent outside the embed
    }

def _build_embed(ed: dict, ph: dict) -> tuple[discord.Embed, str | None]:
    """Returns (embed, content_string | None)."""
    color_val = ed.get("color") or 0x2B2D31
    embed = discord.Embed(color=color_val)

    if ed.get("title"):
        embed.title = _safe_fmt(ed["title"], ph)
    if ed.get("description"):
        embed.description = _safe_fmt(ed["description"], ph)

    if ed.get("author_name"):
        author_icon = _safe_fmt(ed.get("author_icon") or "", ph).strip()
        embed.set_author(
            name=_safe_fmt(ed["author_name"], ph),
            icon_url=author_icon if author_icon.startswith("http") else discord.Embed.Empty,
        )
    if ed.get("footer_text"):
        footer_icon = _safe_fmt(ed.get("footer_icon") or "", ph).strip()
        embed.set_footer(
            text=_safe_fmt(ed["footer_text"], ph),
            icon_url=footer_icon if footer_icon.startswith("http") else discord.Embed.Empty,
        )

    th_url = _safe_fmt(ed.get("thumbnail") or "", ph).strip()
    if th_url and th_url.startswith("http"):
        embed.set_thumbnail(url=th_url)

    img_url = _safe_fmt(ed.get("image") or "", ph).strip()
    if img_url and img_url.startswith("http"):
        embed.set_image(url=img_url)

    content = None
    if ed.get("content"):
        content = _safe_fmt(ed["content"], ph)

    return embed, content

# ─── DB helpers ───────────────────────────────────────────────────────────────

async def _init_db():
    os.makedirs(os.path.dirname(VANITY_DB), exist_ok=True)
    async with aiosqlite.connect(VANITY_DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS vanity_roles (
                guild_id       INTEGER PRIMARY KEY,
                vanity         TEXT    NOT NULL,
                role_id        INTEGER NOT NULL,
                log_channel_id INTEGER NOT NULL,
                embed_add      TEXT,
                embed_remove   TEXT
            )
        """)
        for col in ("embed_add", "embed_remove"):
            try:
                await db.execute(f"ALTER TABLE vanity_roles ADD COLUMN {col} TEXT")
            except Exception:
                pass
        await db.commit()

async def _get_config(guild_id: int) -> dict | None:
    async with aiosqlite.connect(VANITY_DB) as db:
        async with db.execute(
            "SELECT vanity, role_id, log_channel_id, embed_add, embed_remove "
            "FROM vanity_roles WHERE guild_id = ?",
            (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if not row:
        return None
    vanity_raw, role_id, log_ch, ea, er = row
    try:
        vanities = json.loads(vanity_raw) if vanity_raw.startswith("[") else [vanity_raw]
    except Exception:
        vanities = [vanity_raw]
    return {
        "vanities":       vanities,
        "role_id":        role_id,
        "log_channel_id": log_ch,
        "embed_add":      json.loads(ea) if ea else _default_embed_data("add"),
        "embed_remove":   json.loads(er) if er else _default_embed_data("remove"),
    }

async def _save_embed(guild_id: int, event: str, ed: dict):
    col = "embed_add" if event == "add" else "embed_remove"
    async with aiosqlite.connect(VANITY_DB) as db:
        await db.execute(
            f"UPDATE vanity_roles SET {col} = ? WHERE guild_id = ?",
            (json.dumps(ed), guild_id)
        )
        await db.commit()

async def _set_vanities(guild_id: int, vanities: list[str]):
    async with aiosqlite.connect(VANITY_DB) as db:
        await db.execute(
            "UPDATE vanity_roles SET vanity = ? WHERE guild_id = ?",
            (json.dumps(vanities), guild_id)
        )
        await db.commit()

async def _save_log_channel(guild_id: int, log_channel_id: int):
    async with aiosqlite.connect(VANITY_DB) as db:
        await db.execute(
            "UPDATE vanity_roles SET log_channel_id = ? WHERE guild_id = ?",
            (log_channel_id, guild_id)
        )
        await db.commit()

# ─── Embed Editor Modals ─────────────────────────────────────────────────────

class VETitleModal(discord.ui.Modal, title="Set Title"):
    inp = discord.ui.TextInput(label="Title (supports placeholders)", max_length=256, required=False)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("title"): self.inp.default = vr.ed["title"]
    async def on_submit(self, i):
        self.vr.ed["title"] = self.inp.value or None
        await i.response.defer(); await self.vr._sync()

class VEDescModal(discord.ui.Modal, title="Set Description"):
    inp = discord.ui.TextInput(
        label="Description (supports placeholders)",
        style=discord.TextStyle.paragraph, max_length=4000, required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("description"): self.inp.default = vr.ed["description"]
    async def on_submit(self, i):
        self.vr.ed["description"] = self.inp.value or None
        await i.response.defer(); await self.vr._sync()

class VEColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#23A55A", max_length=7)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("color"): self.color.default = f"#{vr.ed['color']:06X}"
    async def on_submit(self, i):
        try:
            self.vr.ed["color"] = int(self.color.value.strip("#"), 16)
        except ValueError:
            embed = _make_embed("> Use a format like `#FF0000`.", 0xFF4444, "❌ Invalid Color")
            return await i.response.send_message(embed=embed, ephemeral=True)
        await i.response.defer(); await self.vr._sync()

class VEAuthorModal(discord.ui.Modal, title="Set Author"):
    author_name = discord.ui.TextInput(label="Author Name", max_length=256, required=False)
    author_icon = discord.ui.TextInput(
        label="Author Icon URL",
        placeholder="https://... or {user_avatar} / {server_icon}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("author_name"): self.author_name.default = vr.ed["author_name"]
        if vr.ed.get("author_icon"): self.author_icon.default = vr.ed["author_icon"]
    async def on_submit(self, i):
        icon = self.author_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            embed = _make_embed("> Use a URL or `{user_avatar}` / `{server_icon}`.", 0xFF4444, "❌ Invalid Icon")
            return await i.response.send_message(embed=embed, ephemeral=True)
        self.vr.ed["author_name"] = self.author_name.value or None
        self.vr.ed["author_icon"] = icon or None
        await i.response.defer(); await self.vr._sync()

class VEFooterModal(discord.ui.Modal, title="Set Footer"):
    footer_text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    footer_icon = discord.ui.TextInput(
        label="Footer Icon URL",
        placeholder="https://... or {user_avatar} / {server_icon}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("footer_text"): self.footer_text.default = vr.ed["footer_text"]
        if vr.ed.get("footer_icon"): self.footer_icon.default = vr.ed["footer_icon"]
    async def on_submit(self, i):
        icon = self.footer_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            embed = _make_embed("> Use a URL or `{user_avatar}` / `{server_icon}`.", 0xFF4444, "❌ Invalid Icon")
            return await i.response.send_message(embed=embed, ephemeral=True)
        self.vr.ed["footer_text"] = self.footer_text.value or None
        self.vr.ed["footer_icon"] = icon or None
        await i.response.defer(); await self.vr._sync()

class VEImagesModal(discord.ui.Modal, title="Set Images"):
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
        super().__init__(); self.vr = vr
        if vr.ed.get("thumbnail"): self.thumbnail.default = vr.ed["thumbnail"]
        if vr.ed.get("image"):     self.image.default     = vr.ed["image"]
    async def on_submit(self, i):
        th  = self.thumbnail.value.strip()
        img = self.image.value.strip()
        if th and not (th.startswith("http") or "{" in th):
            embed = _make_embed("> Use a URL or a placeholder like `{user_avatar}`.", 0xFF4444, "❌ Invalid Thumbnail")
            return await i.response.send_message(embed=embed, ephemeral=True)
        if img and not img.startswith("http"):
            embed = _make_embed("> Must be a valid `https://` URL.", 0xFF4444, "❌ Invalid Image")
            return await i.response.send_message(embed=embed, ephemeral=True)
        self.vr.ed["thumbnail"] = th  or None
        self.vr.ed["image"]     = img or None
        await i.response.defer(); await self.vr._sync()

# ─── NEW: Content Modal ───────────────────────────────────────────────────────

class VEContentModal(discord.ui.Modal, title="Set Content Message"):
    inp = discord.ui.TextInput(
        label="Message content (supports placeholders)",
        style=discord.TextStyle.paragraph,
        placeholder="e.g. Congrats {user} !! You got the {role_name} role 🎉",
        max_length=2000,
        required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("content"): self.inp.default = vr.ed["content"]
    async def on_submit(self, i):
        self.vr.ed["content"] = self.inp.value or None
        await i.response.defer(); await self.vr._sync()

# ─── Embed Editor View ────────────────────────────────────────────────────────

class VanityEmbedEditorView(discord.ui.View):
    def __init__(self, guild_id: int, author_id: int, guild, event: str, ed: dict):
        super().__init__(timeout=600)
        self.guild_id  = guild_id
        self.author_id = author_id
        self.guild     = guild
        self.event     = event
        self.ed        = ed
        self.msg_ref   = [None]
        self._build()

    def _build(self):
        self.clear_items()
        S, G, D = discord.ButtonStyle.secondary, discord.ButtonStyle.success, discord.ButtonStyle.danger

        btns = [
            ("Title",       S, "ve_title"),
            ("Description", S, "ve_desc"),
            ("Color",       S, "ve_color"),
            ("Author",      S, "ve_author"),
            ("Footer",      S, "ve_footer"),
            ("Images",      S, "ve_images"),
            ("Content",     S, "ve_content"),   # ← NEW button
            ("Variables",   S, "ve_vars"),
            ("Reset",       D, "ve_reset"),
            ("Save",        G, "ve_save"),
            ("Cancel",      D, "ve_cancel"),
        ]
        cbs = {
            "ve_title":   self._cb_title,  "ve_desc":    self._cb_desc,
            "ve_color":   self._cb_color,  "ve_author":  self._cb_author,
            "ve_footer":  self._cb_footer, "ve_images":  self._cb_images,
            "ve_content": self._cb_content,               # ← NEW callback
            "ve_vars":    self._cb_vars,   "ve_reset":   self._cb_reset,
            "ve_save":    self._cb_save,   "ve_cancel":  self._cb_cancel,
        }
        for label, style, cid in btns:
            btn = discord.ui.Button(label=label, style=style, custom_id=cid)
            btn.callback = cbs[cid]
            self.add_item(btn)

    def _build_status_embed(self) -> discord.Embed:
        ed        = self.ed
        event_lbl = "Added" if self.event == "add" else "Removed"
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"
        ph        = _make_ph(guild=self.guild, vanity=".gg/example", example=True)

        embed = discord.Embed(
            title=f"Vanity Embed Editor — Role {event_lbl}",
            color=0x1A1818,
        )
        embed.add_field(name="Title",       value=f"`{(ed.get('title') or 'Not set')[:80]}`",       inline=True)
        embed.add_field(name="Color",       value=f"`{color_str}`",                                  inline=True)
        embed.add_field(name="Author",      value=ed.get("author_name") or "Not set",                inline=True)
        embed.add_field(name="Footer",      value=ed.get("footer_text") or "Not set",                inline=True)
        embed.add_field(name="Thumbnail",   value="✅ Set" if ed.get("thumbnail") else "Not set",    inline=True)
        embed.add_field(name="Image",       value="✅ Set" if ed.get("image") else "Not set",        inline=True)

        # ← NEW: show content field status
        content_preview = ed.get("content")
        embed.add_field(
            name="Content Message",
            value=f"`{content_preview[:80]}`" if content_preview else "Not set",
            inline=False,
        )

        desc_preview = (ed.get("description") or "Not set")[:200]
        embed.add_field(name="Description", value=desc_preview, inline=False)

        # Live preview section
        preview_lines = []
        if ed.get("content"):      preview_lines.append(f"💬 **Content:** {_safe_fmt(ed['content'], ph)[:200]}")
        if ed.get("author_name"):  preview_lines.append(f"**{_safe_fmt(ed['author_name'], ph)}**")
        if ed.get("title"):        preview_lines.append(f"**{_safe_fmt(ed['title'], ph)}**")
        if ed.get("description"):  preview_lines.append(_safe_fmt(ed["description"], ph)[:300])
        if ed.get("footer_text"):  preview_lines.append(f"*{_safe_fmt(ed['footer_text'], ph)}*")
        if preview_lines:
            embed.add_field(name="📋 Preview", value="\n".join(preview_lines)[:1024], inline=False)

        return embed

    async def _guard(self, i) -> bool:
        if i.user.id != self.author_id:
            embed = _make_embed("> This doesn't belong to you.", 0xFF4444, "❌ Unauthorized")
            await i.response.send_message(embed=embed, ephemeral=True)
            return False
        return True

    async def _sync(self):
        if not self.msg_ref[0]: return
        try:
            await self.msg_ref[0].edit(embed=self._build_status_embed(), view=self)
        except Exception as exc:
            print(f"[VanityEmbedEditorView._sync] {exc}")

    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VETitleModal(self))
    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEDescModal(self))
    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEColorModal(self))
    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEAuthorModal(self))
    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEFooterModal(self))
    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEImagesModal(self))

    # ← NEW callback
    async def _cb_content(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VEContentModal(self))

    async def _cb_vars(self, i):
        if not await self._guard(i): return
        embed = discord.Embed(description=PLACEHOLDER_DOCS, color=0x5865F2)
        await i.response.send_message(embed=embed, ephemeral=True)
    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self.ed = _default_embed_data(self.event)
        await i.response.defer(); await self.vr._sync()
    async def _cb_save(self, i):
        if not await self._guard(i): return
        if not any(self.ed.get(k) for k in ("title", "description", "content")):
            embed = _make_embed(
                "> Set at least a **title**, **description**, or **content message** before saving.",
                0xFF4444, "❌ Incomplete"
            )
            return await i.response.send_message(embed=embed, ephemeral=True)
        await _save_embed(self.guild_id, self.event, self.ed)
        if self.msg_ref[0]:
            try:
                event_lbl = "Added" if self.event == "add" else "Removed"
                done_embed = discord.Embed(
                    title="✅ Saved!",
                    description=f"> Vanity Role **{event_lbl}** embed has been updated.",
                    color=0x57F287,
                )
                await self.msg_ref[0].edit(embed=done_embed, view=None)
            except Exception:
                pass
        await i.response.defer()
    async def _cb_cancel(self, i):
        if not await self._guard(i): return
        if self.msg_ref[0]:
            try: await self.msg_ref[0].delete()
            except Exception: pass
        await i.response.defer()


# ─── Event Picker View ────────────────────────────────────────────────────────

class VanityEditPickerView(discord.ui.View):
    def __init__(self, guild_id: int, author_id: int, guild, config: dict, ctx):
        super().__init__(timeout=60)
        self.guild_id  = guild_id
        self.author_id = author_id
        self.guild     = guild
        self.config    = config
        self.ctx       = ctx
        self._build()

    def _build(self):
        self.clear_items()
        add_btn    = discord.ui.Button(label="Edit Role Added Embed",   style=discord.ButtonStyle.success,   custom_id="vep_add")
        remove_btn = discord.ui.Button(label="Edit Role Removed Embed", style=discord.ButtonStyle.danger,    custom_id="vep_remove")
        cancel_btn = discord.ui.Button(label="Cancel",                  style=discord.ButtonStyle.secondary, custom_id="vep_cancel")
        add_btn.callback    = self._add
        remove_btn.callback = self._remove
        cancel_btn.callback = self._cancel
        self.add_item(add_btn)
        self.add_item(remove_btn)
        self.add_item(cancel_btn)

    def _build_picker_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title="✏️ Edit Vanity Embed",
            description=(
                "Choose which event embed you want to customise.\n\n"
                "**Role Added** — sent when a member gains the vanity role.\n"
                "**Role Removed** — sent when a member loses the vanity role."
            ),
            color=0x1A1818,
        )
        return embed

    async def _guard(self, i):
        if i.user.id != self.author_id:
            embed = _make_embed("> This doesn't belong to you.", 0xFF4444, "❌ Unauthorized")
            await i.response.send_message(embed=embed, ephemeral=True)
            return False
        return True

    async def _open_editor(self, i, event: str):
        ed = (self.config["embed_add"] if event == "add" else self.config["embed_remove"]).copy()
        editor_view = VanityEmbedEditorView(self.guild_id, self.author_id, self.guild, event, ed)
        try: await i.message.delete()
        except Exception: pass
        sent = await self.ctx.send(embed=editor_view._build_status_embed(), view=editor_view)
        editor_view.msg_ref[0] = sent

    async def _add(self, i):
        if not await self._guard(i): return
        await i.response.defer(); await self._open_editor(i, "add")
    async def _remove(self, i):
        if not await self._guard(i): return
        await i.response.defer(); await self._open_editor(i, "remove")
    async def _cancel(self, i):
        if not await self._guard(i): return
        try: await i.message.delete()
        except Exception: pass
        await i.response.defer()


# ─── Cog ─────────────────────────────────────────────────────────────────────

class VanityRoles(commands.Cog):
    """Vanity Roles System — assigns roles based on custom status vanity strings."""

    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(_init_db())

    @staticmethod
    def _get_custom_status(member: discord.Member) -> str:
        for activity in member.activities:
            if isinstance(activity, discord.CustomActivity) and activity.name:
                return activity.name.lower()
        return ""

    async def check_vanity_and_assign(self, member: discord.Member):
        if member.bot:
            return
        config = await _get_config(member.guild.id)
        if not config:
            return

        vanities    = config["vanities"]
        role        = member.guild.get_role(config["role_id"])
        log_channel = member.guild.get_channel(config["log_channel_id"])
        if not role:
            return

        status_text = self._get_custom_status(member)
        matched_vanity = next((v for v in vanities if v.lower() in status_text), None)
        has_vanity = matched_vanity is not None

        if has_vanity and role not in member.roles:
            try:
                await member.add_roles(role, reason="Vanity Role: Requirement met")
                if log_channel:
                    ph = _make_ph(member=member, guild=member.guild, role=role, vanity=matched_vanity)
                    embed, content = _build_embed(config["embed_add"], ph)
                    await log_channel.send(content=content, embed=embed)
            except Exception:
                pass

        elif not has_vanity and role in member.roles:
            try:
                await member.remove_roles(role, reason="Vanity Role: Requirement no longer met")
                if log_channel:
                    ph = _make_ph(member=member, guild=member.guild, role=role,
                                  vanity=vanities[0] if vanities else "")
                    embed, content = _build_embed(config["embed_remove"], ph)
                    await log_channel.send(content=content, embed=embed)
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_presence_update(self, before: discord.Member, after: discord.Member):
        if not after.guild:
            return
        before_status = self._get_custom_status(before)
        after_status  = self._get_custom_status(after)
        if before_status == after_status:
            return
        await self.check_vanity_and_assign(after)

    # ── Commands ──────────────────────────────────────────────────────────────

    @commands.group(name="vanityroles", aliases=["vanity"], invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def vanityroles(self, ctx):
        await ctx.send_help(ctx.command)

    @vanityroles.command(name="setup")
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx, vanity: str, role: discord.Role, log_channel: discord.TextChannel):
        async with aiosqlite.connect(VANITY_DB) as db:
            await db.execute(
                "INSERT OR REPLACE INTO vanity_roles (guild_id, vanity, role_id, log_channel_id) VALUES (?, ?, ?, ?)",
                (ctx.guild.id, json.dumps([vanity]), role.id, log_channel.id)
            )
            await db.commit()
        embed = discord.Embed(title="✅ Setup Complete", color=0x57F287)
        embed.description = (
            f"> **Vanity**: `{vanity}`\n"
            f"> **Role**: {role.mention}\n"
            f"> **Logs**: {log_channel.mention}\n\n"
            f"> Use `{ctx.prefix}vanityroles add` to add more vanity strings."
        )
        await ctx.reply(embed=embed)

    @vanityroles.command(name="add")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def vanity_add(self, ctx, *vanities: str):
        if not vanities:
            embed = _make_embed(
                f"> Provide at least one vanity string.\n> Example: `{ctx.prefix}vanityroles add .gg/myserver`",
                0xFF4444, "❌ No Vanities Provided"
            )
            return await ctx.reply(embed=embed)

        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(f"> Run `{ctx.prefix}vanityroles setup` first.", 0xFF4444, "❌ Not Setup")
            return await ctx.reply(embed=embed)

        existing  = config["vanities"]
        new_list  = list(existing)
        added     = []
        duplicate = []

        for v in vanities:
            v = v.strip()
            if not v: continue
            if v.lower() in [x.lower() for x in new_list]:
                duplicate.append(v)
            else:
                new_list.append(v)
                added.append(v)

        await _set_vanities(ctx.guild.id, new_list)

        embed = discord.Embed(title="✅ Vanity List Updated", color=0x57F287)
        if added:
            embed.add_field(name=f"Added ({len(added)})", value="\n".join(f"`{v}`" for v in added), inline=False)
        if duplicate:
            embed.add_field(name=f"Already existed ({len(duplicate)})", value="\n".join(f"`{v}`" for v in duplicate), inline=False)
        embed.set_footer(text=f"Total vanities: {len(new_list)}")
        await ctx.reply(embed=embed)

    @vanityroles.command(name="remove")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def vanity_remove(self, ctx, *vanities: str):
        if not vanities:
            embed = _make_embed("> Provide at least one vanity string to remove.", 0xFF4444, "❌ No Vanities Provided")
            return await ctx.reply(embed=embed)

        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(f"> Run `{ctx.prefix}vanityroles setup` first.", 0xFF4444, "❌ Not Setup")
            return await ctx.reply(embed=embed)

        existing    = config["vanities"]
        lower_input = [v.strip().lower() for v in vanities if v.strip()]
        removed     = [v for v in existing if v.lower() in lower_input]
        not_found   = [v for v in vanities if v.strip().lower() not in [x.lower() for x in existing]]
        new_list    = [v for v in existing if v.lower() not in lower_input]

        if not new_list:
            embed = _make_embed(
                "> You must keep at least one vanity string.\n> Use `vanityroles reset` to disable the system entirely.",
                0xFF4444, "❌ Cannot Remove All"
            )
            return await ctx.reply(embed=embed)

        await _set_vanities(ctx.guild.id, new_list)

        embed = discord.Embed(title="✅ Vanity List Updated", color=0x57F287)
        if removed:
            embed.add_field(name=f"Removed ({len(removed)})", value="\n".join(f"`{v}`" for v in removed), inline=False)
        if not_found:
            embed.add_field(name=f"Not found ({len(not_found)})", value="\n".join(f"`{v}`" for v in not_found), inline=False)
        embed.add_field(
            name=f"Remaining ({len(new_list)})",
            value="\n".join(f"`{v}`" for v in new_list),
            inline=False,
        )
        await ctx.reply(embed=embed)

    @vanityroles.command(name="list")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def vanity_list(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(f"> Run `{ctx.prefix}vanityroles setup` first.", 0xFF4444, "❌ Not Setup")
            return await ctx.reply(embed=embed)

        vanities = config["vanities"]
        embed = discord.Embed(
            title=f"📋 Vanity Strings — {ctx.guild.name}",
            description="\n".join(f"> **{i+1}.** `{v}`" for i, v in enumerate(vanities)),
            color=0x5865F2,
        )
        embed.set_footer(text=f"Total: {len(vanities)} — A member needs any one of these in their status to get the role.")
        await ctx.reply(embed=embed)

    @vanityroles.command(name="config", aliases=["settings"])
    @commands.has_permissions(administrator=True)
    async def config(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed("> Vanity roles are not configured for this server.", 0xFAA81A, "⚠️ Not Setup")
            return await ctx.reply(embed=embed)

        vanities         = config["vanities"]
        has_add_embed    = "Custom ✅" if config.get("embed_add")    else "Default"
        has_remove_embed = "Custom ✅" if config.get("embed_remove") else "Default"

        embed = discord.Embed(title=f"Vanity Config — {ctx.guild.name}", color=0x1A1818)
        embed.add_field(name="Role",               value=f"<@&{config['role_id']}>",        inline=True)
        embed.add_field(name="Log Channel",        value=f"<#{config['log_channel_id']}>",  inline=True)
        embed.add_field(name="Role Added Embed",   value=has_add_embed,                     inline=True)
        embed.add_field(name="Role Removed Embed", value=has_remove_embed,                  inline=True)
        embed.add_field(
            name=f"Vanity Strings ({len(vanities)})",
            value="\n".join(f"`{v}`" for v in vanities),
            inline=False,
        )
        await ctx.reply(embed=embed)

    @vanityroles.command(name="channel")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def vanity_channel(self, ctx, channel: discord.TextChannel):
        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(f"> Run `{ctx.prefix}vanityroles setup` first.", 0xFF4444, "❌ Not Setup")
            return await ctx.reply(embed=embed)

        await _save_log_channel(ctx.guild.id, channel.id)
        embed = _make_embed(f"> Vanity role logs will now be sent to {channel.mention}.", 0x57F287, "✅ Log Channel Updated")
        await ctx.reply(embed=embed)

    @vanity_channel.error
    async def vanity_channel_error(self, ctx, error):
        if isinstance(error, commands.MissingRequiredArgument):
            embed = _make_embed(
                f"> Please provide a channel mention or ID.\n> Usage: `{ctx.prefix}vanityroles channel <#channel>`",
                0xFF4444, "❌ Missing Channel"
            )
            return await ctx.reply(embed=embed)
        if isinstance(error, commands.ChannelNotFound):
            embed = _make_embed("> Could not find that channel. Make sure the bot can see it.", 0xFF4444, "❌ Channel Not Found")
            return await ctx.reply(embed=embed)

    @vanityroles.command(name="reset")
    @commands.has_permissions(administrator=True)
    async def reset(self, ctx):
        async with aiosqlite.connect(VANITY_DB) as db:
            await db.execute("DELETE FROM vanity_roles WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()
        embed = _make_embed("> Vanity role configuration has been removed.", 0x57F287, "🔄 Reset Successful")
        await ctx.reply(embed=embed)

    @vanityroles.command(name="edit")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    async def edit(self, ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(
                f"> Run `{ctx.prefix}vanityroles setup <vanity> <role> <channel>` first.",
                0xFAA81A, "⚠️ Not Setup"
            )
            return await ctx.reply(embed=embed)
        picker = VanityEditPickerView(ctx.guild.id, ctx.author.id, ctx.guild, config, ctx)
        await ctx.send(embed=picker._build_picker_embed(), view=picker)

    @vanityroles.command(name="test")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    async def test(self, ctx, event: str = "add"):
        if event not in ("add", "remove"):
            embed = _make_embed("> Use `add` or `remove`.", 0xFAA81A, "⚠️ Invalid Event")
            return await ctx.reply(embed=embed)

        config = await _get_config(ctx.guild.id)
        if not config:
            embed = _make_embed(f"> Run `{ctx.prefix}vanityroles setup` first.", 0xFAA81A, "⚠️ Not Setup")
            return await ctx.reply(embed=embed)

        role        = ctx.guild.get_role(config["role_id"])
        log_channel = ctx.guild.get_channel(config["log_channel_id"])
        if not log_channel:
            embed = _make_embed("> The configured log channel no longer exists.", 0xFAA81A, "⚠️ No Log Channel")
            return await ctx.reply(embed=embed)

        vanity_str = config["vanities"][0] if config["vanities"] else ".gg/example"
        ph    = _make_ph(member=ctx.author, guild=ctx.guild, role=role, vanity=vanity_str)
        ed    = config["embed_add"] if event == "add" else config["embed_remove"]
        embed, content = _build_embed(ed, ph)
        await log_channel.send(content=content, embed=embed)
        confirm = _make_embed(f"> Preview sent to {log_channel.mention}.", 0x57F287, "✅ Test Sent")
        await ctx.reply(embed=confirm)


async def setup(bot):
    await bot.add_cog(VanityRoles(bot))