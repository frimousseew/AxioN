import discord
from discord.ext import commands
import aiosqlite
import asyncio
import re
import json
from utils.Tools import *

DB_PATH = "db/leave.db"

BRAND_COLOR = 0x1A1818
OK_COLOR    = 0x57F287
ERR_COLOR   = 0xFF4444
WARN_COLOR  = 0xFEE75C

PLACEHOLDER_DOCS = (
    "**Available Placeholders**\n\n"
    "`{user}` — Mentions the user\n"
    "`{user_name}` — Username\n"
    "`{user_id}` — User ID\n"
    "`{user_nick}` — Server nickname\n"
    "`{user_avatar}` — Avatar URL\n"
    "`{user_joindate}` — Join date\n"
    "`{user_createdate}` — Account creation date\n"
    "`{server_name}` — Server name\n"
    "`{server_id}` — Server ID\n"
    "`{server_membercount}` — Member count\n"
    "`{server_icon}` — Server icon URL\n\n"
    "*Use these in any text or embed field of your leave message.*"
)

# ── Placeholder helpers ────────────────────────────────────────────────────────

def _make_ph(member=None, guild=None, example=False):
    if example:
        return {
            "user":               "@LeavingMember",
            "user_avatar":        "https://cdn.discordapp.com/embed/avatars/0.png",
            "user_name":          "LeavingMember",
            "user_id":            "123456789",
            "user_nick":          "LeavingMember",
            "user_joindate":      "Mon, Jan 01, 2024",
            "user_createdate":    "Mon, Jan 01, 2020",
            "server_name":        guild.name if guild else "Your Server",
            "server_id":          str(guild.id) if guild else "000000000",
            "server_membercount": str(guild.member_count) if guild else "100",
            "server_icon": (
                guild.icon.url if guild and guild.icon
                else "https://cdn.discordapp.com/embed/avatars/0.png"
            ),
        }
    return {
        "user":               member.mention,
        "user_avatar":        member.display_avatar.url,
        "user_name":          member.name,
        "user_id":            str(member.id),
        "user_nick":          member.display_name,
        "user_joindate": (
            member.joined_at.strftime("%a, %b %d, %Y") if member.joined_at else "N/A"
        ),
        "user_createdate":    member.created_at.strftime("%a, %b %d, %Y"),
        "server_name":        member.guild.name,
        "server_id":          str(member.guild.id),
        "server_membercount": str(member.guild.member_count),
        "server_icon": (
            member.guild.icon.url if member.guild.icon
            else "https://cdn.discordapp.com/embed/avatars/0.png"
        ),
    }


def _safe_fmt(text: str, ph: dict) -> str:
    if not text:
        return ""
    pl = {k.lower(): str(v) for k, v in ph.items()}
    return re.sub(
        r"\{(\w+)\}",
        lambda m: pl.get(m.group(1).lower(), f"{{{m.group(1)}}}"),
        text,
    )


# ── Embed helpers ──────────────────────────────────────────────────────────────

def _ok_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=OK_COLOR)

def _err_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=ERR_COLOR)

def _info_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=BRAND_COLOR)

def _warn_embed(title: str, description: str) -> discord.Embed:
    return discord.Embed(title=title, description=description, color=WARN_COLOR)


# ── Leave message builder ──────────────────────────────────────────────────────

def _build_leave_message(
    leave_type: str,
    leave_message,
    embed_data,
    ph: dict,
) -> tuple[str | None, discord.Embed | None]:
    if leave_type == "simple":
        msg = _safe_fmt(leave_message, ph) if leave_message else None
        return (msg, None)

    if leave_type == "embed" and embed_data:
        ed        = embed_data
        color_val = ed.get("color") or BRAND_COLOR

        emb = discord.Embed(color=color_val)

        if ed.get("title"):
            emb.title = _safe_fmt(ed["title"], ph)
        if ed.get("description"):
            emb.description = _safe_fmt(ed["description"], ph)
        if ed.get("author_name"):
            icon = _safe_fmt(ed.get("author_icon") or "", ph).strip()
            emb.set_author(
                name=_safe_fmt(ed["author_name"], ph),
                icon_url=icon if icon.startswith("http") else discord.Embed.Empty,
            )
        if ed.get("footer_text"):
            icon = _safe_fmt(ed.get("footer_icon") or "", ph).strip()
            emb.set_footer(
                text=_safe_fmt(ed["footer_text"], ph),
                icon_url=icon if icon.startswith("http") else discord.Embed.Empty,
            )
        if ed.get("thumbnail"):
            th = _safe_fmt(ed["thumbnail"], ph).strip()
            if th.startswith("http"):
                emb.set_thumbnail(url=th)
        if ed.get("image"):
            img = _safe_fmt(ed["image"], ph).strip()
            if img.startswith("http"):
                emb.set_image(url=img)

        plain = _safe_fmt(ed.get("message") or "", ph).strip() or None
        return (plain, emb)

    return ("Goodbye!", None)


async def _send_leave(channel, content, emb, auto_del):
    kwargs = {}
    if content: kwargs["content"] = content
    if emb:     kwargs["embed"]   = emb
    if not kwargs:
        return
    sent = await channel.send(**kwargs)
    if sent and auto_del and auto_del > 0:
        await asyncio.sleep(auto_del)
        try:
            await sent.delete()
        except Exception:
            pass


# ── Simple message setup view ──────────────────────────────────────────────────

class LeaverSimpleView(discord.ui.View):
    def __init__(self, guild_id, author_id, guild, msg_content: list):
        super().__init__(timeout=600)
        self.guild_id    = guild_id
        self.author_id   = author_id
        self.guild       = guild
        self.msg_content = msg_content
        self.msg_ref     = [None]

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                embed=_err_embed("Unauthorized", "This menu doesn't belong to you."),
                ephemeral=True,
            )
            return False
        return True

    def _build_embed(self) -> discord.Embed:
        raw     = self.msg_content[0] if self.msg_content else None
        ph      = _make_ph(guild=self.guild, example=True)
        preview = _safe_fmt(raw, ph) if raw else "*(no message set — click Edit to enter one)*"
        emb     = discord.Embed(title="💬 Simple Leave Setup", color=BRAND_COLOR)
        emb.add_field(
            name="Raw message (sent as plain text)",
            value=f"```\n{(raw or '(empty)')[:500]}\n```",
            inline=False,
        )
        emb.add_field(name="Preview", value=preview[:1024], inline=False)
        return emb

    @discord.ui.button(label="Edit", style=discord.ButtonStyle.primary)
    async def edit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction): return
        vr = self
        class EditModal(discord.ui.Modal, title="Set Leave Message"):
            msg_inp = discord.ui.TextInput(
                label="Leave message (plain text)",
                style=discord.TextStyle.paragraph,
                max_length=2000,
            )
            def __init__(self_m):
                super().__init__()
                if vr.msg_content: self_m.msg_inp.default = vr.msg_content[0]
            async def on_submit(self_m, ia: discord.Interaction):
                vr.msg_content.clear()
                vr.msg_content.append(self_m.msg_inp.value)
                await ia.response.defer()
                if vr.msg_ref[0]:
                    await vr.msg_ref[0].edit(embed=vr._build_embed(), view=vr)
        await interaction.response.send_modal(EditModal())

    @discord.ui.button(label="Variables", style=discord.ButtonStyle.secondary)
    async def vars_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction): return
        await interaction.response.send_message(
            embed=discord.Embed(title="📌 Placeholders", description=PLACEHOLDER_DOCS, color=0x5865F2),
            ephemeral=True,
        )

    @discord.ui.button(label="Submit", style=discord.ButtonStyle.success)
    async def submit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction): return
        if not self.msg_content:
            return await interaction.response.send_message(
                embed=_err_embed("Nothing to Save", "Click **Edit** to enter a message first."),
                ephemeral=True,
            )
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT guild_id FROM leave_config WHERE guild_id = ?", (self.guild_id,)) as cur:
                exists = await cur.fetchone()
            if exists:
                await db.execute(
                    "UPDATE leave_config SET leave_type='simple', leave_message=?, embed_data=NULL WHERE guild_id=?",
                    (self.msg_content[0], self.guild_id),
                )
            else:
                await db.execute(
                    "INSERT INTO leave_config (guild_id, leave_type, leave_message) VALUES (?, 'simple', ?)",
                    (self.guild_id, self.msg_content[0]),
                )
            await db.commit()
        if self.msg_ref[0]:
            try:
                await self.msg_ref[0].edit(
                    embed=_ok_embed("✅ Saved!", "Simple leave message configured successfully."),
                    view=None,
                )
            except Exception: pass
        await interaction.response.defer()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction): return
        if self.msg_ref[0]:
            try: await self.msg_ref[0].delete()
            except Exception: pass
        await interaction.response.defer()


# ── Embed builder modals ───────────────────────────────────────────────────────

class LTitleModal(discord.ui.Modal, title="Set Title"):
    inp = discord.ui.TextInput(label="Title (supports {user} etc.)", max_length=256, required=False)
    def __init__(self, vr): super().__init__(); self.vr = vr; self.inp.default = vr.ed.get("title") or None
    async def on_submit(self, i):
        self.vr.ed["title"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class LDescModal(discord.ui.Modal, title="Set Description"):
    inp = discord.ui.TextInput(label="Description", style=discord.TextStyle.paragraph, max_length=4000, required=False)
    def __init__(self, vr): super().__init__(); self.vr = vr; self.inp.default = vr.ed.get("description") or None
    async def on_submit(self, i):
        self.vr.ed["description"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class LMsgModal(discord.ui.Modal, title="Set Content (above embed)"):
    inp = discord.ui.TextInput(
        label="Plain text shown above the embed",
        placeholder="e.g. Goodbye {user}!",
        style=discord.TextStyle.paragraph, max_length=2000, required=False
    )
    def __init__(self, vr): super().__init__(); self.vr = vr; self.inp.default = vr.ed.get("message") or None
    async def on_submit(self, i):
        self.vr.ed["message"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class LColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#2F3136", max_length=7)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("color"): self.color.default = f"#{vr.ed['color']:06X}"
    async def on_submit(self, i):
        try:
            self.vr.ed["color"] = int(self.color.value.strip("#"), 16)
        except ValueError:
            return await i.response.send_message(
                embed=_err_embed("Invalid Color", "Use hex like `#FF0000`."), ephemeral=True)
        await i.response.defer()
        await self.vr._sync()

class LAuthorModal(discord.ui.Modal, title="Set Author"):
    name = discord.ui.TextInput(label="Author Name", max_length=256, required=False)
    icon = discord.ui.TextInput(label="Author Icon URL", placeholder="https:// or {user_avatar}", required=False)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        self.name.default = vr.ed.get("author_name") or None
        self.icon.default = vr.ed.get("author_icon") or None
    async def on_submit(self, i):
        ic = self.icon.value.strip()
        if ic and not (ic.startswith("http") or "{" in ic):
            return await i.response.send_message(
                embed=_err_embed("Invalid Icon", "Use a URL or `{user_avatar}` / `{server_icon}`."), ephemeral=True)
        self.vr.ed["author_name"] = self.name.value or None
        self.vr.ed["author_icon"] = ic or None
        await i.response.defer(); await self.vr._sync()

class LFooterModal(discord.ui.Modal, title="Set Footer"):
    text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    icon = discord.ui.TextInput(label="Footer Icon URL", placeholder="https:// or {server_icon}", required=False)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        self.text.default = vr.ed.get("footer_text") or None
        self.icon.default = vr.ed.get("footer_icon") or None
    async def on_submit(self, i):
        ic = self.icon.value.strip()
        if ic and not (ic.startswith("http") or "{" in ic):
            return await i.response.send_message(
                embed=_err_embed("Invalid Icon", "Use a URL or `{server_icon}` / `{user_avatar}`."), ephemeral=True)
        self.vr.ed["footer_text"] = self.text.value or None
        self.vr.ed["footer_icon"] = ic or None
        await i.response.defer(); await self.vr._sync()

class LImagesModal(discord.ui.Modal, title="Set Images"):
    thumb = discord.ui.TextInput(label="Thumbnail URL", placeholder="https:// or {user_avatar}", required=False)
    img   = discord.ui.TextInput(label="Banner Image URL", placeholder="https://...", required=False)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        self.thumb.default = vr.ed.get("thumbnail") or None
        self.img.default   = vr.ed.get("image") or None
    async def on_submit(self, i):
        th  = self.thumb.value.strip()
        img = self.img.value.strip()
        if th  and not (th.startswith("http")  or "{" in th):
            return await i.response.send_message(
                embed=_err_embed("Invalid Thumbnail", "Use a URL or `{user_avatar}`."), ephemeral=True)
        if img and not img.startswith("http"):
            return await i.response.send_message(
                embed=_err_embed("Invalid Image", "Must be a valid `https://` URL."), ephemeral=True)
        self.vr.ed["thumbnail"] = th  or None
        self.vr.ed["image"]     = img or None
        await i.response.defer(); await self.vr._sync()


# ── Embed builder view ─────────────────────────────────────────────────────────

class LeaverEmbedBuilderView(discord.ui.View):
    def __init__(self, guild_id, author_id, guild, embed_data=None):
        super().__init__(timeout=600)
        self.guild_id  = guild_id
        self.author_id = author_id
        self.guild     = guild
        self.ed        = embed_data or {
            "message": None, "title": None, "description": None,
            "color": None, "footer_text": None, "footer_icon": None,
            "author_name": None, "author_icon": None,
            "thumbnail": None, "image": None,
        }
        self.msg_ref = [None]
        self._rebuild_buttons()

    def _rebuild_buttons(self):
        self.clear_items()
        S = discord.ButtonStyle.secondary
        G = discord.ButtonStyle.success
        D = discord.ButtonStyle.danger

        btns = [
            ("Content",     S, self._cb_content),
            ("Title",       S, self._cb_title),
            ("Description", S, self._cb_desc),
            ("Color",       S, self._cb_color),
            ("Author",      S, self._cb_author),
            ("Footer",      S, self._cb_footer),
            ("Images",      S, self._cb_images),
            ("Variables",   S, self._cb_vars),
            ("Submit",      G, self._cb_submit),
            ("Cancel",      D, self._cb_cancel),
        ]
        for label, style, cb in btns:
            btn = discord.ui.Button(label=label, style=style)
            btn.callback = cb
            self.add_item(btn)

    def _build_embed(self) -> discord.Embed:
        ed        = self.ed
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"
        ph        = _make_ph(guild=self.guild, example=True)

        emb = discord.Embed(title="🎨 Leave Embed Builder", color=BRAND_COLOR)
        emb.add_field(name="Content (above embed)", value=f"`{(ed.get('message') or 'Not set')[:200]}`", inline=False)
        emb.add_field(name="Title",       value=ed.get("title")       or "Not set", inline=True)
        emb.add_field(name="Color",       value=color_str,                          inline=True)
        emb.add_field(name="Author",      value=ed.get("author_name") or "Not set", inline=True)
        emb.add_field(name="Footer",      value=ed.get("footer_text") or "Not set", inline=True)
        emb.add_field(name="Thumbnail",   value="✅ Set" if ed.get("thumbnail") else "Not set", inline=True)
        emb.add_field(name="Image",       value="✅ Set" if ed.get("image")     else "Not set", inline=True)

        emb.add_field(
            name="Live Preview",
            value=(
                (f"**{_safe_fmt(ed['author_name'], ph)}**\n"   if ed.get("author_name")  else "") +
                (f"**{_safe_fmt(ed['title'], ph)}**\n"         if ed.get("title")        else "") +
                (_safe_fmt(ed["description"], ph)[:300] + "\n" if ed.get("description") else "") +
                (f"-# {_safe_fmt(ed['footer_text'], ph)}\n"   if ed.get("footer_text")  else "") or
                "*(nothing set yet)*"
            ),
            inline=False,
        )
        return emb

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                embed=_err_embed("Unauthorized", "This menu doesn't belong to you."),
                ephemeral=True,
            )
            return False
        return True

    async def _sync(self):
        self._rebuild_buttons()
        if not self.msg_ref[0]: return
        try:
            await self.msg_ref[0].edit(embed=self._build_embed(), view=self)
        except Exception as exc:
            print(f"[LeaverEmbedBuilderView._sync] {exc}")

    async def _cb_content(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LMsgModal(self))
    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LTitleModal(self))
    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LDescModal(self))
    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LColorModal(self))
    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LAuthorModal(self))
    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LFooterModal(self))
    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(LImagesModal(self))
    async def _cb_vars(self, i):
        if not await self._guard(i): return
        await i.response.send_message(
            embed=discord.Embed(title="📌 Placeholders", description=PLACEHOLDER_DOCS, color=0x5865F2),
            ephemeral=True,
        )
    async def _cb_submit(self, i):
        if not await self._guard(i): return
        if not any(self.ed.get(k) for k in ("title", "description", "message")):
            return await i.response.send_message(
                embed=_err_embed("Incomplete", "Set at least a **title**, **description**, or **content** before saving."),
                ephemeral=True,
            )
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT guild_id FROM leave_config WHERE guild_id = ?", (self.guild_id,)) as cur:
                exists = await cur.fetchone()
            if exists:
                await db.execute(
                    "UPDATE leave_config SET leave_type='embed', leave_message='', embed_data=? WHERE guild_id=?",
                    (json.dumps(self.ed), self.guild_id),
                )
            else:
                await db.execute(
                    "INSERT INTO leave_config (guild_id, leave_type, leave_message, embed_data) VALUES (?, 'embed', '', ?)",
                    (self.guild_id, json.dumps(self.ed)),
                )
            await db.commit()
        if self.msg_ref[0]:
            try:
                await self.msg_ref[0].edit(
                    embed=_ok_embed("✅ Saved!", "Leave embed configured successfully."),
                    view=None,
                )
            except Exception: pass
        await i.response.defer()
    async def _cb_cancel(self, i):
        if not await self._guard(i): return
        if self.msg_ref[0]:
            try: await self.msg_ref[0].delete()
            except Exception: pass
        await i.response.defer()


# ── Channel select view ────────────────────────────────────────────────────────

class LeaveChannelSelectView(discord.ui.View):
    def __init__(self, guild_id, author_id):
        super().__init__(timeout=120)
        self.guild_id  = guild_id
        self.author_id = author_id

    @discord.ui.select(
        cls=discord.ui.ChannelSelect,
        placeholder="Select the leave channel…",
        channel_types=[discord.ChannelType.text],
        min_values=1, max_values=1,
    )
    async def channel_sel(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        if interaction.user.id != self.author_id:
            return await interaction.response.send_message(
                embed=_err_embed("Unauthorized", "This menu doesn't belong to you."),
                ephemeral=True,
            )
        ch_id = select.values[0].id
        ch    = interaction.guild.get_channel(ch_id)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE leave_config SET channel_id = ? WHERE guild_id = ?",
                (ch_id, self.guild_id),
            )
            await db.commit()
        await interaction.response.edit_message(
            embed=_ok_embed("✅ Channel Set", f"Leave messages will be sent to {ch.mention if ch else f'<#{ch_id}>'}."),
            view=None,
        )


# ── Cog ────────────────────────────────────────────────────────────────────────

class Leaver(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self._create_tables())

    async def _create_tables(self):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS leave_config (
                    guild_id             INTEGER PRIMARY KEY,
                    leave_type           TEXT,
                    leave_message        TEXT,
                    channel_id           INTEGER,
                    embed_data           TEXT,
                    auto_delete_duration INTEGER
                )
            """)
            await db.commit()

    # ── on_member_remove ───────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        await self._handle_leave(member)

    async def _handle_leave(self, member: discord.Member):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT leave_type, leave_message, channel_id, embed_data, auto_delete_duration "
                "FROM leave_config WHERE guild_id = ?",
                (member.guild.id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return

        leave_type, leave_message, channel_id, embed_data_raw, auto_del = row
        channel = self.bot.get_channel(channel_id)
        if not channel:
            return

        ph         = _make_ph(member=member, guild=member.guild)
        embed_data = None
        if embed_data_raw:
            try: embed_data = json.loads(embed_data_raw)
            except Exception: pass

        content, emb = _build_leave_message(leave_type, leave_message, embed_data, ph)
        try:
            await _send_leave(channel, content, emb, auto_del)
        except Exception as exc:
            print(f"[Leaver.on_member_remove] {exc}")

    # ── Commands ───────────────────────────────────────────────────────────────

    @commands.group(invoke_without_command=True, name="leave", help="Leave message commands.")
    @blacklist_check()
    @ignore_check()
    async def leave(self, ctx: commands.Context):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    # leave setup
    @leave.command(name="setup", help="Configure the leave message.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_setup(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT 1 FROM leave_config WHERE guild_id = ?", (ctx.guild.id,)) as c:
                if await c.fetchone():
                    return await ctx.send(embed=_warn_embed(
                        "⚠️ Already Configured",
                        f"A leave message is already set for **{ctx.guild.name}**.\n"
                        f"Use `{ctx.prefix}leave reset` to remove it and reconfigure.",
                    ))

        msg_holder = [None]

        class TypePickerView(discord.ui.View):
            def __init__(self_v):
                super().__init__(timeout=120)

            @discord.ui.button(label="Simple Text", style=discord.ButtonStyle.success)
            async def simple(self_v, interaction: discord.Interaction, button):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                await interaction.response.defer()
                if msg_holder[0]:
                    try: await msg_holder[0].delete()
                    except Exception: pass
                sv   = LeaverSimpleView(ctx.guild.id, ctx.author.id, ctx.guild, [])
                sent = await ctx.send(embed=sv._build_embed(), view=sv)
                sv.msg_ref[0] = sent

            @discord.ui.button(label="Embed", style=discord.ButtonStyle.primary)
            async def embed_type(self_v, interaction: discord.Interaction, button):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                await interaction.response.defer()
                if msg_holder[0]:
                    try: await msg_holder[0].delete()
                    except Exception: pass
                bv   = LeaverEmbedBuilderView(ctx.guild.id, ctx.author.id, ctx.guild)
                sent = await ctx.send(embed=bv._build_embed(), view=bv)
                bv.msg_ref[0] = sent

            @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
            async def cancel(self_v, interaction: discord.Interaction, button):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                if msg_holder[0]:
                    try: await msg_holder[0].delete()
                    except Exception: pass
                await interaction.response.defer()

        picker_emb = discord.Embed(
            title="👋 Leave Message Setup",
            description=(
                "Choose the type of leave message:\n\n"
                "**Simple Text** — A plain message with placeholders like `{user}` and `{server_name}`.\n"
                "**Embed** — A rich embed with title, description, thumbnail, and images."
            ),
            color=BRAND_COLOR,
        )
        msg_holder[0] = await ctx.send(embed=picker_emb, view=TypePickerView())

    # leave reset
    @leave.command(name="reset", aliases=["disable"], help="Remove the current leave configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_reset(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT 1 FROM leave_config WHERE guild_id = ?", (ctx.guild.id,)) as c:
                if not await c.fetchone():
                    return await ctx.send(embed=_err_embed(
                        "Not Configured",
                        f"No leave message set.\nUse `{ctx.prefix}leave setup` first.",
                    ))

        class ConfirmView(discord.ui.View):
            def __init__(self_v): super().__init__(timeout=60)

            @discord.ui.button(label="Confirm Reset", style=discord.ButtonStyle.danger)
            async def yes(self_v, interaction: discord.Interaction, button):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("DELETE FROM leave_config WHERE guild_id = ?", (ctx.guild.id,))
                    await db.commit()
                await interaction.response.edit_message(
                    embed=_ok_embed("✅ Reset", "Leave configuration has been removed."), view=None)

            @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
            async def no(self_v, interaction: discord.Interaction, button):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                await interaction.response.edit_message(
                    embed=_info_embed("Cancelled", "No changes were made."), view=None)

        await ctx.send(embed=_warn_embed(
            "⚠️ Are you sure?",
            "This will permanently remove all leave settings for this server.",
        ), view=ConfirmView())

    # leave channel
    @leave.command(name="channel", help="Set the channel for leave messages.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_channel(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT channel_id FROM leave_config WHERE guild_id = ?", (ctx.guild.id,)) as cur:
                row = await cur.fetchone()
        if not row:
            return await ctx.send(embed=_err_embed(
                "Not Configured",
                f"No leave message set. Use `{ctx.prefix}leave setup` first.",
            ))

        current_ch = ctx.guild.get_channel(row[0]) if row[0] else None

        if current_ch:
            class ChangeView(discord.ui.View):
                def __init__(self_v): super().__init__(timeout=60)

                @discord.ui.button(label="Change Channel", style=discord.ButtonStyle.primary)
                async def change(self_v, interaction: discord.Interaction, button):
                    if interaction.user.id != ctx.author.id:
                        return await interaction.response.send_message(
                            embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                    sel_view = LeaveChannelSelectView(ctx.guild.id, ctx.author.id)
                    await interaction.response.edit_message(
                        embed=_info_embed("📢 Select Leave Channel",
                                          "Pick the channel where leave messages will be sent."),
                        view=sel_view,
                    )

                @discord.ui.button(label="Keep Current", style=discord.ButtonStyle.secondary)
                async def keep(self_v, interaction: discord.Interaction, button):
                    if interaction.user.id != ctx.author.id:
                        return await interaction.response.send_message(
                            embed=_err_embed("Unauthorized", "Not for you."), ephemeral=True)
                    await interaction.response.edit_message(
                        embed=_ok_embed("No Changes", f"Leave channel remains {current_ch.mention}."),
                        view=None,
                    )

            return await ctx.send(embed=_info_embed(
                "📢 Leave Channel",
                f"**Current channel:** {current_ch.mention}\n\nDo you want to change it?",
            ), view=ChangeView())

        sel_view = LeaveChannelSelectView(ctx.guild.id, ctx.author.id)
        await ctx.send(
            embed=_info_embed("📢 Select Leave Channel",
                              "Pick the channel where leave messages will be sent."),
            view=sel_view,
        )

    # leave test
    @leave.command(name="test", help="Send a test leave message.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_test(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT leave_type, leave_message, channel_id, embed_data "
                "FROM leave_config WHERE guild_id = ?",
                (ctx.guild.id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return await ctx.send(embed=_err_embed(
                "Not Configured", f"Use `{ctx.prefix}leave setup` first."))

        leave_type, leave_message, channel_id, embed_data_raw = row
        leave_channel = self.bot.get_channel(channel_id)
        if not leave_channel:
            return await ctx.send(embed=_err_embed(
                "No Channel", f"Use `{ctx.prefix}leave channel` to set one."))

        ph         = _make_ph(member=ctx.author, guild=ctx.guild)
        embed_data = None
        if embed_data_raw:
            try: embed_data = json.loads(embed_data_raw)
            except Exception: pass

        content, emb = _build_leave_message(leave_type, leave_message, embed_data, ph)
        try:
            await _send_leave(leave_channel, content, emb, None)
        except Exception as exc:
            print(f"[leave_test] {exc}")

        await ctx.send(embed=_ok_embed(
            "✅ Test Sent", f"Preview sent to {leave_channel.mention}."))

    # leave config
    @leave.command(name="config", help="Show current leave configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_config(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT guild_id, leave_type, leave_message, channel_id, "
                "embed_data, auto_delete_duration "
                "FROM leave_config WHERE guild_id = ?",
                (ctx.guild.id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return await ctx.send(embed=_err_embed(
                "Not Configured", f"Use `{ctx.prefix}leave setup` first."))

        _, ltype, lmsg, ch_id, edata_raw, autodel = row
        ch          = self.bot.get_channel(ch_id) if ch_id else None
        autodel_str = f"`{autodel}s`" if autodel else "`Not set`"

        emb = discord.Embed(
            title=f"⚙️ Leave Config — {ctx.guild.name}",
            color=BRAND_COLOR,
        )
        emb.add_field(name="Type",        value=f"`{ltype.capitalize()}`",          inline=True)
        emb.add_field(name="Channel",     value=ch.mention if ch else "`Not set`",  inline=True)
        emb.add_field(name="Auto-delete", value=autodel_str,                        inline=True)

        if ltype == "simple":
            emb.add_field(name="Message", value=f"```{(lmsg or 'None')[:500]}```", inline=False)
        else:
            try:
                ed = json.loads(edata_raw) if edata_raw else {}
                emb.add_field(name="Title",       value=ed.get("title")       or "Not set",           inline=True)
                emb.add_field(name="Description", value=(ed.get("description") or "Not set")[:200],   inline=False)
                emb.add_field(name="Author",      value=ed.get("author_name") or "Not set",            inline=True)
                emb.add_field(name="Footer",      value=ed.get("footer_text") or "Not set",            inline=True)
                emb.add_field(name="Color",       value=f"#{ed['color']:06X}" if ed.get("color") else "Default", inline=True)
                emb.add_field(name="Thumbnail",   value="✅ Set" if ed.get("thumbnail") else "Not set", inline=True)
                emb.add_field(name="Image",       value="✅ Set" if ed.get("image")     else "Not set", inline=True)
            except Exception:
                emb.add_field(name="Embed Data", value="*(corrupt)*", inline=False)

        await ctx.send(embed=emb)

    # leave autodelete
    @leave.command(name="autodelete", aliases=["autodel"], help="Set auto-delete duration (e.g. 30s, 2m).")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_autodelete(self, ctx: commands.Context, duration: str):
        if duration.endswith("s"):
            try: secs = int(duration[:-1])
            except ValueError:
                return await ctx.send(embed=_err_embed("Invalid", "Example: `30s` or `2m`."))
            if not (3 <= secs <= 300):
                return await ctx.send(embed=_err_embed("Out of Range", "Seconds must be between `3s` and `300s`."))
            auto_delete_duration = secs
        elif duration.endswith("m"):
            try: mins = int(duration[:-1])
            except ValueError:
                return await ctx.send(embed=_err_embed("Invalid", "Example: `30s` or `2m`."))
            if not (1 <= mins <= 5):
                return await ctx.send(embed=_err_embed("Out of Range", "Minutes must be between `1m` and `5m`."))
            auto_delete_duration = mins * 60
        else:
            return await ctx.send(embed=_err_embed(
                "Invalid Format", "Use `s` for seconds or `m` for minutes. Example: `30s`, `2m`."))

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE leave_config SET auto_delete_duration = ? WHERE guild_id = ?",
                (auto_delete_duration, ctx.guild.id),
            )
            await db.commit()
        await ctx.send(embed=_ok_embed(
            "✅ Auto-Delete Set",
            f"Leave messages will be deleted after **{auto_delete_duration} seconds**.",
        ))

    # leave edit
    @leave.command(name="edit", help="Edit the current leave message settings.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def leave_edit(self, ctx: commands.Context):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT leave_type, leave_message, embed_data "
                "FROM leave_config WHERE guild_id = ?",
                (ctx.guild.id,),
            ) as cursor:
                row = await cursor.fetchone()
        if not row:
            return await ctx.send(embed=_err_embed(
                "Not Configured", f"Use `{ctx.prefix}leave setup` first."))

        ltype, lmsg, edata_raw = row

        if ltype == "simple":
            sv   = LeaverSimpleView(ctx.guild.id, ctx.author.id, ctx.guild, [lmsg] if lmsg else [])
            sent = await ctx.send(embed=sv._build_embed(), view=sv)
            sv.msg_ref[0] = sent
        else:
            try: ed = json.loads(edata_raw) if edata_raw else {}
            except Exception: ed = {}
            bv   = LeaverEmbedBuilderView(ctx.guild.id, ctx.author.id, ctx.guild, embed_data=ed)
            sent = await ctx.send(embed=bv._build_embed(), view=bv)
            bv.msg_ref[0] = sent


async def setup(bot):
    await bot.add_cog(Leaver(bot))