from __future__ import annotations
import discord
import asyncio
import logging
import aiosqlite
import json
import re
from discord.ext import commands
from discord import ui
from discord.ui import (
    LayoutView, Container, Section, TextDisplay, Separator, Thumbnail,
    MediaGallery,
)
from utils.Tools import *
from core import Cog, axion, Context

logging.basicConfig(
    level=logging.INFO,
    format="\x1b[38;5;197m[\x1b[0m%(asctime)s\x1b[38;5;197m]\x1b[0m -> \x1b[38;5;197m%(message)s\x1b[0m",
    datefmt="%H:%M:%S",
)

DB_PATH = "db/boost.db"


# ── Shared ZEON-style help embed + button view ────────────────────────────────

class HelpView(discord.ui.View):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.message: discord.Message | None = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="<<", style=discord.ButtonStyle.secondary, disabled=True)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, disabled=True)
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.secondary)
    async def delete_msg(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await interaction.message.delete()

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, disabled=True)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label=">>", style=discord.ButtonStyle.secondary, disabled=True)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except Exception:
            pass


def _help_embed(
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    ctx: commands.Context,
    page: str = "Page 1/1",
) -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(
    ctx: commands.Context,
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    page: str = "Page 1/1",
):
    embed        = _help_embed(title, description, commands_info, ctx, page)
    view         = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── Placeholder docs ──────────────────────────────────────────────────────────

PLACEHOLDER_DOCS = (
    "### 📌 Available Placeholders\n\n"
    "> `{user.mention}` — Mentions the booster\n"
    "> `{user.name}` — Display name · `{user.id}` — User ID\n"
    "> `{user.tag}` — Full tag · `{user.avatar}` — Avatar URL\n"
    "> `{user.created_at}` — Account creation date\n"
    "> `{user.joined_at}` — Server join date\n"
    "> `{user.top_role}` — Booster's top role name\n"
    "> `{user.boosted_at}` — Boost timestamp\n"
    "> `{server.name}` — Server name · `{server.id}` — Server ID\n"
    "> `{server.boost_count}` — Current boost count\n"
    "> `{server.boost_level}` — Boost level (e.g., Level 2)\n"
    "> `{server.member_count}` — Member count\n"
    "> `{server.icon}` — Server icon URL\n\n"
    "-# Use these in any text field of your boost message."
)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _lv(text: str, accent: int = 0x000000) -> LayoutView:
    v = LayoutView(timeout=30)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v

def _safe_fmt(text: str, ph: dict) -> str:
    if not text:
        return ""
    for k, v in ph.items():
        text = text.replace(k, str(v))
    return text

def _make_placeholders(member: discord.Member) -> dict:
    guild = member.guild
    return {
        "{server.name}":         guild.name,
        "{server.id}":           str(guild.id),
        "{server.owner}":        str(guild.owner),
        "{server.icon}":         guild.icon.url if guild.icon else "",
        "{server.boost_count}":  str(guild.premium_subscription_count),
        "{server.boost_level}":  f"Level {guild.premium_tier}",
        "{server.member_count}": str(guild.member_count),
        "{user.name}":           member.display_name,
        "{user.mention}":        member.mention,
        "{user.tag}":            str(member),
        "{user.id}":             str(member.id),
        "{user.avatar}":         member.display_avatar.url,
        "{user.created_at}":     f"<t:{int(member.created_at.timestamp())}:F>",
        "{user.joined_at}":      f"<t:{int(member.joined_at.timestamp())}:F>" if member.joined_at else "Unknown",
        "{user.top_role}":       member.top_role.name if member.top_role else "None",
        "{user.is_booster}":     str(bool(member.premium_since)),
        "{user.is_mobile}":      str(member.is_on_mobile()),
        "{user.boosted_at}":     f"<t:{int(member.premium_since.timestamp())}:F>" if member.premium_since else "Unknown",
    }

def _make_example_placeholders(guild: discord.Guild) -> dict:
    return {
        "{server.name}":         guild.name,
        "{server.id}":           str(guild.id),
        "{server.owner}":        str(guild.owner) if guild.owner else "Owner",
        "{server.icon}":         guild.icon.url if guild.icon else "",
        "{server.boost_count}":  str(guild.premium_subscription_count),
        "{server.boost_level}":  f"Level {guild.premium_tier}",
        "{server.member_count}": str(guild.member_count),
        "{user.name}":           "Booster",
        "{user.mention}":        "@Booster",
        "{user.tag}":            "Booster#0000",
        "{user.id}":             "123456789",
        "{user.avatar}":         "https://cdn.discordapp.com/embed/avatars/0.png",
        "{user.created_at}":     "<t:0:F>",
        "{user.joined_at}":      "<t:0:F>",
        "{user.top_role}":       "Member",
        "{user.is_booster}":     "True",
        "{user.is_mobile}":      "False",
        "{user.boosted_at}":     "<t:0:F>",
    }

def _build_boost_layoutview(config: dict, ph: dict, ping_mention: str = "") -> LayoutView:
    lv        = LayoutView(timeout=None)
    color_val = config.get("color") or 0x000000

    message   = _safe_fmt(config.get("message", ""), ph)
    title     = _safe_fmt(config.get("title", ""), ph)
    desc      = _safe_fmt(config.get("description", ""), ph)
    footer    = _safe_fmt(config.get("footer_text", ""), ph)
    thumbnail = _safe_fmt(config.get("thumbnail", ""), ph)
    image     = _safe_fmt(config.get("image", ""), ph)

    lines = []
    if ping_mention:
        lines.append(ping_mention)
    if title:
        lines.append(f"## {title}")
    if message:
        lines.append(message)
    if desc:
        lines.append(desc)
    if footer:
        lines.append(f"\n-# {footer}")

    main_text = "\n".join(lines) if lines else "_ _"
    items     = []

    if thumbnail and thumbnail.startswith("http"):
        items.append(Section(TextDisplay(main_text), accessory=Thumbnail(media=thumbnail)))
    else:
        items.append(TextDisplay(main_text))

    if image and image.startswith("http"):
        items.append(MediaGallery(discord.ui.MediaGalleryItem(media=image)))

    lv.add_item(Container(*items, accent_color=color_val))
    return lv

def _ed_to_preview_text(config: dict, guild: discord.Guild) -> str:
    ph        = _make_example_placeholders(guild)
    color_str = f"#{config['color']:06X}" if config.get("color") else "Default"
    lines     = ["###  Live Preview\n"]
    if config.get("title"):
        lines.append(f"## {_safe_fmt(config['title'], ph)}")
    if config.get("message"):
        lines.append(_safe_fmt(config["message"], ph)[:300])
    if config.get("description"):
        lines.append(_safe_fmt(config["description"], ph)[:200])
    if config.get("footer_text"):
        lines.append(f"-# {_safe_fmt(config['footer_text'], ph)}")
    lines.append(f"\n> **Color:** `{color_str}`")
    if config.get("thumbnail"):
        lines.append("> **Thumbnail:** set")
    if config.get("image"):
        lines.append("> **Banner Image:** set")
    return "\n".join(lines)

# ── DB helpers ────────────────────────────────────────────────────────────────

async def _get_config(guild_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT config FROM boost_config WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return json.loads(row[0])
            default = _default_config()
            await _save_config(guild_id, default)
            return default

async def _save_config(guild_id: int, config: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO boost_config (guild_id, config) VALUES (?, ?)",
            (guild_id, json.dumps(config)),
        )
        await db.commit()

def _default_config() -> dict:
    return {
        "boost": {
            "channel":     [],
            "message":     "{user.mention} just boosted **{server.name}**! 🎉",
            "title":       "",
            "description": "",
            "footer_text": "",
            "color":       0x000000,
            "thumbnail":   "",
            "image":       "",
            "ping":        False,
            "autodel":     0,
        },
        "boost_roles": {
            "roles": []
        },
    }

# ── Setup Builder Modals ──────────────────────────────────────────────────────

class BoostMessageModal(discord.ui.Modal, title="Set Boost Message"):
    inp = discord.ui.TextInput(
        label="Message (supports {user.mention} etc.)",
        style=discord.TextStyle.paragraph,
        max_length=2000,
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("message"):
            self.inp.default = vr.cfg["message"]
    async def on_submit(self, i):
        self.vr.cfg["message"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class BoostTitleModal(discord.ui.Modal, title="Set Title"):
    inp = discord.ui.TextInput(label="Title", max_length=256, required=False)
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("title"):
            self.inp.default = vr.cfg["title"]
    async def on_submit(self, i):
        self.vr.cfg["title"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class BoostDescModal(discord.ui.Modal, title="Set Description"):
    inp = discord.ui.TextInput(
        label="Description",
        style=discord.TextStyle.paragraph,
        max_length=2000,
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("description"):
            self.inp.default = vr.cfg["description"]
    async def on_submit(self, i):
        self.vr.cfg["description"] = self.inp.value or None
        await i.response.defer()
        await self.vr._sync()

class BoostColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#FF73FA", max_length=7)
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("color"):
            self.color.default = f"#{vr.cfg['color']:06X}"
    async def on_submit(self, i):
        try:
            self.vr.cfg["color"] = int(self.color.value.strip("#"), 16)
            await i.response.defer()
            await self.vr._sync()
        except ValueError:
            await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Color\n\n> Use format like `#FF73FA`.", 0xFF4444),
                ephemeral=True,
            )

class BoostFooterModal(discord.ui.Modal, title="Set Footer"):
    footer_text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("footer_text"):
            self.footer_text.default = vr.cfg["footer_text"]
    async def on_submit(self, i):
        self.vr.cfg["footer_text"] = self.footer_text.value or None
        await i.response.defer()
        await self.vr._sync()

class BoostImagesModal(discord.ui.Modal, title="Set Images"):
    thumbnail = discord.ui.TextInput(
        label="Thumbnail URL or {user.avatar}/{server.icon}",
        placeholder="https://... or {user.avatar}",
        required=False,
    )
    image = discord.ui.TextInput(
        label="Banner Image URL (optional)",
        placeholder="https://...",
        required=False,
    )
    def __init__(self, vr):
        super().__init__()
        self.vr = vr
        if vr.cfg.get("thumbnail"):
            self.thumbnail.default = vr.cfg["thumbnail"]
        if vr.cfg.get("image"):
            self.image.default = vr.cfg["image"]
    async def on_submit(self, i):
        th  = self.thumbnail.value.strip()
        img = self.image.value.strip()
        if th and not (th.startswith("http") or "{" in th):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Thumbnail\n\n> Use a URL or placeholder like `{user.avatar}`.", 0xFF4444),
                ephemeral=True,
            )
        if img and not img.startswith("http"):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Image\n\n> Must be a valid `https://` URL.", 0xFF4444),
                ephemeral=True,
            )
        self.vr.cfg["thumbnail"] = th or None
        self.vr.cfg["image"]     = img or None
        await i.response.defer()
        await self.vr._sync()

# ── Boost Setup Builder View ──────────────────────────────────────────────────

class BoostBuilderView(LayoutView):
    def __init__(self, guild_id: int, author_id: int, guild: discord.Guild, cfg: dict = None):
        super().__init__(timeout=600)
        self.guild_id  = guild_id
        self.author_id = author_id
        self.guild     = guild
        self.cfg       = cfg or {
            "message":     "{user.mention} just boosted **{server.name}**! 🎉",
            "title":       None,
            "description": None,
            "footer_text": None,
            "color":       0x000000,
            "thumbnail":   None,
            "image":       None,
            "ping":        False,
            "autodel":     0,
            "channel":     [],
        }
        self.msg_ref = [None]
        self._build()

    def _btn(self, label, style, cid):
        return discord.ui.Button(label=label, style=style, custom_id=cid)

    def _build(self):
        self.clear_items()

        S = discord.ButtonStyle.secondary
        G = discord.ButtonStyle.success
        D = discord.ButtonStyle.danger
        P = discord.ButtonStyle.primary

        cfg         = self.cfg
        color_str   = f"#{cfg['color']:06X}" if cfg.get("color") else "Default"
        autodel_str = f"{cfg['autodel']}s" if cfg.get('autodel') else "Off"

        status = (
            f"### <:MekoBoost:1575868512097018000> Boost Message Builder\n\n"
            f"> **Message:** {(cfg.get('message') or 'Not set')[:60]}\n"
            f"> **Title:** {cfg.get('title') or 'Not set'}\n"
            f"> **Description:** {(cfg.get('description') or 'Not set')[:60]}\n"
            f"> **Color:** `{color_str}` · **Footer:** {cfg.get('footer_text') or 'Not set'}\n"
            f"> **Thumbnail:** {'<:Lovebite_Tick:1575858735887159316> Set' if cfg.get('thumbnail') else 'Not set (optional)'} · "
            f"**Banner Image:** {'<:Lovebite_Tick:1575858735887159316> Set' if cfg.get('image') else 'Not set (optional)'}\n"
            f"> **Ping:** {'<:Lovebite_Tick:1575858735887159316> On' if cfg.get('ping') else '<:crossout:1575858163004088370> Off'} · "
            f"**Auto-delete:** {autodel_str}"
        )

        preview_text = _ed_to_preview_text(cfg, self.guild)

        r0 = discord.ui.ActionRow(
            self._btn("Message",     S, "bb_message"),
            self._btn("Title",       S, "bb_title"),
            self._btn("Description", S, "bb_desc"),
            self._btn("Color",       S, "bb_color"),
        )
        r1 = discord.ui.ActionRow(
            self._btn("Footer",      S, "bb_footer"),
            self._btn("Images",      S, "bb_images"),
            self._btn("Toggle Ping", P, "bb_ping"),
            self._btn("Variables",   S, "bb_vars"),
        )
        r2 = discord.ui.ActionRow(
            self._btn("Submit",  G, "bb_submit"),
            self._btn("Cancel",  D, "bb_cancel"),
        )

        cbs = {
            "bb_message": self._message_cb,
            "bb_title":   self._title_cb,
            "bb_desc":    self._desc_cb,
            "bb_color":   self._color_cb,
            "bb_footer":  self._footer_cb,
            "bb_images":  self._images_cb,
            "bb_ping":    self._ping_cb,
            "bb_vars":    self._vars_cb,
            "bb_submit":  self._submit_cb,
            "bb_cancel":  self._cancel_cb,
        }
        for row in (r0, r1, r2):
            for item in row.children:
                item.callback = cbs[item.custom_id]

        self.add_item(Container(
            TextDisplay(status),
            Separator(),
            TextDisplay(preview_text),
            Separator(),
            r0, r1,
            Separator(),
            r2,
            accent_color=self.cfg.get("color") or 0x000000,
        ))

    def _rebuild(self):
        self._build()
        return self

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Unauthorized\n\n> This menu doesn't belong to you.", 0xFF4444),
                ephemeral=True,
            )
            return False
        return True

    async def _sync(self):
        self._build()
        if not self.msg_ref[0]:
            return
        try:
            await self.msg_ref[0].edit(view=self)
        except Exception as e:
            print(f"[BoostBuilderView._sync] {e}")

    async def _message_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostMessageModal(self))

    async def _title_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostTitleModal(self))

    async def _desc_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostDescModal(self))

    async def _color_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostColorModal(self))

    async def _footer_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostFooterModal(self))

    async def _images_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(BoostImagesModal(self))

    async def _ping_cb(self, i):
        if not await self._guard(i): return
        self.cfg["ping"] = not self.cfg.get("ping", False)
        await i.response.edit_message(view=self._rebuild())

    async def _vars_cb(self, i):
        if not await self._guard(i): return
        await i.response.send_message(view=_lv(PLACEHOLDER_DOCS, 0x5865F2), ephemeral=True)

    async def _submit_cb(self, i: discord.Interaction):
        if not await self._guard(i): return
        if not any(self.cfg.get(k) for k in ["message", "title", "description"]):
            return await i.response.send_message(
                view=_lv(
                    "### <:crossout:1575858163004088370> Incomplete\n\n"
                    "> Please set at least a **message**, **title**, or **description** before saving.",
                    0xFF4444,
                ),
                ephemeral=True,
            )
        full = await _get_config(i.guild_id)
        full["boost"].update({
            "message":     self.cfg.get("message") or "",
            "title":       self.cfg.get("title") or "",
            "description": self.cfg.get("description") or "",
            "footer_text": self.cfg.get("footer_text") or "",
            "color":       self.cfg.get("color") or 0x000000,
            "thumbnail":   self.cfg.get("thumbnail") or "",
            "image":       self.cfg.get("image") or "",
            "ping":        self.cfg.get("ping", False),
            "autodel":     self.cfg.get("autodel", 0),
        })
        await _save_config(i.guild_id, full)
        if self.msg_ref[0]:
            try:
                done_lv = LayoutView(timeout=30)
                done_lv.add_item(Container(
                    TextDisplay(
                        "### <:Lovebite_Tick:1575858735887159316> Saved!\n\n"
                        "> Boost message configured successfully.\n"
                        "> Use `boost channel add #channel` to set a notification channel."
                    ),
                    accent_color=0x57F287,
                ))
                await self.msg_ref[0].edit(view=done_lv)
            except Exception:
                pass
        await i.response.defer()

    async def _cancel_cb(self, i: discord.Interaction):
        if not await self._guard(i): return
        if self.msg_ref[0]:
            try:
                await self.msg_ref[0].delete()
            except Exception:
                pass
        await i.response.defer()


# ── Cog ───────────────────────────────────────────────────────────────────────

class Booster(Cog):
    def __init__(self, bot):
        self.bot   = bot
        self.color = 0x000000
        self.bot.loop.create_task(self._create_table())

        self.url_pattern = re.compile(
            r'^(?:http|ftp)s?://'
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,6}\.?|[A-Z0-9-]{2,}\.?)|'
            r'localhost|'
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
            r'(?::\d+)?'
            r'(?:/?|[/?]\S+)$',
            re.IGNORECASE,
        )

    def help_custom(self):
        emoji       = "<:MekoBoost:1575868512097018000>"
        label       = "Booster"
        description = "Setup boost messages and roles for server boosters"
        return emoji, label, description

    async def _create_table(self):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS boost_config (
                    guild_id INTEGER PRIMARY KEY,
                    config   TEXT NOT NULL
                )
            """)
            await db.commit()

    def is_authorized(self, ctx) -> bool:
        return (
            ctx.author == ctx.guild.owner
            or ctx.author.guild_permissions.administrator
            or ctx.author.top_role.position >= ctx.guild.me.top_role.position
        )

    async def send_permission_error(self, ctx):
        desc = (
            f"### {ctx.author.name}\n"
            "```diff\n"
            "- You must have Administrator permission.\n"
            "- Your top role should be above my top role.\n"
            "```"
        )
        await ctx.send(view=_lv(desc, 0xFF4444))

    async def _send_boost_message(self, channel: discord.TextChannel, config: dict, member: discord.Member):
        ph           = _make_placeholders(member)
        ping_mention = member.mention if config.get("ping") else ""
        lv           = _build_boost_layoutview(config, ph, ping_mention=ping_mention)
        return await channel.send(view=lv)

    # ── Listener ──────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            data     = await _get_config(after.guild.id)
            cfg      = data["boost"]
            channels = cfg.get("channel", [])
            if not channels:
                return
            for ch_id in channels:
                ch = self.bot.get_channel(int(ch_id))
                if not ch:
                    continue
                try:
                    sent     = await self._send_boost_message(ch, cfg, after)
                    role_ids = data["boost_roles"].get("roles", [])
                    for role_id in role_ids:
                        role = after.guild.get_role(int(role_id))
                        if role:
                            try:
                                await after.add_roles(role, reason="Server booster")
                            except Exception:
                                pass
                    if cfg.get("autodel") and cfg["autodel"] > 0:
                        await asyncio.sleep(cfg["autodel"])
                        try:
                            await sent.delete()
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[Booster.on_member_update] {e}")

    # ── boost (group) ─────────────────────────────────────────────────────────

    @commands.group(name="boost", aliases=["bst"], invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost(self, ctx: commands.Context):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Boost [8]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}boost setup",                    "Open the interactive boost message builder."),
                (f"{p}boost channel add <#channel>",   "Add a channel to receive boost notifications."),
                (f"{p}boost channel remove <#channel>","Remove a boost notification channel."),
                (f"{p}boost autodel <time>",           "Set auto-delete timer (e.g. `30s`, `2m`, `0` to disable)."),
                (f"{p}boost ping",                     "Toggle pinging the booster on boost."),
                (f"{p}boost test",                     "Send a test boost message to preview your setup."),
                (f"{p}boost config",                   "View the current boost configuration."),
                (f"{p}boost reset",                    "Reset all boost configuration for this server."),
            ],
        )

    # ── boost setup ───────────────────────────────────────────────────────────

    @_boost.command(name="setup", help="Interactive boost message builder.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_setup(self, ctx: commands.Context):
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)

        full = await _get_config(ctx.guild.id)
        cfg  = full["boost"]
        builder_cfg = {
            "message":     cfg.get("message") or "{user.mention} just boosted **{server.name}**! 🎉",
            "title":       cfg.get("title") or None,
            "description": cfg.get("description") or None,
            "footer_text": cfg.get("footer_text") or None,
            "color":       cfg.get("color") or 0x000000,
            "thumbnail":   cfg.get("thumbnail") or None,
            "image":       cfg.get("image") or None,
            "ping":        cfg.get("ping", False),
            "autodel":     cfg.get("autodel", 0),
            "channel":     cfg.get("channel", []),
        }

        view = BoostBuilderView(ctx.guild.id, ctx.author.id, ctx.guild, builder_cfg)
        sent = await ctx.send(view=view)
        view.msg_ref[0] = sent

    # ── boost channel ─────────────────────────────────────────────────────────

    @_boost.group(name="channel", help="Manage boost notification channels.")
    @blacklist_check()
    @ignore_check()
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_channel(self, ctx):
        if ctx.subcommand_passed is None:
            p = ctx.clean_prefix
            await send_help(
                ctx,
                title="Boost — Channel [2]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boost channel add <#channel>",    "Add a channel to receive boost notifications (max 3)."),
                    (f"{p}boost channel remove <#channel>", "Remove a boost notification channel."),
                ],
            )

    @_boost_channel.command(name="add", help="Add a boost notification channel.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_channel_add(self, ctx, channel: discord.TextChannel = None):
        if not channel:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Boost — Channel Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boost channel add <#channel>", "Add a channel to receive boost notifications (max 3)."),
                ],
            )
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data     = await _get_config(ctx.guild.id)
        channels = data["boost"]["channel"]
        if len(channels) >= 3:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Maximum boost channel limit reached (3 channels).", 0xFF4444))
        if str(channel.id) in channels:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> This channel is already in the boost channels list.", 0xFF4444))
        channels.append(str(channel.id))
        await _save_config(ctx.guild.id, data)
        await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> Successfully added {channel.mention} to boost channels list.", 0x57F287))

    @_boost_channel.command(name="remove", help="Remove a boost notification channel.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_channel_remove(self, ctx, channel: discord.TextChannel = None):
        if not channel:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Boost — Channel Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boost channel remove <#channel>", "Remove a boost notification channel."),
                ],
            )
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data     = await _get_config(ctx.guild.id)
        channels = data["boost"]["channel"]
        if not channels:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> No boost channels are currently set up.", 0xFF4444))
        if str(channel.id) not in channels:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> This channel is not in the boost channels list.", 0xFF4444))
        channels.remove(str(channel.id))
        await _save_config(ctx.guild.id, data)
        await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> Successfully removed {channel.mention} from boost channels list.", 0x57F287))

    # ── boost autodel ─────────────────────────────────────────────────────────

    @_boost.command(name="autodel", help="Set auto-delete timer (e.g. 30s, 2m or 0 to disable).")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_autodel(self, ctx, time: str = None):
        if not time:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Boost — Auto Delete [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boost autodel <time>", "Set auto-delete timer. Use `30s`, `2m`, or `0` to disable."),
                ],
            )
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)

        if time == "0":
            secs = 0
        elif time.endswith("s"):
            try:
                secs = int(time[:-1])
            except ValueError:
                return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Invalid format. Example: `30s` or `2m`.", 0xFF4444))
            if not (3 <= secs <= 300):
                return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Seconds must be between `3s` and `300s`.", 0xFF4444))
        elif time.endswith("m"):
            try:
                mins = int(time[:-1])
            except ValueError:
                return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Invalid format. Example: `30s` or `2m`.", 0xFF4444))
            if not (1 <= mins <= 5):
                return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Minutes must be between `1m` and `5m`.", 0xFF4444))
            secs = mins * 60
        else:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Invalid format. Use `s` or `m`. Example: `30s`, `2m`, or `0` to disable.", 0xFF4444))

        data = await _get_config(ctx.guild.id)
        data["boost"]["autodel"] = secs
        await _save_config(ctx.guild.id, data)

        msg = (
            "<:Lovebite_Tick:1575858735887159316> Auto-delete disabled."
            if secs == 0
            else f"<:Lovebite_Tick:1575858735887159316> Auto-delete set to **{secs} seconds**."
        )
        await ctx.send(view=_lv(msg, 0x57F287))

    # ── boost ping ────────────────────────────────────────────────────────────

    @_boost.command(name="ping", help="Toggle pinging the booster.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_ping(self, ctx):
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data = await _get_config(ctx.guild.id)
        data["boost"]["ping"] = not data["boost"]["ping"]
        await _save_config(ctx.guild.id, data)
        status = "enabled" if data["boost"]["ping"] else "disabled"
        await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> Booster pinging has been **{status}**.", 0x57F287))

    # ── boost test ────────────────────────────────────────────────────────────

    @_boost.command(name="test", help="Send a test boost message to preview the setup.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_test(self, ctx: commands.Context):
        data     = await _get_config(ctx.guild.id)
        cfg      = data["boost"]
        channels = cfg.get("channel", [])

        if not channels:
            return await ctx.send(
                view=_lv(
                    "<:hedwig_wrong:1575869075660214303> No boost channel set.\n"
                    "> Use `boost channel add #channel` first.",
                    0xFF4444,
                )
            )

        ch = self.bot.get_channel(int(channels[0]))
        if not ch:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> The configured boost channel no longer exists.", 0xFF4444))

        try:
            await self._send_boost_message(ch, cfg, ctx.author)
            await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> Test message sent to {ch.mention}.", 0x57F287))
        except discord.Forbidden:
            await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> I don't have permission to send messages in that channel.", 0xFF4444))
        except Exception as e:
            await ctx.send(view=_lv(f"<:hedwig_wrong:1575869075660214303> An error occurred: `{e}`", 0xFF4444))

    # ── boost config ──────────────────────────────────────────────────────────

    @_boost.command(name="config", help="View current boost configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _boost_config(self, ctx: commands.Context):
        data     = await _get_config(ctx.guild.id)
        cfg      = data["boost"]
        channels = cfg.get("channel", [])

        channel_mentions = []
        for ch_id in channels:
            ch = self.bot.get_channel(int(ch_id))
            if ch:
                channel_mentions.append(ch.mention)
        channels_display = "\n".join(channel_mentions) if channel_mentions else "> None"

        color_str   = f"#{cfg['color']:06X}" if cfg.get("color") else "Default"
        ping_str    = "<:Lovebite_Tick:1575858735887159316> On"  if cfg.get("ping")   else "<:crossout:1575858163004088370> Off"
        autodel_str = f"`{cfg['autodel']}s`"             if cfg.get("autodel") else "Off"

        lines = [
            f"### <:MekoBoost:1575868512097018000> Boost Config — {ctx.guild.name}\n",
            f"> **Channels:**\n{channels_display}",
            f"> **Message:** {(cfg.get('message') or 'Not set')[:100]}",
            f"> **Title:** {cfg.get('title') or 'Not set'}",
            f"> **Description:** {(cfg.get('description') or 'Not set')[:60]}",
            f"> **Color:** `{color_str}`",
            f"> **Footer:** {cfg.get('footer_text') or 'Not set'}",
            f"> **Thumbnail:** {'<:Lovebite_Tick:1575858735887159316> Set' if cfg.get('thumbnail') else 'Not set'}",
            f"> **Banner Image:** {'<:Lovebite_Tick:1575858735887159316> Set' if cfg.get('image') else 'Not set'}",
            f"> **Ping:** {ping_str} · **Auto-delete:** {autodel_str}",
        ]

        lv    = LayoutView(timeout=30)
        items = [TextDisplay("\n".join(lines))]
        if ctx.guild.icon:
            items = [Section(TextDisplay("\n".join(lines)), accessory=Thumbnail(media=ctx.guild.icon.url))]

        lv.add_item(Container(*items, accent_color=cfg.get("color") or 0x000000))
        await ctx.send(view=lv)

    # ── boost reset ───────────────────────────────────────────────────────────

    @_boost.command(name="reset", help="Reset boost configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boost_reset(self, ctx: commands.Context):
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)

        confirm_lv = LayoutView(timeout=60)
        yes_btn    = discord.ui.Button(label="Confirm Reset", style=discord.ButtonStyle.danger,    custom_id="br_yes")
        no_btn     = discord.ui.Button(label="Cancel",        style=discord.ButtonStyle.secondary, custom_id="br_no")

        async def yes_cb(interaction: discord.Interaction):
            if interaction.user.id != ctx.author.id:
                return await interaction.response.send_message(
                    view=_lv("### <:crossout:1575858163004088370>\n\n> Not for you.", 0xFF4444), ephemeral=True)
            full = await _get_config(ctx.guild.id)
            full["boost"].update(_default_config()["boost"])
            await _save_config(ctx.guild.id, full)
            done = LayoutView(timeout=30)
            done.add_item(Container(
                TextDisplay("### <:Lovebite_Tick:1575858735887159316> Reset\n\n> Boost configuration has been cleared."),
                accent_color=0x57F287,
            ))
            await interaction.response.edit_message(view=done)

        async def no_cb(interaction: discord.Interaction):
            if interaction.user.id != ctx.author.id:
                return await interaction.response.send_message(
                    view=_lv("### <:crossout:1575858163004088370>\n\n> Not for you.", 0xFF4444), ephemeral=True)
            cancelled = LayoutView(timeout=30)
            cancelled.add_item(Container(
                TextDisplay("### <:crossout:1575858163004088370> Cancelled\n\n> No changes were made."), accent_color=0x000000))
            await interaction.response.edit_message(view=cancelled)

        yes_btn.callback = yes_cb
        no_btn.callback  = no_cb
        confirm_lv.add_item(Container(
            TextDisplay("### <a:WARN:1575859117623353424> Are you sure?\n\n> This will permanently reset all boost settings for this server."),
            Separator(),
            discord.ui.ActionRow(yes_btn, no_btn),
            accent_color=0xFF4444,
        ))
        await ctx.send(view=confirm_lv)

    # ── boostrole (group) ─────────────────────────────────────────────────────

    @commands.group(name="boostrole", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boostrole(self, ctx: commands.Context):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Boost Role [4]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}boostrole add <@role / id>",    "Add a role to be given to server boosters (max 10)."),
                (f"{p}boostrole remove <@role / id>", "Remove a role from the boost roles list."),
                (f"{p}boostrole config",              "View all currently configured boost roles."),
                (f"{p}boostrole reset",               "Clear all boost roles for this server."),
            ],
        )

    @_boostrole.command(name="add", help="Add a boost role.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boostrole_add(self, ctx, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Boost Role — Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boostrole add <@role / id>", "Add a role to be given to server boosters (max 10)."),
                ],
            )
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data  = await _get_config(ctx.guild.id)
        roles = data["boost_roles"]["roles"]
        if len(roles) >= 10:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> Maximum boost role limit reached (10 roles).", 0xFF4444))
        if str(role.id) in roles:
            return await ctx.send(view=_lv(f"<:hedwig_wrong:1575869075660214303> {role.mention} is already a boost role.", 0xFF4444))
        roles.append(str(role.id))
        await _save_config(ctx.guild.id, data)
        await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> {role.mention} added as a boost role.", 0x57F287))

    @_boostrole.command(name="remove", help="Remove a boost role.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boostrole_remove(self, ctx, role: discord.Role = None):
        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Boost Role — Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}boostrole remove <@role / id>", "Remove a role from the boost roles list."),
                ],
            )
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data  = await _get_config(ctx.guild.id)
        roles = data["boost_roles"]["roles"]
        if not roles:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> No boost roles are currently configured.", 0xFF4444))
        if str(role.id) not in roles:
            return await ctx.send(view=_lv(f"<:hedwig_wrong:1575869075660214303> {role.mention} is not a boost role.", 0xFF4444))
        roles.remove(str(role.id))
        await _save_config(ctx.guild.id, data)
        await ctx.send(view=_lv(f"<:Lovebite_Tick:1575858735887159316> {role.mention} removed from boost roles.", 0x57F287))

    @_boostrole.command(name="config", help="View boost role configuration.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boostrole_config(self, ctx: commands.Context):
        data     = await _get_config(ctx.guild.id)
        role_ids = data["boost_roles"]["roles"]
        if not role_ids:
            return await ctx.send(view=_lv(f"### Boost Roles — {ctx.guild.name}\n\n> No boost roles configured.", 0x000000))
        roles      = [ctx.guild.get_role(int(rid)) for rid in role_ids]
        roles_text = "\n".join(f"> {r.mention}" for r in roles if r) or "> No valid roles found."
        await ctx.send(view=_lv(f"### Boost Roles — {ctx.guild.name}\n\n{roles_text}", 0x000000))

    @_boostrole.command(name="reset", help="Clear all boost roles.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _boostrole_reset(self, ctx: commands.Context):
        if not self.is_authorized(ctx):
            return await self.send_permission_error(ctx)
        data = await _get_config(ctx.guild.id)
        if not data["boost_roles"]["roles"]:
            return await ctx.send(view=_lv("<:hedwig_wrong:1575869075660214303> No boost roles are currently configured.", 0xFF4444))
        data["boost_roles"]["roles"] = []
        await _save_config(ctx.guild.id, data)
        await ctx.send(view=_lv("<:Lovebite_Tick:1575858735887159316> Successfully cleared all boost roles.", 0x57F287))


async def setup(bot):
    await bot.add_cog(Booster(bot))