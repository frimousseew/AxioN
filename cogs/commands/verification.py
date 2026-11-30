import discord
from discord.ext import commands
from discord import app_commands
from discord.ui import (
    LayoutView, Container, Section, TextDisplay, Separator, Thumbnail,
    MediaGallery,
)
import aiosqlite
import random
import string
import io
from PIL import Image, ImageDraw, ImageFont
import asyncio
import logging
import re
import json
from datetime import datetime, timezone, timedelta
from typing import Optional
from utils.Tools import *

logger = logging.getLogger('discord')

DATABASE_PATH = 'db/verification.db'

CV2_COLORS = {
    'primary':   0x5865F2,
    'success':   0x23A55A,
    'warning':   0xFAA81A,
    'error':     0xED4245,
    'secondary': 0x4F545C,
    'neutral':   0x1A1818,
}


def utc_to_ist(dt: datetime) -> datetime:
    ist_offset = timedelta(hours=5, minutes=30)
    return dt.replace(tzinfo=timezone.utc).astimezone(timezone(ist_offset))


# ─────────────────────────── CV2 HELPERS ──────────────────────────────────────

def _cv2(
    text: str,
    accent: int = CV2_COLORS['primary'],
    footer: str = None,
    thumbnail_url: str = None,
) -> LayoutView:
    view = LayoutView(timeout=None)
    if thumbnail_url:
        section  = Section(TextDisplay(text), accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url)))
        children = [section]
    else:
        children = [TextDisplay(text)]
    if footer:
        children += [Separator(visible=False), TextDisplay(f"-# {footer}")]
    view.add_item(Container(*children, accent_color=accent))
    return view


def _cv2_fields(
    title: str,
    fields: list[tuple[str, str]],
    accent: int = CV2_COLORS['primary'],
    footer: str = None,
    thumbnail_url: str = None,
) -> LayoutView:
    view  = LayoutView(timeout=None)
    lines = [f"### {title}\n"]
    for name, value in fields:
        lines.append(f"**{name}**\n{value}\n")
    body = "\n".join(lines)
    if thumbnail_url:
        section  = Section(TextDisplay(body), accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url)))
        children = [section]
    else:
        children = [TextDisplay(body)]
    if footer:
        children += [Separator(visible=False), TextDisplay(f"-# {footer}")]
    view.add_item(Container(*children, accent_color=accent))
    return view


# ─────────────────────────── EMBED EDITOR HELPERS ─────────────────────────────

PLACEHOLDER_DOCS = (
    "### 📌 Available Placeholders\n\n"
    "> `{server_name}` — Server name\n"
    "> `{server_id}` — Server ID\n"
    "> `{server_membercount}` — Total member count\n"
    "> `{server_icon}` — Server icon URL\n"
    "> `{verified_role}` — Verified role mention\n"
    "> `{verified_role_name}` — Verified role name\n"
    "> `{verification_method}` — Configured method (button / captcha / both)\n\n"
    "-# Use these in any text field of the verification panel embed."
)

DEFAULT_PANEL_EMBED = {
    "title":       "🔐 Server Verification Required",
    "description": (
        "**Welcome to {server_name}!**\n\n"
        "To access all channels and features, you need to verify first.\n\n"
        "⚡ **Quick Verify** — Instant access with one click.\n"
        "🤖 **CAPTCHA Verify** — Secure DM-based verification.\n\n"
        "**After verification you'll get:**\n"
        "• Access to all server channels\n"
        "• Ability to chat and participate\n"
        "• **{verified_role_name}** role assigned"
    ),
    "color":       0x5865F2,
    "author_name": None,
    "author_icon": None,
    "footer_text": "Verification panel",
    "footer_icon": None,
    "thumbnail":   None,
    "image":       None,
}


def _lv(text: str, accent: int = 0x1A1818) -> LayoutView:
    v = LayoutView(timeout=30)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v


def _safe_fmt(text: str, ph: dict) -> str:
    if not text:
        return ""
    pl = {k.lower(): str(v) for k, v in ph.items()}
    return re.sub(
        r"\{(\w+)\}",
        lambda m: pl.get(m.group(1).lower(), f"{{{m.group(1)}}}"),
        text,
    )


def _make_ph(guild: discord.Guild, verified_role: discord.Role | None, method: str, example: bool = False) -> dict:
    return {
        "server_name":          guild.name,
        "server_id":            str(guild.id),
        "server_membercount":   str(guild.member_count),
        "server_icon":          guild.icon.url if guild.icon else "https://cdn.discordapp.com/embed/avatars/0.png",
        "verified_role":        verified_role.mention if verified_role else "@Verified",
        "verified_role_name":   verified_role.name    if verified_role else "Verified",
        "verification_method":  method,
    }


def _build_panel_layoutview(ed: dict, ph: dict) -> LayoutView:
    """Render a panel embed dict into a Components-V2 LayoutView (no buttons)."""
    lv        = LayoutView(timeout=None)
    color_val = ed.get("color") or CV2_COLORS['primary']

    lines = []
    if ed.get("author_name"):
        lines.append(f"**{_safe_fmt(ed['author_name'], ph)}**")
    if ed.get("title"):
        lines.append(f"## {_safe_fmt(ed['title'], ph)}")
    if ed.get("description"):
        lines.append(_safe_fmt(ed["description"], ph))
    if ed.get("footer_text"):
        lines.append(f"\n-# {_safe_fmt(ed['footer_text'], ph)}")

    main_text = "\n".join(lines) if lines else "_ _"
    items     = []

    th_url  = _safe_fmt(ed.get("thumbnail") or "", ph).strip()
    img_url = _safe_fmt(ed.get("image")     or "", ph).strip()

    if th_url and th_url.startswith("http"):
        items.append(Section(TextDisplay(main_text), accessory=Thumbnail(media=th_url)))
    else:
        items.append(TextDisplay(main_text))

    if img_url and img_url.startswith("http"):
        items.append(MediaGallery(discord.MediaGalleryItem(media=img_url)))

    lv.add_item(Container(*items, accent_color=color_val))
    return lv


# ─────────────────────────── DB HELPERS ───────────────────────────────────────

async def _get_panel_embed(guild_id: int) -> dict:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.execute(
            "SELECT panel_embed FROM verification_config WHERE guild_id = ?",
            (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if row and row[0]:
        try:
            return json.loads(row[0])
        except Exception:
            pass
    return DEFAULT_PANEL_EMBED.copy()


async def _save_panel_embed(guild_id: int, ed: dict):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE verification_config SET panel_embed = ? WHERE guild_id = ?",
            (json.dumps(ed), guild_id)
        )
        await db.commit()


# ─────────────────────────── EMBED EDITOR MODALS ──────────────────────────────

class VPTitleModal(discord.ui.Modal, title="Set Panel Title"):
    inp = discord.ui.TextInput(
        label="Title (supports placeholders)", max_length=256, required=False
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("title"): self.inp.default = vr.ed["title"]
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["title"] = self.inp.value or None
        await i.response.defer(); await self.vr._sync()


class VPDescModal(discord.ui.Modal, title="Set Panel Description"):
    inp = discord.ui.TextInput(
        label="Description (supports placeholders)",
        style=discord.TextStyle.paragraph, max_length=4000, required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("description"): self.inp.default = vr.ed["description"]
    async def on_submit(self, i: discord.Interaction):
        self.vr.ed["description"] = self.inp.value or None
        await i.response.defer(); await self.vr._sync()


class VPColorModal(discord.ui.Modal, title="Set Color"):
    color = discord.ui.TextInput(label="Hex Color", placeholder="#5865F2", max_length=7)
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("color"): self.color.default = f"#{vr.ed['color']:06X}"
    async def on_submit(self, i: discord.Interaction):
        try:
            self.vr.ed["color"] = int(self.color.value.strip("#"), 16)
        except ValueError:
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Color\n\n> Use a format like `#5865F2`.", 0xFF4444),
                ephemeral=True,
            )
        await i.response.defer(); await self.vr._sync()


class VPAuthorModal(discord.ui.Modal, title="Set Author"):
    author_name = discord.ui.TextInput(label="Author Name", max_length=256, required=False)
    author_icon = discord.ui.TextInput(
        label="Author Icon URL",
        placeholder="https://... or {server_icon}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("author_name"): self.author_name.default = vr.ed["author_name"]
        if vr.ed.get("author_icon"): self.author_icon.default = vr.ed["author_icon"]
    async def on_submit(self, i: discord.Interaction):
        icon = self.author_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Icon\n\n> Use a URL or `{server_icon}`.", 0xFF4444),
                ephemeral=True,
            )
        self.vr.ed["author_name"] = self.author_name.value or None
        self.vr.ed["author_icon"] = icon or None
        await i.response.defer(); await self.vr._sync()


class VPFooterModal(discord.ui.Modal, title="Set Footer"):
    footer_text = discord.ui.TextInput(label="Footer Text", max_length=2048, required=False)
    footer_icon = discord.ui.TextInput(
        label="Footer Icon URL",
        placeholder="https://... or {server_icon}",
        required=False,
    )
    def __init__(self, vr):
        super().__init__(); self.vr = vr
        if vr.ed.get("footer_text"): self.footer_text.default = vr.ed["footer_text"]
        if vr.ed.get("footer_icon"): self.footer_icon.default = vr.ed["footer_icon"]
    async def on_submit(self, i: discord.Interaction):
        icon = self.footer_icon.value.strip()
        if icon and not (icon.startswith("http") or "{" in icon):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Icon\n\n> Use a URL or `{server_icon}`.", 0xFF4444),
                ephemeral=True,
            )
        self.vr.ed["footer_text"] = self.footer_text.value or None
        self.vr.ed["footer_icon"] = icon or None
        await i.response.defer(); await self.vr._sync()


class VPImagesModal(discord.ui.Modal, title="Set Images"):
    thumbnail = discord.ui.TextInput(
        label="Thumbnail URL (top-right corner)",
        placeholder="https://... or {server_icon}",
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
    async def on_submit(self, i: discord.Interaction):
        th  = self.thumbnail.value.strip()
        img = self.image.value.strip()
        if th and not (th.startswith("http") or "{" in th):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Thumbnail\n\n> Use a URL or `{server_icon}`.", 0xFF4444),
                ephemeral=True,
            )
        if img and not img.startswith("http"):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Invalid Image\n\n> Must be a valid `https://` URL.", 0xFF4444),
                ephemeral=True,
            )
        self.vr.ed["thumbnail"] = th  or None
        self.vr.ed["image"]     = img or None
        await i.response.defer(); await self.vr._sync()


# ─────────────────────────── EMBED EDITOR VIEW ────────────────────────────────

class VerificationEmbedEditorView(LayoutView):
    """Interactive embed builder for the verification panel info card."""

    def __init__(self, guild_id: int, author_id: int, guild: discord.Guild,
                 verified_role: discord.Role | None, method: str, ed: dict):
        super().__init__(timeout=600)
        self.guild_id     = guild_id
        self.author_id    = author_id
        self.guild        = guild
        self.verified_role = verified_role
        self.method       = method
        self.ed           = ed
        self.msg_ref      = [None]
        self._build()

    def _build(self):
        self.clear_items()
        ed        = self.ed
        color_str = f"#{ed['color']:06X}" if ed.get("color") else "Default"
        ph        = _make_ph(self.guild, self.verified_role, self.method)

        status_lines = [
            " Verification Panel Embed Editor\n",
            f"> **Title:** {(ed.get('title') or 'Not set')[:80]}",
            f"> **Description:** {(ed.get('description') or 'Not set')[:80]}",
            f"> **Color:** `{color_str}`",
            f"> **Author:** {ed.get('author_name') or 'Not set'}",
            f"> **Footer:** {ed.get('footer_text') or 'Not set'}",
            (
                f"> **Thumbnail:** "
                + ("<:Lovebite_Tick:1575858735887159316> Set" if ed.get("thumbnail") else "Not set (optional)")
                + " · **Image:** "
                + ("<:Lovebite_Tick:1575858735887159316> Set" if ed.get("image") else "Not set (optional)")
            ),
        ]

        preview_lines = ["###  Live Preview\n"]
        if ed.get("author_name"):  preview_lines.append(f"**{_safe_fmt(ed['author_name'], ph)}**")
        if ed.get("title"):        preview_lines.append(f"## {_safe_fmt(ed['title'], ph)}")
        if ed.get("description"):  preview_lines.append(_safe_fmt(ed["description"], ph)[:400])
        if ed.get("footer_text"):  preview_lines.append(f"-# {_safe_fmt(ed['footer_text'], ph)}")
        preview_lines.append(f"\n> **Color:** `{color_str}`")
        if ed.get("thumbnail"):    preview_lines.append("> **Thumbnail:** set")
        if ed.get("image"):        preview_lines.append("> **Banner:** set")

        S, G, D = discord.ButtonStyle.secondary, discord.ButtonStyle.success, discord.ButtonStyle.danger

        def _btn(label, style, cid):
            return discord.ui.Button(label=label, style=style, custom_id=cid)

        r0 = discord.ui.ActionRow(
            _btn("Title",       S, "vp_title"),
            _btn("Description", S, "vp_desc"),
            _btn("Color",       S, "vp_color"),
            _btn("Author",      S, "vp_author"),
        )
        r1 = discord.ui.ActionRow(
            _btn("Footer",    S, "vp_footer"),
            _btn("Images",    S, "vp_images"),
            _btn("Variables", S, "vp_vars"),
            _btn("Reset",     D, "vp_reset"),
        )
        r2 = discord.ui.ActionRow(
            _btn("Save & Resend Panel", G, "vp_save"),
            _btn("Save Only",           G, "vp_saveonly"),
            _btn("Cancel",              D, "vp_cancel"),
        )

        cbs = {
            "vp_title":    self._cb_title,
            "vp_desc":     self._cb_desc,
            "vp_color":    self._cb_color,
            "vp_author":   self._cb_author,
            "vp_footer":   self._cb_footer,
            "vp_images":   self._cb_images,
            "vp_vars":     self._cb_vars,
            "vp_reset":    self._cb_reset,
            "vp_save":     self._cb_save,
            "vp_saveonly": self._cb_saveonly,
            "vp_cancel":   self._cb_cancel,
        }
        for row in (r0, r1, r2):
            for item in row.children:
                item.callback = cbs[item.custom_id]

        self.add_item(Container(
            TextDisplay("\n".join(status_lines)),
            Separator(),
            TextDisplay("\n".join(preview_lines)),
            Separator(),
            r0, r1,
            Separator(),
            r2,
            accent_color=0x1A1818,
        ))

    async def _guard(self, i: discord.Interaction) -> bool:
        if i.user.id != self.author_id:
            await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Unauthorized\n\n> This doesn't belong to you.", 0xFF4444),
                ephemeral=True,
            )
            return False
        return True

    async def _sync(self):
        self._build()
        if not self.msg_ref[0]: return
        try:
            await self.msg_ref[0].edit(view=self)
        except Exception as exc:
            print(f"[VerificationEmbedEditorView._sync] {exc}")

    # ── field callbacks ───────────────────────────────────────────────────────

    async def _cb_title(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPTitleModal(self))

    async def _cb_desc(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPDescModal(self))

    async def _cb_color(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPColorModal(self))

    async def _cb_author(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPAuthorModal(self))

    async def _cb_footer(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPFooterModal(self))

    async def _cb_images(self, i):
        if not await self._guard(i): return
        await i.response.send_modal(VPImagesModal(self))

    async def _cb_vars(self, i):
        if not await self._guard(i): return
        await i.response.send_message(view=_lv(PLACEHOLDER_DOCS, 0x5865F2), ephemeral=True)

    async def _cb_reset(self, i):
        if not await self._guard(i): return
        self.ed = DEFAULT_PANEL_EMBED.copy()
        await i.response.defer(); await self._sync()

    async def _cb_saveonly(self, i):
        """Save to DB without resending the panel."""
        if not await self._guard(i): return
        if not any(self.ed.get(k) for k in ("title", "description")):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Incomplete\n\n> Set at least a **title** or **description** before saving.", 0xFF4444),
                ephemeral=True,
            )
        await _save_panel_embed(self.guild_id, self.ed)
        if self.msg_ref[0]:
            try:
                done_lv = LayoutView(timeout=30)
                done_lv.add_item(Container(
                    TextDisplay(
                        "### <:Lovebite_Tick:1575858735887159316> Saved!\n\n"
                        "> Panel embed saved. The panel will show the new design next time it is sent.\n"
                        "> Use `verification edit` → **Save & Resend Panel** to update the live message immediately."
                    ),
                    accent_color=0x57F287,
                ))
                await self.msg_ref[0].edit(view=done_lv)
            except Exception:
                pass
        await i.response.defer()

    async def _cb_save(self, i):
        """Save to DB AND resend the panel in the verification channel."""
        if not await self._guard(i): return
        if not any(self.ed.get(k) for k in ("title", "description")):
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Incomplete\n\n> Set at least a **title** or **description** before saving.", 0xFF4444),
                ephemeral=True,
            )

        await _save_panel_embed(self.guild_id, self.ed)

        # Fetch config to resend panel
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT verification_channel_id, verified_role_id, verification_method FROM verification_config WHERE guild_id = ?",
                (self.guild_id,)
            ) as cursor:
                row = await cursor.fetchone()

        resent_to = None
        if row:
            v_ch_id, v_role_id, method = row
            v_channel = self.guild.get_channel(v_ch_id)
            v_role    = self.guild.get_role(v_role_id)
            if v_channel:
                try:
                    ph           = _make_ph(self.guild, v_role, method or "both")
                    content_view = _build_panel_layoutview(self.ed, ph)
                    # Import the panel view class (defined later in this file)
                    panel_view   = VerificationPanelView(self._bot_ref)
                    await v_channel.send(view=content_view)
                    await v_channel.send(view=panel_view)
                    resent_to = v_channel
                except Exception as exc:
                    print(f"[VerificationEmbedEditorView._cb_save] resend failed: {exc}")

        if self.msg_ref[0]:
            try:
                note = f"\n> Panel resent to {resent_to.mention}." if resent_to else "\n> *(Could not resend panel — channel not found.)*"
                done_lv = LayoutView(timeout=30)
                done_lv.add_item(Container(
                    TextDisplay(
                        f"### <:Lovebite_Tick:1575858735887159316> Saved & Resent!\n\n"
                        f"> Verification panel embed updated.{note}"
                    ),
                    accent_color=0x57F287,
                ))
                await self.msg_ref[0].edit(view=done_lv)
            except Exception:
                pass
        await i.response.defer()

    async def _cb_cancel(self, i):
        if not await self._guard(i): return
        if self.msg_ref[0]:
            try: await self.msg_ref[0].delete()
            except Exception: pass
        await i.response.defer()

    # store bot ref so _cb_save can build a VerificationPanelView
    _bot_ref: commands.Bot = None


# ─────────────────────────── PERMISSION UTILS ─────────────────────────────────

async def check_bot_permissions(guild: discord.Guild, channel=None) -> dict:
    bot_member    = guild.me
    required_perms = {
        'guild':   ['manage_roles', 'manage_channels', 'send_messages', 'manage_messages'],
        'channel': ['view_channel', 'send_messages', 'attach_files', 'embed_links', 'manage_messages']
    }
    missing_perms = {'guild': [], 'channel': []}
    for perm in required_perms['guild']:
        if not getattr(bot_member.guild_permissions, perm):
            missing_perms['guild'].append(perm.replace('_', ' ').title())
    if channel and hasattr(channel, 'permissions_for'):
        channel_perms = channel.permissions_for(bot_member)
        for perm in required_perms['channel']:
            if not getattr(channel_perms, perm):
                missing_perms['channel'].append(perm.replace('_', ' ').title())
    return missing_perms


def validate_role_hierarchy(guild: discord.Guild, role: discord.Role) -> bool:
    return guild.me.top_role.position > role.position


async def create_verified_role(guild: discord.Guild) -> discord.Role:
    try:
        existing_role = discord.utils.get(guild.roles, name="Verified")
        if existing_role:
            return existing_role
        verified_role = await guild.create_role(
            name="Verified",
            color=discord.Color.from_rgb(35, 165, 90),
            reason="Auto-created for verification system",
            permissions=discord.Permissions(
                read_messages=True, send_messages=False,
                read_message_history=True, use_external_emojis=False,
                add_reactions=True, attach_files=True, embed_links=False,
                connect=False, speak=False, use_voice_activation=False
            )
        )
        bot_roles = [r for r in guild.roles if r.managed and r.members and guild.me in r.members]
        position  = 1
        if bot_roles:
            position = min(r.position for r in bot_roles) - 1
        await verified_role.edit(position=max(1, position))
        return verified_role
    except Exception as e:
        logger.error(f"Error creating verified role: {e}")
        raise


async def auto_fix_permissions(guild: discord.Guild, verification_channel: discord.TextChannel, verified_role: discord.Role):
    try:
        everyone_role   = guild.default_role
        bot_member      = guild.me
        failed_channels = []

        try:
            await verification_channel.set_permissions(
                everyone_role, view_channel=True, send_messages=False, add_reactions=False,
                reason="Auto-fix: Verification channel"
            )
            await verification_channel.set_permissions(
                verified_role, view_channel=False,
                reason="Auto-fix: Hide verification channel from verified users"
            )
            await verification_channel.set_permissions(
                bot_member, view_channel=True, send_messages=True, manage_messages=True,
                embed_links=True, attach_files=True,
                reason="Auto-fix: Bot permissions"
            )
        except discord.Forbidden:
            logger.warning(f"Cannot fix perms for verification channel: {verification_channel.name}")

        for channel in guild.channels:
            if not isinstance(channel, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
                continue
            if channel.id == verification_channel.id:
                continue
            try:
                everyone_overwrite       = channel.overwrites.get(everyone_role)
                everyone_explicitly_hidden = (
                    everyone_overwrite is not None
                    and everyone_overwrite.view_channel is False
                )
                await channel.set_permissions(
                    everyone_role, view_channel=False,
                    reason="Auto-fix: Hide channel from unverified users"
                )
                if not everyone_explicitly_hidden:
                    await channel.set_permissions(
                        verified_role, view_channel=True,
                        reason="Auto-fix: Grant verified role access"
                    )
            except discord.Forbidden:
                failed_channels.append(channel.name)

        if failed_channels:
            logger.warning(f"Failed to auto-fix: {', '.join(failed_channels)}")
        return len(failed_channels)
    except Exception as e:
        logger.error(f"Error in auto-fix permissions: {e}")
        return -1


# ─────────────────────────── CAPTCHA HELPERS ──────────────────────────────────

def generate_captcha_code() -> str:
    return ''.join(random.choices(string.ascii_letters + string.digits, k=6))


def create_captcha_image(code: str) -> io.BytesIO:
    width, height = 300, 120
    image = Image.new('RGB', (width, height), color='white')
    draw  = ImageDraw.Draw(image)
    for y in range(height):
        color_value = 255 - int((y / height) * 50)
        for x in range(width):
            draw.point((x, y), fill=(color_value, color_value, 255))
    for _ in range(200):
        draw.point(
            (random.randint(0, width), random.randint(0, height)),
            fill=(random.randint(150, 200), random.randint(150, 200), random.randint(150, 200))
        )
    for _ in range(8):
        draw.line(
            [(random.randint(0, width), random.randint(0, height)),
             (random.randint(0, width), random.randint(0, height))],
            fill=(random.randint(100, 150), random.randint(100, 150), random.randint(100, 150)),
            width=2
        )
    try:
        font = ImageFont.truetype("utils/arial.ttf", 40)
    except Exception:
        try:    font = ImageFont.load_default()
        except Exception: font = None

    if font:
        bbox        = draw.textbbox((0, 0), code, font=font)
        text_width  = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
    else:
        text_width  = len(code) * 20
        text_height = 20

    start_x = (width - text_width)  // 2
    start_y = (height - text_height) // 2
    for i, char in enumerate(code):
        char_x = start_x + (i * text_width // len(code)) + random.randint(-8, 8)
        char_y = start_y + random.randint(-15, 15)
        color  = (random.randint(0, 100), random.randint(0, 100), random.randint(0, 100))
        if font: draw.text((char_x, char_y), char, fill=color, font=font)
        else:    draw.text((char_x, char_y), char, fill=color)

    draw.rectangle([(0, 0), (width - 1, height - 1)], outline='black', width=2)
    img_buffer = io.BytesIO()
    image.save(img_buffer, format='PNG', quality=95)
    img_buffer.seek(0)
    return img_buffer


# ─────────────────────────── LOG HELPERS ──────────────────────────────────────

async def log_verification(guild_id: int, user_id: int, method: str):
    try:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            current_time = utc_to_ist(discord.utils.utcnow())
            await db.execute(
                "INSERT INTO verification_logs (guild_id, user_id, verification_method, verified_at) VALUES (?, ?, ?, ?)",
                (guild_id, user_id, method, current_time.isoformat())
            )
            await db.commit()
    except Exception as e:
        logger.error(f"Error logging verification: {e}")


async def send_verification_log(bot: commands.Bot, guild: discord.Guild, user: discord.Member, method: str, success: bool):
    try:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.cursor() as cur:
                await cur.execute(
                    "SELECT log_channel_id FROM verification_config WHERE guild_id = ?",
                    (guild.id,)
                )
                result = await cur.fetchone()
                if result and result[0]:
                    log_channel = guild.get_channel(result[0])
                    if log_channel and log_channel.permissions_for(guild.me).send_messages:
                        current_time = utc_to_ist(discord.utils.utcnow())
                        avatar_url   = user.avatar.url if user.avatar else user.default_avatar.url
                        embed = discord.Embed(
                            title="User Verification Log",
                            color=0x23A55A if success else 0xED4245,
                            timestamp=current_time
                        )
                        embed.add_field(
                            name="User Information",
                            value=f"**User:** {user.mention}\n**ID:** {user.id}\n**Username:** {user.name}",
                            inline=False
                        )
                        embed.add_field(
                            name="Verification Details",
                            value=f"**Method:** {method}\n**Status:** {'Success' if success else 'Failed'}\n**Time:** {current_time.strftime('%I:%M %p IST')}",
                            inline=False
                        )
                        embed.set_thumbnail(url=avatar_url)
                        await log_channel.send(embed=embed)
    except Exception as e:
        logger.error(f"Error sending verification log: {e}")


# ─────────────────────────── SHARED VERIFY LOGIC ──────────────────────────────

async def _send_captcha_dm(bot: commands.Bot, interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            view=_cv2("This must be used inside a server.", CV2_COLORS['error']), ephemeral=True
        )
        return

    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.cursor() as cur:
            await cur.execute(
                "SELECT verified_role_id FROM verification_config WHERE guild_id = ? AND enabled = 1",
                (interaction.guild.id,)
            )
            result = await cur.fetchone()
            if not result:
                return await interaction.response.send_message(
                    view=_cv2("### <a:Warning3:1531646980735107122> System Unavailable\n\nVerification system is not configured or disabled.", CV2_COLORS['error']),
                    ephemeral=True
                )
            verified_role = interaction.guild.get_role(result[0])
            if not verified_role:
                return await interaction.response.send_message(
                    view=_cv2("Verified role not found. Please contact an administrator.", CV2_COLORS['error']),
                    ephemeral=True
                )
            if verified_role in interaction.user.roles:
                return await interaction.response.send_message(
                    view=_cv2("### <:Lovebite_Tick:1575858735887159316> Already Verified\n\nYou are already verified! You can access all channels.", CV2_COLORS['success']),
                    ephemeral=True
                )

    captcha_code  = generate_captcha_code()
    captcha_image = create_captcha_image(captcha_code)

    try:
        file  = discord.File(captcha_image, filename="captcha.png")
        embed = discord.Embed(
            title="CAPTCHA Verification",
            description=(
                f"**Server:** {interaction.guild.name}\n\n"
                "Please solve the CAPTCHA below to verify yourself.\n"
                "Click the button below to enter your answer.\n\n"
                "**Important:** The code is case-sensitive!"
            ),
            color=CV2_COLORS['primary']
        )
        embed.set_image(url="attachment://captcha.png")
        embed.set_footer(text="This CAPTCHA will expire in 10 minutes")
        modal      = VerificationModal(bot, captcha_code, interaction.guild.id)
        modal_view = CaptchaModalView(modal)
        await interaction.user.send(embed=embed, file=file, view=modal_view)
        await interaction.response.send_message(
            view=_cv2(
                "### 📬 Check Your DMs\n\nI've sent you a CAPTCHA in your direct messages.\n\n"
                "**Steps:**\n1. Check your DMs from me\n2. Solve the CAPTCHA image\n"
                "3. Click the button to enter your answer\n\nMake sure your DMs are open!",
                accent=CV2_COLORS['secondary'], footer="CAPTCHA expires in 10 minutes"
            ),
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            view=_cv2(
                f"### 🔒 DMs Disabled\n\nI couldn't send you a DM! Please enable DMs from server members and try again.\n\n"
                f"**How to enable DMs:**\n1. Right-click on **{interaction.guild.name}**\n"
                "2. Go to **Privacy Settings**\n3. Enable **Direct Messages**\n4. Try verification again",
                accent=CV2_COLORS['error']
            ),
            ephemeral=True
        )


async def _do_button_verify(bot: commands.Bot, interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message(
            view=_cv2("This must be used inside a server.", CV2_COLORS['error']), ephemeral=True
        )
        return

    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.cursor() as cur:
            await cur.execute(
                "SELECT verified_role_id, verification_method FROM verification_config WHERE guild_id = ? AND enabled = 1",
                (interaction.guild.id,)
            )
            result = await cur.fetchone()
            if not result:
                return await interaction.response.send_message(
                    view=_cv2("### <a:Warning3:1531646980735107122> System Unavailable\n\nVerification system is not configured or disabled.", CV2_COLORS['error']),
                    ephemeral=True
                )
            verified_role, verification_method = interaction.guild.get_role(result[0]), result[1]
            if not verified_role:
                return await interaction.response.send_message(
                    view=_cv2("Verified role not found. Please contact an administrator.", CV2_COLORS['error']),
                    ephemeral=True
                )
            if verified_role in interaction.user.roles:
                return await interaction.response.send_message(
                    view=_cv2("### <:Lovebite_Tick:1575858735887159316> Already Verified\n\nYou are already verified! You can access all channels.", CV2_COLORS['success']),
                    ephemeral=True
                )

    if verification_method not in ("button", "both"):
        return await interaction.response.send_message(
            view=_cv2("### 🔒 CAPTCHA Required\n\nThis server requires CAPTCHA verification.\nPlease use the CAPTCHA button.", CV2_COLORS['warning']),
            ephemeral=True
        )

    try:
        await interaction.user.add_roles(verified_role, reason="Quick button verification")
        await log_verification(interaction.guild.id, interaction.user.id, "button")
        await send_verification_log(bot, interaction.guild, interaction.user, "BUTTON", True)
        current_time = utc_to_ist(discord.utils.utcnow())
        await interaction.response.send_message(
            view=_cv2(
                f"### 🎉 Welcome to the Server!\n\n{interaction.user.mention} has been verified!\n\n"
                f"Welcome to **{interaction.guild.name}**!\nYou now have access to all channels.",
                accent=CV2_COLORS['success'],
                footer=f"Verified at {current_time.strftime('%I:%M %p IST')}"
            ),
            ephemeral=True
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            view=_cv2("Bot lacks permission to assign roles. Please contact an administrator.", CV2_COLORS['error']),
            ephemeral=True
        )


# ─────────────────────────── VERIFICATION MODAL ───────────────────────────────

class VerificationModal(discord.ui.Modal, title="Enter Verification Code"):
    captcha_input = discord.ui.TextInput(
        label="Verification Code",
        placeholder="Enter the 6-character code from the image",
        required=True, max_length=6, min_length=6
    )

    def __init__(self, bot: commands.Bot, captcha_code: str, guild_id: int):
        super().__init__()
        self.bot          = bot
        self.captcha_code = captcha_code
        self.guild_id     = guild_id

    async def on_submit(self, interaction: discord.Interaction):
        try:
            if self.captcha_input.value.strip() != self.captcha_code:
                return await interaction.response.send_message(
                    view=_cv2("### <:crossout:1575858163004088370> Incorrect Code\n\nThe code you entered is incorrect.\nPlease try again by clicking the verification button.", accent=CV2_COLORS['error']),
                    ephemeral=True
                )
            guild = self.bot.get_guild(self.guild_id)
            if not guild:
                return await interaction.response.send_message(view=_cv2("Server not found.", CV2_COLORS['error']), ephemeral=True)
            member = guild.get_member(interaction.user.id)
            if not member:
                return await interaction.response.send_message(view=_cv2("You are not in the server.", CV2_COLORS['error']), ephemeral=True)

            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute(
                        "SELECT verified_role_id FROM verification_config WHERE guild_id = ? AND enabled = 1",
                        (guild.id,)
                    )
                    result = await cur.fetchone()
                    if not result:
                        return await interaction.response.send_message(view=_cv2("Verification system is not configured.", CV2_COLORS['error']), ephemeral=True)
                    verified_role = guild.get_role(result[0])
                    if not verified_role:
                        return await interaction.response.send_message(view=_cv2("Verified role not found.", CV2_COLORS['error']), ephemeral=True)
                    if verified_role in member.roles:
                        return await interaction.response.send_message(
                            view=_cv2("### <:Lovebite_Tick:1575858735887159316> Already Verified\n\nYou are already verified in this server!", CV2_COLORS['success']),
                            ephemeral=True
                        )

            await member.add_roles(verified_role, reason="CAPTCHA verification completed")
            await log_verification(guild.id, member.id, "captcha")
            current_time = utc_to_ist(discord.utils.utcnow())
            await interaction.response.send_message(
                view=_cv2(
                    f"### <:Lovebite_Tick:1575858735887159316> Verification Successful\n\nWelcome to **{guild.name}**!\n"
                    "You have been successfully verified and can now access all channels.",
                    accent=CV2_COLORS['success'],
                    footer=f"Verified at {current_time.strftime('%I:%M %p IST')}"
                ),
                ephemeral=True
            )
            await send_verification_log(self.bot, guild, member, "CAPTCHA", True)
        except discord.Forbidden:
            await interaction.response.send_message(view=_cv2("Bot lacks permission to assign roles.", CV2_COLORS['error']), ephemeral=True)
        except Exception as e:
            logger.error(f"Error in verification modal: {e}")
            try:
                await interaction.response.send_message(view=_cv2("An unexpected error occurred. Please try again.", CV2_COLORS['error']), ephemeral=True)
            except discord.InteractionResponded:
                pass

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        logger.error(f"Unhandled error in VerificationModal: {error}", exc_info=True)
        try:
            await interaction.response.send_message(view=_cv2("An unexpected error occurred. Please try again.", CV2_COLORS['error']), ephemeral=True)
        except discord.InteractionResponded:
            pass


class CaptchaModalView(discord.ui.View):
    def __init__(self, modal: VerificationModal):
        super().__init__(timeout=600)
        self.modal = modal

    @discord.ui.button(label="Enter Code", style=discord.ButtonStyle.secondary, custom_id="enter_captcha_code")
    async def enter_captcha(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(self.modal)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        logger.error(f"CaptchaModalView error: {error}", exc_info=True)
        try:
            await interaction.response.send_message(view=_cv2("An error occurred. Please try verifying again.", CV2_COLORS['error']), ephemeral=True)
        except discord.InteractionResponded:
            pass


# ─────────────────────────── PERSISTENT PANEL VIEW ────────────────────────────

class VerificationPanelView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="⚡ Quick Verify",  style=discord.ButtonStyle.success, custom_id="verif_panel_quick")
    async def quick_verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _do_button_verify(self.bot, interaction)

    @discord.ui.button(label="🤖 CAPTCHA Verify", style=discord.ButtonStyle.primary, custom_id="verif_panel_captcha")
    async def captcha_verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _send_captcha_dm(self.bot, interaction)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item):
        logger.error(f"VerificationPanelView error on {item}: {error}", exc_info=True)
        try:
            await interaction.response.send_message(view=_cv2("An error occurred. Please try again.", CV2_COLORS['error']), ephemeral=True)
        except discord.InteractionResponded:
            pass


def _build_panel_content(guild_name, verified_role_name, method, current_time, ed=None, ph=None) -> LayoutView:
    """
    If a custom embed dict (ed) is provided it is rendered via _build_panel_layoutview.
    Otherwise fall back to the hard-coded default info card.
    """
    if ed and ph:
        return _build_panel_layoutview(ed, ph)

    lines = [
        "### 🔐 Server Verification Required\n",
        f"**Welcome to {guild_name}!**\n",
        "To access all channels and features, you need to verify first.\n",
    ]
    if method in ("button", "both"):
        lines.append("⚡ **Quick Verify** — Instant access with one click.")
    if method in ("captcha", "both"):
        lines.append("🤖 **CAPTCHA Verify** — Secure DM-based verification.")
    lines += [
        "\n**After verification you'll get:**",
        "• Access to all server channels",
        "• Ability to chat and participate",
        f"• **{verified_role_name}** role assigned",
    ]
    lv = LayoutView(timeout=None)
    lv.add_item(Container(
        TextDisplay("\n".join(lines)),
        Separator(visible=False),
        TextDisplay(f"-# Verification panel • {current_time.strftime('%I:%M %p IST')}"),
        accent_color=CV2_COLORS['primary']
    ))
    return lv


# ─────────────────────────── SETUP VIEW ───────────────────────────────────────

class VerificationSetupView(discord.ui.View):
    def __init__(self, bot: commands.Bot, ctx):
        super().__init__(timeout=300)
        self.bot                  = bot
        self.ctx                  = ctx
        self.verification_channel = None
        self.log_channel          = None
        self.verification_method  = "both"

    @discord.ui.select(cls=discord.ui.ChannelSelect, channel_types=[discord.ChannelType.text], placeholder="Select verification channel...")
    async def verification_channel_select(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        await interaction.response.defer()
        self.verification_channel = interaction.guild.get_channel(select.values[0].id)

    @discord.ui.select(cls=discord.ui.ChannelSelect, channel_types=[discord.ChannelType.text], placeholder="Select log channel (optional)...")
    async def log_channel_select(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        await interaction.response.defer()
        self.log_channel = interaction.guild.get_channel(select.values[0].id)

    @discord.ui.select(
        placeholder="Select verification method...",
        options=[
            discord.SelectOption(label="Quick Button Only", value="button",  description="Users verify instantly by clicking a button"),
            discord.SelectOption(label="CAPTCHA Only",      value="captcha", description="Users must solve a CAPTCHA (more secure)"),
            discord.SelectOption(label="Both Methods",      value="both",    description="Users can choose between button or CAPTCHA"),
        ]
    )
    async def method_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        await interaction.response.defer()
        self.verification_method = select.values[0]

    @discord.ui.button(label="Setup Verification System", style=discord.ButtonStyle.green)
    async def setup_verification(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.verification_channel:
            return await interaction.response.send_message(
                view=_cv2("### ❗ Missing Configuration\n\nPlease select a verification channel first!", CV2_COLORS['error']),
                ephemeral=True
            )

        await interaction.response.send_message(
            view=_cv2("### ⏳ Setting Up Verification System…\n\n-# Step 1 of 4 — Initialising…", accent=CV2_COLORS['secondary']),
            ephemeral=True
        )

        async def _update(text):
            try:
                await interaction.edit_original_response(view=_cv2(text, accent=CV2_COLORS['secondary']))
            except Exception:
                pass

        try:
            await _update(
                "### ⏳ Setting Up Verification System…\n\n"
                "<:Lovebite_Tick:1575858735887159316> Initialised\n"
                "-# Step 2 of 4 — Creating verified role…"
            )
            verified_role = await create_verified_role(interaction.guild)

            await _update(
                "### ⏳ Setting Up Verification System…\n\n"
                "<:Lovebite_Tick:1575858735887159316> Initialised\n"
                "<:Lovebite_Tick:1575858735887159316> Verified role ready\n"
                "-# Step 3 of 4 — Fixing channel permissions… *(this may take a moment)*"
            )
            failed_count = await auto_fix_permissions(interaction.guild, self.verification_channel, verified_role)

            await _update(
                "### ⏳ Setting Up Verification System…\n\n"
                "<:Lovebite_Tick:1575858735887159316> Initialised\n"
                "<:Lovebite_Tick:1575858735887159316> Verified role ready\n"
                "<:Lovebite_Tick:1575858735887159316> Channel permissions fixed\n"
                "-# Step 4 of 4 — Saving configuration & sending panel…"
            )
            async with aiosqlite.connect(DATABASE_PATH) as db:
                await db.execute(
                    """INSERT OR REPLACE INTO verification_config
                       (guild_id, verification_channel_id, verified_role_id, log_channel_id, verification_method, enabled)
                       VALUES (?, ?, ?, ?, ?, 1)""",
                    (
                        interaction.guild.id,
                        self.verification_channel.id,
                        verified_role.id,
                        self.log_channel.id if self.log_channel else None,
                        self.verification_method,
                    )
                )
                await db.commit()

            await self._send_verification_panel(interaction.guild, verified_role)

            try:
                await asyncio.sleep(3)
                if hasattr(interaction, 'message') and interaction.message:
                    await interaction.message.delete()
            except (discord.NotFound, discord.Forbidden):
                pass

            current_time  = utc_to_ist(discord.utils.utcnow())
            security_note = (
                "• All channels made private for unverified users\n"
                "• Verification channel locked\n"
                "• Auto-message deletion in verification channel\n"
                "• DM-based CAPTCHA system active\n"
                "• Persistent buttons — survive bot restarts <:Lovebite_Tick:1575858735887159316>\n"
                "• Comprehensive logging enabled"
            )
            if failed_count > 0:
                security_note += f"\n\n<a:Warning3:1531646980735107122> {failed_count} channels couldn't be auto-fixed due to permissions."

            await interaction.edit_original_response(
                view=_cv2_fields(
                    title="<:Lovebite_Tick:1575858735887159316> Verification System Setup Complete",
                    fields=[
                        ("Configuration Summary",
                         f"**Verification Channel:** {self.verification_channel.mention}\n"
                         f"**Verified Role:** {verified_role.mention} (`{verified_role.id}`)\n"
                         f"**Log Channel:** {self.log_channel.mention if self.log_channel else 'None'}\n"
                         f"**Method:** {self.verification_method.title()}"),
                        ("Security Features", security_note),
                        ("System Status", "<:Lovebite_Tick:1575858735887159316> **Verification system is now ENABLED and ready to use!**"),
                    ],
                    accent=CV2_COLORS['success'],
                    footer=f"Setup completed at {current_time.strftime('%I:%M %p IST')}"
                )
            )
            self.stop()
        except Exception as e:
            logger.error(f"Error setting up verification: {e}", exc_info=True)
            try:
                await interaction.edit_original_response(
                    view=_cv2("### <:crossout:1575858163004088370> Setup Failed\n\nAn error occurred during setup. Please try again.", CV2_COLORS['error'])
                )
            except Exception:
                pass

    async def _send_verification_panel(self, guild: discord.Guild, verified_role: discord.Role):
        try:
            current_time = utc_to_ist(discord.utils.utcnow())
            # Try to use a saved custom embed
            ed = await _get_panel_embed(guild.id)
            ph = _make_ph(guild, verified_role, self.verification_method)
            content_view = _build_panel_content(
                guild.name, verified_role.name, self.verification_method, current_time,
                ed=ed, ph=ph
            )
            panel_view = VerificationPanelView(self.bot)
            await self.verification_channel.send(view=content_view)
            await self.verification_channel.send(view=panel_view)
        except Exception as e:
            logger.error(f"Error sending verification panel: {e}", exc_info=True)


# ─────────────────────────── COG ──────────────────────────────────────────────

class Verification(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.loop.create_task(self.setup_bot())

    async def setup_bot(self):
        await self.create_tables()
        self.bot.add_view(VerificationPanelView(self.bot))
        logger.info("VerificationPanelView registered for persistence.")

    async def create_tables(self):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS verification_config (
                        guild_id                INTEGER PRIMARY KEY,
                        verification_channel_id INTEGER NOT NULL,
                        verified_role_id        INTEGER NOT NULL,
                        log_channel_id          INTEGER,
                        verification_method     TEXT    DEFAULT 'both',
                        enabled                 BOOLEAN DEFAULT 1,
                        panel_embed             TEXT,
                        created_at              TEXT    DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                # Migrate: add panel_embed column if missing
                try:
                    await db.execute("ALTER TABLE verification_config ADD COLUMN panel_embed TEXT")
                except Exception:
                    pass
                await db.execute("""
                    CREATE TABLE IF NOT EXISTS verification_logs (
                        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id            INTEGER NOT NULL,
                        user_id             INTEGER NOT NULL,
                        verification_method TEXT    NOT NULL,
                        verified_at         TEXT    NOT NULL,
                        FOREIGN KEY (guild_id) REFERENCES verification_config (guild_id)
                    )
                """)
                await db.commit()
        except Exception as e:
            logger.error(f"Error creating verification tables: {e}", exc_info=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute(
                        "SELECT verification_channel_id FROM verification_config WHERE guild_id = ? AND enabled = 1",
                        (message.guild.id,)
                    )
                    result = await cur.fetchone()
                    if result and result[0] == message.channel.id:
                        if not message.author.guild_permissions.manage_messages:
                            try:
                                await message.delete()
                                try:
                                    await message.author.send(
                                        view=_cv2(
                                            "### 🔒 Message Deleted\n\nThis channel is for verification only.\nPlease use the buttons above to verify.",
                                            CV2_COLORS['warning']
                                        )
                                    )
                                except discord.Forbidden:
                                    pass
                            except discord.Forbidden:
                                pass
        except Exception as e:
            logger.error(f"Error in verification message handler: {e}", exc_info=True)

    # ── Commands ───────────────────────────────────────────────────────────────

    @commands.hybrid_group(name="verification", invoke_without_command=True, description="Advanced verification system management.")
    @commands.has_permissions(administrator=True)
    async def verification(self, ctx):
        await ctx.send_help(ctx.command)

    @verification.command(name="setup", description="Set up the advanced verification system.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_setup(self, ctx):
        try:
            missing_perms = await check_bot_permissions(ctx.guild)
            if missing_perms['guild']:
                return await ctx.send(view=_cv2(
                    f"### <:crossout:1575858163004088370> Missing Permissions\n\nBot is missing required server permissions:\n"
                    f"`{', '.join(missing_perms['guild'])}`\n\nPlease grant these permissions and try again.",
                    CV2_COLORS['error']
                ))
            current_time = utc_to_ist(discord.utils.utcnow())
            setup_view   = VerificationSetupView(self.bot, ctx)
            await ctx.send(view=_cv2_fields(
                title="<:anti:1389892187805974558> Advanced Verification System Setup",
                fields=[
                    ("Features",
                     "• **Auto-creates verified role** with proper permissions\n"
                     "• **DM-based CAPTCHA** for enhanced security\n"
                     "• **Persistent buttons** — survive bot restarts\n"
                     "• **Smart channel management** — hides verification post-verify\n"
                     "• **Auto-permission fixing** for seamless setup\n"
                     "• **Auto-message deletion** in verification channel\n"
                     "• **Comprehensive logging** and analytics"),
                    ("Instructions", "Configure your system using the dropdowns below, then click **Setup Verification System**."),
                ],
                accent=CV2_COLORS['primary'],
                footer=f"Setup wizard started at {current_time.strftime('%I:%M %p IST')}"
            ))
            await ctx.send(view=setup_view)
        except Exception as e:
            logger.error(f"Error in verification setup: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred. Please try again.", CV2_COLORS['error']))

    # ── NEW: verification edit ─────────────────────────────────────────────────

    @verification.command(name="edit", description="Edit the verification panel embed with full placeholder support.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    async def verification_edit(self, ctx):
        """Opens an interactive embed editor for the verification panel info card."""
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT verified_role_id, verification_method FROM verification_config WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Not Configured\n\n"
                f"Verification system is not set up yet.\nRun `{ctx.prefix}verification setup` first.",
                CV2_COLORS['error']
            ))

        verified_role = ctx.guild.get_role(row[0])
        method        = row[1] or "both"
        ed            = await _get_panel_embed(ctx.guild.id)

        editor = VerificationEmbedEditorView(
            guild_id     = ctx.guild.id,
            author_id    = ctx.author.id,
            guild        = ctx.guild,
            verified_role = verified_role,
            method       = method,
            ed           = ed,
        )
        # give the editor a reference to the bot so Save & Resend can build the panel view
        editor._bot_ref = self.bot

        sent = await ctx.send(view=editor)
        editor.msg_ref[0] = sent

    # ── verification test (panel preview) ─────────────────────────────────────

    @verification.command(name="test", description="Resend the verification panel to the configured channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 6, commands.BucketType.user)
    async def verification_test(self, ctx):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute(
                "SELECT verification_channel_id, verified_role_id, verification_method FROM verification_config WHERE guild_id = ? AND enabled = 1",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Not Configured\n\nRun `{ctx.prefix}verification setup` first.",
                CV2_COLORS['error']
            ))

        v_channel = ctx.guild.get_channel(row[0])
        v_role    = ctx.guild.get_role(row[1])
        method    = row[2] or "both"

        if not v_channel:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Channel Not Found\n\nThe configured verification channel no longer exists.", CV2_COLORS['error']))

        ed           = await _get_panel_embed(ctx.guild.id)
        ph           = _make_ph(ctx.guild, v_role, method)
        current_time = utc_to_ist(discord.utils.utcnow())
        content_view = _build_panel_content(ctx.guild.name, v_role.name if v_role else "Verified", method, current_time, ed=ed, ph=ph)
        panel_view   = VerificationPanelView(self.bot)

        await v_channel.send(view=content_view)
        await v_channel.send(view=panel_view)

        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Panel Sent\n\n> Verification panel resent to {v_channel.mention}.",
            CV2_COLORS['success']
        ))

    @verification.command(name="status", description="Check verification system status and analytics.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_status(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute(
                        "SELECT verification_channel_id, verified_role_id, log_channel_id, verification_method, enabled FROM verification_config WHERE guild_id = ?",
                        (ctx.guild.id,)
                    )
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2(
                            "### <:crossout:1575858163004088370> Not Configured\n\nVerification system is not set up.\nUse `/verification setup` to get started!",
                            CV2_COLORS['error']
                        ))
                    verification_channel = ctx.guild.get_channel(result[0])
                    verified_role        = ctx.guild.get_role(result[1])
                    log_channel          = ctx.guild.get_channel(result[2]) if result[2] else None
                    verification_method  = result[3]
                    enabled              = result[4]

                    await cur.execute("SELECT COUNT(*) FROM verification_logs WHERE guild_id = ?", (ctx.guild.id,))
                    total_verifications = (await cur.fetchone())[0]
                    await cur.execute(
                        "SELECT verification_method, COUNT(*) FROM verification_logs WHERE guild_id = ? GROUP BY verification_method",
                        (ctx.guild.id,)
                    )
                    method_stats = await cur.fetchall()
                    yesterday = utc_to_ist(discord.utils.utcnow()) - timedelta(days=1)
                    await cur.execute(
                        "SELECT COUNT(*) FROM verification_logs WHERE guild_id = ? AND verified_at > ?",
                        (ctx.guild.id, yesterday.isoformat())
                    )
                    recent_verifications = (await cur.fetchone())[0]

            issues = []
            if not verification_channel:  issues.append("Verification channel not found")
            if not verified_role:         issues.append("Verified role not found")
            elif not validate_role_hierarchy(ctx.guild, verified_role):
                issues.append("Bot cannot manage verified role (role hierarchy)")
            missing_perms = await check_bot_permissions(ctx.guild, verification_channel)
            if missing_perms['guild']:   issues.append(f"Missing server permissions: {', '.join(missing_perms['guild'])}")
            if missing_perms['channel']: issues.append(f"Missing channel permissions: {', '.join(missing_perms['channel'])}")

            if enabled and not issues:   status_text, accent = "<:Lovebite_Tick:1575858735887159316> Fully Operational", CV2_COLORS['success']
            elif enabled:                status_text, accent = "<a:Warning3:1531646980735107122> Operational with Issues", CV2_COLORS['warning']
            else:                        status_text, accent = "<:crossout:1575858163004088370> Disabled", CV2_COLORS['error']

            current_time     = utc_to_ist(discord.utils.utcnow())
            verified_count   = len([m for m in ctx.guild.members if verified_role in m.roles]) if verified_role else 0
            method_breakdown = "\n".join(f"**{m.title()}:** {c}" for m, c in method_stats) or "No data yet"

            # check if custom embed is saved
            ed             = await _get_panel_embed(ctx.guild.id)
            embed_status   = "<:Lovebite_Tick:1575858735887159316> Custom" if ed != DEFAULT_PANEL_EMBED else "Default"

            fields = [
                ("System Status", f"**Status:** {status_text}\n**Method:** {verification_method.title()}\n**Enabled:** {'Yes' if enabled else 'No'}\n**Panel Embed:** {embed_status}"),
                ("Configuration",
                 f"**Channel:** {verification_channel.mention if verification_channel else 'Not found'}\n"
                 f"**Role:** {verified_role.mention if verified_role else 'Not found'}\n"
                 f"**Log Channel:** {log_channel.mention if log_channel else 'None'}"),
                ("Analytics",
                 f"**Total Verifications:** {total_verifications}\n"
                 f"**Last 24 Hours:** {recent_verifications}\n"
                 f"**Verified Members:** {verified_count}"),
                ("Method Breakdown", method_breakdown),
            ]
            if issues:
                fields.append(("<a:Warning3:1531646980735107122> Issues Detected", "\n".join(f"• {i}" for i in issues)))

            await ctx.send(view=_cv2_fields(
                title="📊 Verification System Status",
                fields=fields,
                accent=accent,
                footer=f"Status checked at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error checking verification status: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="fix", description="Auto-fix channel permissions for verification system.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_fix(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute(
                        "SELECT verification_channel_id, verified_role_id FROM verification_config WHERE guild_id = ? AND enabled = 1",
                        (ctx.guild.id,)
                    )
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Configured\n\nVerification system is not set up or disabled.", CV2_COLORS['error']))
                    verification_channel = ctx.guild.get_channel(result[0])
                    verified_role        = ctx.guild.get_role(result[1])
                    if not verification_channel or not verified_role:
                        return await ctx.send(view=_cv2("Verification channel or role not found.", CV2_COLORS['error']))

            failed_count = await auto_fix_permissions(ctx.guild, verification_channel, verified_role)
            if failed_count == -1:
                await ctx.send(view=_cv2("An error occurred while fixing permissions.", CV2_COLORS['error']))
            elif failed_count > 0:
                await ctx.send(view=_cv2(
                    f"### <a:Warning3:1531646980735107122> Permissions Partially Fixed\n\n"
                    f"Permissions auto-fixed for most channels.\n**{failed_count}** channels couldn't be fixed due to permission restrictions.",
                    CV2_COLORS['warning']
                ))
            else:
                await ctx.send(view=_cv2("### <:Lovebite_Tick:1575858735887159316> Permissions Fixed\n\nAll channel permissions have been auto-fixed successfully!", CV2_COLORS['success']))
        except Exception as e:
            logger.error(f"Error fixing verification permissions: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="disable", description="Disable the verification system and reset all channel permissions.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_disable(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verification_channel_id, verified_role_id FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("Verification system is not set up.", CV2_COLORS['error']))
                    await cur.execute("UPDATE verification_config SET enabled = 0 WHERE guild_id = ?", (ctx.guild.id,))
                    await db.commit()

            everyone_role       = ctx.guild.default_role
            verified_role       = ctx.guild.get_role(result[1]) if result[1] else None
            count, failed_count = 0, 0
            for channel in ctx.guild.channels:
                if isinstance(channel, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
                    try:
                        overwrites = channel.overwrites.copy()
                        if everyone_role in overwrites: del overwrites[everyone_role]
                        if verified_role and verified_role in overwrites: del overwrites[verified_role]
                        await channel.edit(overwrites=overwrites, reason="Verification system disabled")
                        count += 1
                    except Exception:
                        failed_count += 1

            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Verification System Disabled\n\n"
                f"The verification system has been disabled and all channels reset.\n\n"
                f"**Channels Reset:** {count}\n**Failed to Reset:** {failed_count}"
                + (" *(due to permission restrictions)*" if failed_count > 0 else ""),
                accent=CV2_COLORS['success'] if failed_count == 0 else CV2_COLORS['warning'],
                footer=f"Disabled at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error disabling verification: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="enable", description="Enable the verification system.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_enable(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verified_role_id FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("Verification system is not set up. Use `/verification setup` first.", CV2_COLORS['error']))
                    verified_role = ctx.guild.get_role(result[0])
                    if not verified_role:
                        return await ctx.send(view=_cv2("Verified role no longer exists. Please run setup again.", CV2_COLORS['error']))
                    if not validate_role_hierarchy(ctx.guild, verified_role):
                        return await ctx.send(view=_cv2("Bot cannot manage the verified role due to role hierarchy. Please fix role positions.", CV2_COLORS['error']))
                    missing_perms = await check_bot_permissions(ctx.guild)
                    if missing_perms['guild']:
                        return await ctx.send(view=_cv2(f"Bot is missing required permissions: `{', '.join(missing_perms['guild'])}`.\nPlease grant these permissions first.", CV2_COLORS['error']))
                    await cur.execute("UPDATE verification_config SET enabled = 1 WHERE guild_id = ?", (ctx.guild.id,))
                    await db.commit()

            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                "### <:Lovebite_Tick:1575858735887159316> Verification System Enabled\n\nThe verification system has been re-enabled.",
                accent=CV2_COLORS['success'],
                footer=f"Enabled at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error enabling verification: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="logs", description="View recent verification logs.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_logs(self, ctx, limit: int = 10):
        try:
            limit = min(limit, 50)
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute(
                        "SELECT user_id, verification_method, verified_at FROM verification_logs WHERE guild_id = ? ORDER BY verified_at DESC LIMIT ?",
                        (ctx.guild.id, limit)
                    )
                    logs = await cur.fetchall()
            if not logs:
                return await ctx.send(view=_cv2("No verification logs found.", CV2_COLORS['neutral']))
            current_time = utc_to_ist(discord.utils.utcnow())
            log_lines    = []
            for user_id, method, verified_at in logs:
                user      = ctx.guild.get_member(user_id)
                user_name = user.display_name if user else f"Unknown ({user_id})"
                log_lines.append(f"**{user_name}** — {method.upper()} — `{verified_at}`")
            await ctx.send(view=_cv2(
                f"### <:Commands:1462107056290140286> Recent Verification Logs ({len(logs)})\n\n" + "\n".join(log_lines),
                accent=CV2_COLORS['primary'],
                footer=f"Logs retrieved at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error retrieving verification logs: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="reset", description="Reset all channel permissions (remove verification restrictions).")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_reset(self, ctx):
        try:
            class ResetConfirmView(discord.ui.View):
                def __init__(self_inner):
                    super().__init__(timeout=60)

                @discord.ui.button(label="Confirm Reset", style=discord.ButtonStyle.danger)
                async def confirm(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    if interaction.user != ctx.author:
                        return await interaction.response.send_message(view=_cv2("This action is not for you!", CV2_COLORS['error']), ephemeral=True)
                    await interaction.response.defer()
                    everyone_role       = ctx.guild.default_role
                    count, failed_count = 0, 0
                    for channel in ctx.guild.channels:
                        if isinstance(channel, (discord.TextChannel, discord.VoiceChannel, discord.CategoryChannel)):
                            try:
                                await channel.set_permissions(everyone_role, overwrite=None, reason="Verification system reset")
                                count += 1
                            except discord.Forbidden:
                                failed_count += 1
                    current_time = utc_to_ist(discord.utils.utcnow())
                    await interaction.edit_original_response(view=_cv2(
                        f"### <:Lovebite_Tick:1575858735887159316> Permissions Reset Complete\n\nReset permissions for **{count}** channels."
                        + (f"\nFailed to reset **{failed_count}** channels due to permission restrictions." if failed_count else "")
                        + "\n\nConfiguration preserved. Use `/verification setup` to re-enable.",
                        accent=CV2_COLORS['success'],
                        footer=f"Reset completed at {current_time.strftime('%I:%M %p IST')}"
                    ))
                    self_inner.stop()

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    if interaction.user != ctx.author:
                        return await interaction.response.send_message(view=_cv2("This action is not for you!", CV2_COLORS['error']), ephemeral=True)
                    await interaction.response.edit_message(view=_cv2("Reset cancelled.", CV2_COLORS['neutral']))
                    self_inner.stop()

            await ctx.send(view=_cv2(
                "### <a:Warning3:1531646980735107122> Reset Channel Permissions\n\n"
                "This will remove all verification-related channel restrictions.\n\n"
                "**Warning:** This cannot be undone. All channels will become visible to @everyone.",
                accent=CV2_COLORS['warning']
            ))
            await ctx.send(view=ResetConfirmView())
        except Exception as e:
            logger.error(f"Error in verification reset: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification.command(name="verify", description="Manually verify a user (Admin only).")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def verification_verify(self, ctx, user: discord.Member):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verified_role_id FROM verification_config WHERE guild_id = ? AND enabled = 1", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("Verification system is not set up or disabled.", CV2_COLORS['error']))
                    verified_role = ctx.guild.get_role(result[0])
                    if not verified_role:
                        return await ctx.send(view=_cv2("Verified role not found.", CV2_COLORS['error']))
                    if not validate_role_hierarchy(ctx.guild, verified_role):
                        return await ctx.send(view=_cv2("Bot cannot manage the verified role due to role hierarchy.", CV2_COLORS['error']))
                    if verified_role in user.roles:
                        return await ctx.send(view=_cv2(f"{user.mention} is already verified.", CV2_COLORS['warning']))

            if not ctx.guild.me.guild_permissions.manage_roles:
                return await ctx.send(view=_cv2("Bot lacks 'Manage Roles' permission.", CV2_COLORS['error']))

            await user.add_roles(verified_role, reason=f"Manual verification by {ctx.author}")
            current_time = utc_to_ist(discord.utils.utcnow())
            async with aiosqlite.connect(DATABASE_PATH) as db:
                await db.execute(
                    "INSERT INTO verification_logs (guild_id, user_id, verification_method, verified_at) VALUES (?, ?, ?, ?)",
                    (ctx.guild.id, user.id, "manual", current_time.isoformat())
                )
                await db.commit()
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> User Manually Verified\n\n{user.mention} has been manually verified by {ctx.author.mention}.",
                accent=CV2_COLORS['success'],
                footer=f"Verified at {current_time.strftime('%I:%M %p IST')}"
            ))
        except discord.Forbidden:
            await ctx.send(view=_cv2("Bot lacks permission to assign roles.", CV2_COLORS['error']))
        except Exception as e:
            logger.error(f"Error manually verifying user: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    # ── Role sub-group ─────────────────────────────────────────────────────────

    @verification.group(name="role", invoke_without_command=True, description="Manage the verified role.")
    @commands.has_permissions(administrator=True)
    async def verification_role(self, ctx):
        await ctx.send_help(ctx.command)

    @verification_role.command(name="set", description="Set a custom role as the verified role.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def role_set(self, ctx, role: discord.Role):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT guild_id FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    if not await cur.fetchone():
                        return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Configured\n\nRun `/verification setup` first.", CV2_COLORS['error']))
            if not validate_role_hierarchy(ctx.guild, role):
                return await ctx.send(view=_cv2(
                    f"### <:crossout:1575858163004088370> Role Hierarchy Issue\n\nThe bot's highest role must be **above** {role.mention} to manage it.",
                    CV2_COLORS['error']
                ))
            async with aiosqlite.connect(DATABASE_PATH) as db:
                await db.execute("UPDATE verification_config SET verified_role_id = ? WHERE guild_id = ?", (role.id, ctx.guild.id))
                await db.commit()
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Verified Role Updated\n\nThe verified role has been set to {role.mention} (`{role.id}`).\n\nRun `/verification fix` to update channel permissions.",
                accent=CV2_COLORS['success'], footer=f"Updated at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error in role set: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification_role.command(name="remove", description="Remove the verified role from a member.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def role_remove(self, ctx, user: discord.Member):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verified_role_id FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Configured\n\nVerification system is not set up.", CV2_COLORS['error']))
            verified_role = ctx.guild.get_role(result[0])
            if not verified_role:
                return await ctx.send(view=_cv2("Verified role not found in this server.", CV2_COLORS['error']))
            if verified_role not in user.roles:
                return await ctx.send(view=_cv2(f"{user.mention} does not have the {verified_role.mention} role.", CV2_COLORS['warning']))
            if not validate_role_hierarchy(ctx.guild, verified_role):
                return await ctx.send(view=_cv2("Bot cannot manage the verified role due to role hierarchy.", CV2_COLORS['error']))
            await user.remove_roles(verified_role, reason=f"Verified role removed by {ctx.author}")
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Role Removed\n\nRemoved {verified_role.mention} from {user.mention} (`{user.id}`).",
                accent=CV2_COLORS['success'], footer=f"Removed at {current_time.strftime('%I:%M %p IST')}"
            ))
        except discord.Forbidden:
            await ctx.send(view=_cv2("Bot lacks permission to manage roles.", CV2_COLORS['error']))
        except Exception as e:
            logger.error(f"Error in role remove: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification_role.command(name="reset", description="Remove the verified role from ALL members.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def role_reset(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verified_role_id FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Configured\n\nVerification system is not set up.", CV2_COLORS['error']))
            verified_role = ctx.guild.get_role(result[0])
            if not verified_role:
                return await ctx.send(view=_cv2("Verified role not found in this server.", CV2_COLORS['error']))

            class RoleResetConfirmView(discord.ui.View):
                def __init__(self_inner):
                    super().__init__(timeout=60)

                @discord.ui.button(label="Confirm Role Reset", style=discord.ButtonStyle.danger)
                async def confirm(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    if interaction.user != ctx.author:
                        return await interaction.response.send_message(view=_cv2("This action is not for you!", CV2_COLORS['error']), ephemeral=True)
                    await interaction.response.edit_message(view=_cv2(f"### ⏳ Resetting Verified Role…\n\nRemoving {verified_role.mention} from all members…", accent=CV2_COLORS['secondary']))
                    count, failed = 0, 0
                    for member in [m for m in ctx.guild.members if verified_role in m.roles]:
                        try:
                            await member.remove_roles(verified_role, reason=f"Role reset by {ctx.author}")
                            count += 1
                        except Exception:
                            failed += 1
                    current_time = utc_to_ist(discord.utils.utcnow())
                    await interaction.edit_original_response(view=_cv2(
                        f"### <:Lovebite_Tick:1575858735887159316> Role Reset Complete\n\nRemoved {verified_role.mention} from **{count}** member(s)."
                        + (f"\nFailed for **{failed}** member(s) due to permission issues." if failed else "")
                        + "\n\nThe role and DB config have been preserved.\nMembers must re-verify to get the role back.",
                        accent=CV2_COLORS['success'], footer=f"Reset completed at {current_time.strftime('%I:%M %p IST')}"
                    ))
                    self_inner.stop()

                @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
                async def cancel(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    if interaction.user != ctx.author:
                        return await interaction.response.send_message(view=_cv2("This action is not for you!", CV2_COLORS['error']), ephemeral=True)
                    await interaction.response.edit_message(view=_cv2("Role reset cancelled.", CV2_COLORS['neutral']))
                    self_inner.stop()

            members_with_role = [m for m in ctx.guild.members if verified_role in m.roles]
            await ctx.send(view=_cv2(
                f"### <a:Warning3:1531646980735107122> Reset Verified Role for All Members\n\nThis will remove {verified_role.mention} from **{len(members_with_role)}** member(s).\n\n"
                "The role itself and DB config will be preserved.\nMembers will need to re-verify to regain access.\n\n**This cannot be undone.**",
                accent=CV2_COLORS['warning']
            ))
            await ctx.send(view=RoleResetConfirmView())
        except Exception as e:
            logger.error(f"Error in role reset: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @verification_role.command(name="show", description="Show details about the current verified role.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def role_show(self, ctx):
        try:
            async with aiosqlite.connect(DATABASE_PATH) as db:
                async with db.cursor() as cur:
                    await cur.execute("SELECT verified_role_id, enabled FROM verification_config WHERE guild_id = ?", (ctx.guild.id,))
                    result = await cur.fetchone()
                    if not result:
                        return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Configured\n\nRun `/verification setup` first.", CV2_COLORS['error']))
                    await cur.execute("SELECT COUNT(*) FROM verification_logs WHERE guild_id = ? AND verification_method != 'manual'", (ctx.guild.id,))
                    auto_count   = (await cur.fetchone())[0]
                    await cur.execute("SELECT COUNT(*) FROM verification_logs WHERE guild_id = ? AND verification_method = 'manual'", (ctx.guild.id,))
                    manual_count = (await cur.fetchone())[0]

            role_id, enabled = result
            verified_role    = ctx.guild.get_role(role_id)
            if not verified_role:
                return await ctx.send(view=_cv2(
                    f"### <a:Warning3:1531646980735107122> Role Not Found\n\nThe configured role ID `{role_id}` no longer exists.\nUse `/verification role set` to assign a new role.",
                    CV2_COLORS['warning']
                ))

            members_with_role = [m for m in ctx.guild.members if verified_role in m.roles]
            hierarchy_ok      = validate_role_hierarchy(ctx.guild, verified_role)
            current_time      = utc_to_ist(discord.utils.utcnow())
            hex_colour        = f"#{verified_role.color.value:06X}" if verified_role.color.value else "Default"
            perms             = verified_role.permissions
            perm_list         = []
            if perms.administrator:   perm_list.append("Administrator <a:Warning3:1531646980735107122>")
            if perms.manage_guild:    perm_list.append("Manage Server")
            if perms.manage_roles:    perm_list.append("Manage Roles")
            if perms.manage_channels: perm_list.append("Manage Channels")
            if perms.ban_members:     perm_list.append("Ban Members")
            if perms.kick_members:    perm_list.append("Kick Members")
            if perms.send_messages:   perm_list.append("Send Messages")
            if perms.read_messages:   perm_list.append("Read Messages")
            if perms.connect:         perm_list.append("Connect (VC)")
            perm_str = ", ".join(perm_list) if perm_list else "No special permissions"

            await ctx.send(view=_cv2_fields(
                title="🎭 Verified Role Details",
                fields=[
                    ("Role Identity",
                     f"**Name:** {verified_role.mention}\n**ID:** `{verified_role.id}`\n"
                     f"**Colour:** `{hex_colour}`\n**Position:** {verified_role.position} / {len(ctx.guild.roles) - 1}"),
                    ("Members",
                     f"**Currently Holding Role:** {len(members_with_role)}\n"
                     f"**Auto-verified (total):** {auto_count}\n**Manually verified (total):** {manual_count}"),
                    ("Permissions", perm_str),
                    ("Bot Compatibility",
                     f"**Can Manage Role:** {'<:Lovebite_Tick:1575858735887159316> Yes' if hierarchy_ok else '<:crossout:1575858163004088370> No — bot role is too low'}\n"
                     f"**System Enabled:** {'<:Lovebite_Tick:1575858735887159316> Yes' if enabled else '<:crossout:1575858163004088370> No'}\n"
                     f"**Hoisted (shown separately):** {'Yes' if verified_role.hoist else 'No'}\n"
                     f"**Mentionable:** {'Yes' if verified_role.mentionable else 'No'}"),
                ],
                accent=verified_role.color.value or CV2_COLORS['primary'],
                footer=f"Checked at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"Error in role show: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))


async def setup(bot: commands.Bot):
    await bot.add_cog(Verification(bot))
    logger.info("Verification cog loaded successfully")