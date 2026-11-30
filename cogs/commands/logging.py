"""
AxioN Logging System
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Sapphire-styled Discord logging cog — no emoji, clean block-quote field style.

Embed format:
  Title
  Description line (contextual sentence)
  > Field Label : Value
  > Field Label : Value
  …
  footer • timestamp

Features:
  • Webhook delivery with per-guild custom avatar URL
  • Auto-cleanup when the bot is removed from a server
  • Audit-log enrichment (who did what, why)
  • Comprehensive coverage: messages, members, mod, channels, roles,
    guild, invites, voice, threads, stage, webhooks, scheduled events,
    integrations, and auto-mod rules
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timezone
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

if TYPE_CHECKING:
    pass

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
#  CONFIG                                                                     #
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

DB_FILE = "logging.db"

DEFAULT_WEBHOOK_AVATAR = (
    "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024https://cdn.discordapp.com/avatars/1576153981326069783/e5ddb80567a4892851f15751d32dd578.png?size=1024"
)

LOG_CHANNELS: dict[str, str] = {
    "channel-logs": "channel",
    "mod-logs":     "mod",
    "message-logs": "message",
    "role-logs":    "role",
    "guild-logs":   "guild",
    "invite-logs":  "invite",
    "webhook-logs": "webhook",
    "emoji-logs":   "emoji",
    "member-logs":  "member",
    "voice-logs":   "voice",
    "thread-logs":  "thread",
    "stage-logs":   "stage",
}

LOG_DISPLAY: dict[str, str] = {
    "channel": "AxioN | Channel Logs",
    "mod":     "AxioN | Mod Logs",
    "message": "AxioN | Message Logs",
    "role":    "AxioN | Role Logs",
    "guild":   "AxioN | Guild Logs",
    "invite":  "AxioN | Invite Logs",
    "webhook": "AxioN | Webhook Logs",
    "emoji":   "AxioN | Emoji Logs",
    "member":  "AxioN | Member Logs",
    "voice":   "AxioN | Voice Logs",
    "thread":  "AxioN | Thread Logs",
    "stage":   "AxioN | Stage Logs",
}

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
#  COLOR PALETTE  (Sapphire jewel tones)                                     #
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

C_CREATE = 0x23A55A   # Emerald green   – creation / join
C_DELETE = 0xF23F43   # Crimson red     – deletion / leave / ban
C_UPDATE = 0x5865F2   # Blurple         – edits / updates
C_MOD    = 0xEB459E   # Pink            – moderation actions
C_INFO   = 0x5B9BD5   # Sky blue        – informational / neutral
C_WARN   = 0xFAA81A   # Amber           – warnings
C_JOIN   = C_CREATE
C_LEAVE  = C_DELETE

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
#  SHARED HELPERS                                                             #
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime | None, style: str = "R") -> str:
    return discord.utils.format_dt(dt, style) if dt else "Unknown"


def _fmt_full(dt: datetime | None) -> str:
    if not dt:
        return "Unknown"
    return f"{discord.utils.format_dt(dt, 'F')} ({discord.utils.format_dt(dt, 'R')})"


def _avatar(entity) -> str | None:
    try:
        return entity.display_avatar.url
    except Exception:
        return None


def _trunc(text: str, limit: int = 1024) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "…"


def _perm_name(perm: str) -> str:
    return perm.replace("_", " ").title()


def _diff_permissions(
    before: discord.Permissions, after: discord.Permissions
) -> tuple[list[str], list[str]]:
    added, removed = [], []
    for name, value in after:
        if value and not getattr(before, name, False):
            added.append(_perm_name(name))
        elif not value and getattr(before, name, False):
            removed.append(_perm_name(name))
    return added, removed


async def _audit(
    guild: discord.Guild,
    action: discord.AuditLogAction,
    *,
    target_id: int | None = None,
    limit: int = 5,
) -> discord.AuditLogEntry | None:
    try:
        async for entry in guild.audit_logs(action=action, limit=limit):
            if target_id is None or (
                hasattr(entry.target, "id") and entry.target.id == target_id
            ):
                return entry
    except (discord.Forbidden, discord.HTTPException):
        pass
    return None


def _action_by(entry: discord.AuditLogEntry | None) -> str:
    if not entry:
        return "Unknown"
    return f"{entry.user.mention} — {entry.user}"


def _reason(entry: discord.AuditLogEntry | None) -> str:
    if entry and entry.reason:
        return entry.reason
    return "No reason provided"


# ── Sapphire-style embed builder ─────────────────────────────────────────── #

def _build_embed(title: str, color: int, description: str | None = None) -> discord.Embed:
    """
    Creates a base AxioN log embed.
    Fields should be added as single inline=False entries using the
    `> Label : Value` pattern for a clean Sapphire look.
    """
    embed = discord.Embed(title=title, color=color, description=description)
    embed.timestamp = _now()
    return embed


def _field(label: str, value: str) -> str:
    """Format a single block-quote field line."""
    return f"> **{label}** : {value}"


def _fields(*pairs: tuple[str, str]) -> str:
    """
    Merge multiple (label, value) pairs into a single block-quote description
    block, separated by newlines.  Use this instead of embed.add_field so the
    embed looks like the Sapphire reference style:

        > Channel : #general
        > Message ID : 1234567890
        > Content : hello world
    """
    return "\n".join(_field(label, value) for label, value in pairs if value)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
#  COG                                                                        #
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

class Logging(commands.Cog):
    """AxioN high-end Sapphire logging system."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.db_path = DB_FILE
        self._wh_cache: dict[int, discord.Webhook] = {}
        self._init_db()

    # ── Database ─────────────────────────────────────────────────────────── #

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS log_channels (
                    guild_id      INTEGER,
                    log_type      TEXT,
                    channel_id    INTEGER,
                    webhook_id    INTEGER,
                    webhook_token TEXT,
                    PRIMARY KEY (guild_id, log_type)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id   INTEGER PRIMARY KEY,
                    avatar_url TEXT,
                    enabled    INTEGER DEFAULT 1
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ignored_channels (
                    guild_id   INTEGER,
                    channel_id INTEGER,
                    PRIMARY KEY (guild_id, channel_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ignored_users (
                    guild_id INTEGER,
                    user_id  INTEGER,
                    PRIMARY KEY (guild_id, user_id)
                )
                """
            )
            cols = [r[1] for r in conn.execute("PRAGMA table_info(log_channels)")]
            for col, typedef in (
                ("webhook_id",    "INTEGER"),
                ("webhook_token", "TEXT"),
            ):
                if col not in cols:
                    conn.execute(f"ALTER TABLE log_channels ADD COLUMN {col} {typedef}")
            cols_settings = [r[1] for r in conn.execute("PRAGMA table_info(guild_settings)")]
            if "enabled" not in cols_settings:
                conn.execute("ALTER TABLE guild_settings ADD COLUMN enabled INTEGER DEFAULT 1")

    def _upsert_channel(self, guild_id, log_type, channel_id, wh_id, wh_token):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO log_channels VALUES (?,?,?,?,?)",
                (guild_id, log_type, channel_id, wh_id, wh_token),
            )

    def _get_row(self, guild_id, log_type):
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "SELECT channel_id, webhook_id, webhook_token "
                "FROM log_channels WHERE guild_id=? AND log_type=?",
                (guild_id, log_type),
            )
            return cur.fetchone()

    def _get_all_rows(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute(
                "SELECT channel_id, webhook_id, webhook_token FROM log_channels WHERE guild_id=?",
                (guild_id,),
            ).fetchall()

    def _delete_guild(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM log_channels     WHERE guild_id=?", (guild_id,))
            conn.execute("DELETE FROM guild_settings   WHERE guild_id=?", (guild_id,))
            conn.execute("DELETE FROM ignored_channels WHERE guild_id=?", (guild_id,))
            conn.execute("DELETE FROM ignored_users    WHERE guild_id=?", (guild_id,))

    def _set_avatar(self, guild_id, url):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO guild_settings (guild_id, avatar_url) VALUES (?,?)",
                (guild_id, url),
            )

    def _get_avatar(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT avatar_url FROM guild_settings WHERE guild_id=?", (guild_id,)
            ).fetchone()
        return row[0] if row and row[0] else DEFAULT_WEBHOOK_AVATAR

    def _is_enabled(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT enabled FROM guild_settings WHERE guild_id=?", (guild_id,)
            ).fetchone()
        return bool(row[0]) if row else True

    def _set_enabled(self, guild_id, enabled):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO guild_settings (guild_id, enabled) VALUES (?,?)",
                (guild_id, int(enabled)),
            )

    def _is_channel_ignored(self, guild_id, channel_id):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM ignored_channels WHERE guild_id=? AND channel_id=?",
                (guild_id, channel_id),
            ).fetchone()
        return bool(row)

    def _add_ignored_channel(self, guild_id, channel_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO ignored_channels VALUES (?,?)", (guild_id, channel_id))

    def _remove_ignored_channel(self, guild_id, channel_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM ignored_channels WHERE guild_id=? AND channel_id=?", (guild_id, channel_id))

    def _get_ignored_channels(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT channel_id FROM ignored_channels WHERE guild_id=?", (guild_id,)).fetchall()
        return [r[0] for r in rows]

    def _is_user_ignored(self, guild_id, user_id):
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM ignored_users WHERE guild_id=? AND user_id=?",
                (guild_id, user_id),
            ).fetchone()
        return bool(row)

    def _add_ignored_user(self, guild_id, user_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO ignored_users VALUES (?,?)", (guild_id, user_id))

    def _remove_ignored_user(self, guild_id, user_id):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM ignored_users WHERE guild_id=? AND user_id=?", (guild_id, user_id))

    def _get_ignored_users(self, guild_id):
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT user_id FROM ignored_users WHERE guild_id=?", (guild_id,)).fetchall()
        return [r[0] for r in rows]

    # ── Webhook helpers ───────────────────────────────────────────────────── #

    async def _get_webhook(self, guild_id, log_type):
        row = self._get_row(guild_id, log_type)
        if not row:
            return None
        channel_id, wh_id, wh_token = row
        if channel_id in self._wh_cache:
            return self._wh_cache[channel_id]
        if not wh_id or not wh_token:
            return None
        wh = discord.Webhook.partial(wh_id, wh_token, client=self.bot)
        self._wh_cache[channel_id] = wh
        return wh

    # ── Central send ──────────────────────────────────────────────────────── #

    async def send_log(self, guild: discord.Guild, log_type: str, embed: discord.Embed) -> None:
        if not self._is_enabled(guild.id):
            return
        if not embed.timestamp:
            embed.timestamp = _now()
        wh = await self._get_webhook(guild.id, log_type)
        if not wh:
            return
        avatar_url = self._get_avatar(guild.id)
        try:
            await wh.send(
                embed=embed,
                username=LOG_DISPLAY.get(log_type, "AxioN | Logger"),
                avatar_url=avatar_url or discord.utils.MISSING,
            )
        except discord.NotFound:
            row = self._get_row(guild.id, log_type)
            if row:
                self._wh_cache.pop(row[0], None)
        except (discord.Forbidden, discord.HTTPException):
            pass

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  COMMANDS                                                               #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.group(name="logging", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def logging(self, ctx: commands.Context) -> None:
        """AxioN logging system commands."""
        await ctx.send("Use logging setup, logging enable, logging disable, logging status, logging avatar <url>, logging channel <type> <#channel>, logging ignore, or logging remove.")

    @logging.command(name="setup")
    @commands.has_permissions(administrator=True)
    async def setup(self, ctx: commands.Context) -> None:
        """Creates the AxioN-Logging category with all log channels and webhooks."""
        guild = ctx.guild
        total = len(LOG_CHANNELS)
        done, failed = 0, []

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                embed_links=True,
                manage_webhooks=True,
                read_message_history=True,
            ),
        }

        category = discord.utils.get(guild.categories, name="AxioN-Logging")
        if not category:
            try:
                category = await guild.create_category("AxioN-Logging", overwrites=overwrites)
            except discord.HTTPException as e:
                return await ctx.send(f"Failed to create category: `{e}`")

        msg = await ctx.send(f"Setting up AxioN Logging… `0/{total}`")

        for ch_name, log_type in LOG_CHANNELS.items():
            try:
                channel = discord.utils.get(guild.channels, name=ch_name)
                if not channel:
                    channel = await guild.create_text_channel(name=ch_name, category=category, overwrites=overwrites)
                    await asyncio.sleep(1.0)
                elif channel.category_id != category.id:
                    await channel.edit(category=category, overwrites=overwrites)
                    await asyncio.sleep(0.5)

                wh_label = LOG_DISPLAY[log_type]
                try:
                    for old_wh in await channel.webhooks():
                        if old_wh.name == wh_label:
                            await old_wh.delete()
                            await asyncio.sleep(0.3)
                except (discord.Forbidden, discord.HTTPException):
                    pass

                wh = await channel.create_webhook(name=wh_label)
                self._wh_cache[channel.id] = wh
                self._upsert_channel(guild.id, log_type, channel.id, wh.id, wh.token)

                done += 1
                await msg.edit(content=f"Setting up… `{done}/{total}` — #{ch_name}")
                await asyncio.sleep(1.5)

            except discord.HTTPException as e:
                failed.append(f"#{ch_name} — HTTP {e.status}: {e.text}")
                done += 1
                await msg.edit(content=f"Setting up… `{done}/{total}` — #{ch_name} failed")
                await asyncio.sleep(2.0)

        if failed:
            await msg.edit(
                content=(
                    f"AxioN Logging active — `{total - len(failed)}/{total}` channels configured.\n"
                    f"Failed:\n" + "\n".join(failed)
                )
            )
        else:
            await msg.edit(
                content=(
                    f"AxioN Logging is now active. All `{total}` log channels and webhooks are configured.\n"
                    f"Set a custom webhook avatar with `logging avatar <image url>`"
                )
            )

    @logging.command(name="remove")
    @commands.has_permissions(administrator=True)
    async def remove(self, ctx: commands.Context) -> None:
        """Deletes all AxioN log webhooks, channels, and the category."""
        guild = ctx.guild
        rows = self._get_all_rows(guild.id)
        for channel_id, wh_id, wh_token in rows:
            if wh_id and wh_token:
                try:
                    await discord.Webhook.partial(wh_id, wh_token, client=self.bot).delete()
                except Exception:
                    pass
            self._wh_cache.pop(channel_id, None)
        self._delete_guild(guild.id)
        category = discord.utils.get(guild.categories, name="AxioN-Logging")
        if category:
            for ch in category.channels:
                try:
                    await ch.delete()
                except Exception:
                    pass
            try:
                await category.delete()
            except Exception:
                pass
        await ctx.send("AxioN Logging removed. All channels, webhooks, and data have been cleaned up.")

    @logging.command(name="avatar")
    @commands.has_permissions(administrator=True)
    async def avatar(self, ctx: commands.Context, url: str) -> None:
        """Sets a custom avatar URL for AxioN log webhooks."""
        if not url.startswith(("http://", "https://")):
            return await ctx.send("Please provide a valid image URL starting with `http://` or `https://`.")
        self._set_avatar(ctx.guild.id, url)
        self._wh_cache.clear()
        await ctx.send(f"Webhook avatar updated. All AxioN log posts will now use that image.\n{url}")

    @logging.command(name="enable")
    @commands.has_permissions(administrator=True)
    async def enable(self, ctx: commands.Context) -> None:
        """Enable logging for this server."""
        self._set_enabled(ctx.guild.id, True)
        await ctx.send("Logging has been enabled.")

    @logging.command(name="disable")
    @commands.has_permissions(administrator=True)
    async def disable(self, ctx: commands.Context) -> None:
        """Disable logging for this server."""
        self._set_enabled(ctx.guild.id, False)
        await ctx.send("Logging has been disabled.")

    @logging.command(name="status")
    @commands.has_permissions(administrator=True)
    async def status(self, ctx: commands.Context) -> None:
        """Shows the current logging configuration for this server."""
        guild   = ctx.guild
        avatar  = self._get_avatar(guild.id)
        enabled = self._is_enabled(guild.id)
        ignored_channels = self._get_ignored_channels(guild.id)
        ignored_users    = self._get_ignored_users(guild.id)

        lines = []
        for ch_name, log_type in LOG_CHANNELS.items():
            row = self._get_row(guild.id, log_type)
            if row:
                channel_id, _, _ = row
                ch = guild.get_channel(channel_id)
                status_val = f"<#{channel_id}>" if ch else f"#{ch_name} (channel missing)"
            else:
                status_val = "Not configured"
            lines.append(_field(LOG_DISPLAY[log_type], status_val))

        desc = _fields(
            ("Status",          "Enabled" if enabled else "Disabled"),
            ("Avatar",          avatar if avatar != DEFAULT_WEBHOOK_AVATAR else "Default"),
            ("Ignored Channels", ", ".join(f"<#{c}>" for c in ignored_channels) or "None"),
            ("Ignored Users",    ", ".join(f"<@{u}>" for u in ignored_users) or "None"),
        ) + "\n\n**Log Channels**\n" + "\n".join(lines)

        embed = _build_embed("AxioN Logging Status", C_INFO, desc)
        embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
        embed.set_footer(text=f"Guild ID: {guild.id} • Run logging setup to reconfigure")
        await ctx.send(embed=embed)

    @logging.command(name="channel")
    @commands.has_permissions(administrator=True)
    async def set_channel(self, ctx: commands.Context, log_type: str, channel: discord.TextChannel) -> None:
        """Set a custom channel for a specific log type."""
        if log_type not in LOG_CHANNELS.values():
            await ctx.send(f"Invalid log type. Available: {', '.join(LOG_CHANNELS.values())}")
            return
        wh_label = LOG_DISPLAY[log_type]
        try:
            for old_wh in await channel.webhooks():
                if old_wh.name == wh_label:
                    await old_wh.delete()
            wh = await channel.create_webhook(name=wh_label)
            self._wh_cache[channel.id] = wh
            self._upsert_channel(ctx.guild.id, log_type, channel.id, wh.id, wh.token)
            await ctx.send(f"Log channel for `{log_type}` set to {channel.mention}.")
        except discord.HTTPException as e:
            await ctx.send(f"Failed to create webhook: {e}")

    # ── Ignore subcommands ────────────────────────────────────────────────── #

    @logging.group(name="ignore", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def ignore(self, ctx: commands.Context) -> None:
        await ctx.send("Use logging ignore channel add/remove <channel> or logging ignore user add/remove <user> or logging ignore list.")

    @ignore.group(name="channel", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def ignore_channel(self, ctx: commands.Context) -> None:
        await ctx.send("Use logging ignore channel add <channel> or logging ignore channel remove <channel>.")

    @ignore_channel.command(name="add")
    @commands.has_permissions(administrator=True)
    async def ignore_channel_add(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
        if self._is_channel_ignored(ctx.guild.id, channel.id):
            await ctx.send(f"{channel.mention} is already ignored.")
        else:
            self._add_ignored_channel(ctx.guild.id, channel.id)
            await ctx.send(f"{channel.mention} added to ignore list.")

    @ignore_channel.command(name="remove")
    @commands.has_permissions(administrator=True)
    async def ignore_channel_remove(self, ctx: commands.Context, channel: discord.TextChannel) -> None:
        if not self._is_channel_ignored(ctx.guild.id, channel.id):
            await ctx.send(f"{channel.mention} is not ignored.")
        else:
            self._remove_ignored_channel(ctx.guild.id, channel.id)
            await ctx.send(f"{channel.mention} removed from ignore list.")

    @ignore.group(name="user", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def ignore_user(self, ctx: commands.Context) -> None:
        await ctx.send("Use logging ignore user add <user> or logging ignore user remove <user>.")

    @ignore_user.command(name="add")
    @commands.has_permissions(administrator=True)
    async def ignore_user_add(self, ctx: commands.Context, user: discord.User) -> None:
        if self._is_user_ignored(ctx.guild.id, user.id):
            await ctx.send(f"{user.mention} is already ignored.")
        else:
            self._add_ignored_user(ctx.guild.id, user.id)
            await ctx.send(f"{user.mention} added to ignore list.")

    @ignore_user.command(name="remove")
    @commands.has_permissions(administrator=True)
    async def ignore_user_remove(self, ctx: commands.Context, user: discord.User) -> None:
        if not self._is_user_ignored(ctx.guild.id, user.id):
            await ctx.send(f"{user.mention} is not ignored.")
        else:
            self._remove_ignored_user(ctx.guild.id, user.id)
            await ctx.send(f"{user.mention} removed from ignore list.")

    @ignore.command(name="list")
    @commands.has_permissions(administrator=True)
    async def ignore_list(self, ctx: commands.Context) -> None:
        ic = self._get_ignored_channels(ctx.guild.id)
        iu = self._get_ignored_users(ctx.guild.id)
        desc = _fields(
            ("Ignored Channels", ", ".join(f"<#{c}>" for c in ic) or "None"),
            ("Ignored Users",    ", ".join(f"<@{u}>" for u in iu) or "None"),
        )
        embed = _build_embed("Ignored Channels and Users", C_INFO, desc)
        embed.set_footer(text=f"Guild ID: {ctx.guild.id}")
        await ctx.send(embed=embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  BOT REMOVAL                                                            #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_guild_remove(self, guild: discord.Guild) -> None:
        rows = self._get_all_rows(guild.id)
        for channel_id, _, _ in rows:
            self._wh_cache.pop(channel_id, None)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  MESSAGE EVENTS                                                         #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if not message.guild or message.author.bot:
            return
        if self._is_channel_ignored(message.guild.id, message.channel.id):
            return
        if self._is_user_ignored(message.guild.id, message.author.id):
            return

        content = message.content or "*No text content*"

        pairs: list[tuple[str, str]] = [
            ("Author",         f"{message.author.mention} — {message.author}"),
            ("Channel",        message.channel.mention),
            ("Message ID",     f"`{message.id}`"),
            ("Message Content", _trunc(content, 900)),
            ("Originally Sent", _fmt_full(message.created_at)),
            ("Deleted",        _fmt(_now())),
        ]

        if message.attachments:
            attach_text = ", ".join(
                f"`{a.filename}`" for a in message.attachments
            )
            pairs.append((f"Attachments ({len(message.attachments)})", attach_text))

        embed = _build_embed(
            "Message Deleted",
            C_DELETE,
            f"A message sent by {message.author.mention} — {message.author} was deleted in {message.channel.mention}\n\n"
            + _fields(*pairs),
        )
        embed.set_author(name=str(message.author), icon_url=_avatar(message.author))
        embed.set_footer(text=f"Message ID: {message.id} • User ID: {message.author.id}")
        await self.send_log(message.guild, "message", embed)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent) -> None:
        if payload.cached_message:
            return  # handled by on_message_delete

        guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
        if not guild:
            return

        embed = _build_embed(
            "Message Deleted",
            C_DELETE,
            "An old message was deleted. No content available — it wasn't in the cache.\n\n"
            + _fields(
                ("Channel",    f"<#{payload.channel_id}>"),
                ("Message ID", f"`{payload.message_id}`"),
            ),
        )
        embed.set_footer(text=f"Guild ID: {guild.id}")
        await self.send_log(guild, "message", embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if not before.guild or before.author.bot:
            return
        if self._is_channel_ignored(before.guild.id, before.channel.id):
            return
        if self._is_user_ignored(before.guild.id, before.author.id):
            return

        # Pin update
        if before.pinned != after.pinned:
            action = "Message Pinned" if after.pinned else "Message Unpinned"
            embed = _build_embed(
                action,
                C_INFO,
                f"A message in {before.channel.mention} was {'pinned' if after.pinned else 'unpinned'}.\n\n"
                + _fields(
                    ("Channel",    before.channel.mention),
                    ("Message ID", f"`{before.id}`"),
                    ("Jump",       f"[Click here]({after.jump_url})"),
                ),
            )
            embed.set_footer(text=f"Message ID: {before.id}")
            await self.send_log(before.guild, "message", embed)
            return

        if before.content == after.content:
            return

        embed = _build_embed(
            "Message Edited",
            C_UPDATE,
            f"A message by {before.author.mention} — {before.author} was edited in {before.channel.mention}\n\n"
            + _fields(
                ("Author",     f"{before.author.mention} — {before.author.id}"),
                ("Channel",    before.channel.mention),
                ("Message ID", f"`{before.id}`"),
                ("Before",     _trunc(before.content or "*empty*", 700)),
                ("After",      _trunc(after.content  or "*empty*", 700)),
                ("Jump",       f"[Click here]({after.jump_url})"),
            ),
        )
        embed.set_author(name=str(before.author), icon_url=_avatar(before.author))
        embed.set_footer(text=f"Message ID: {before.id} • User ID: {before.author.id}")
        await self.send_log(before.guild, "message", embed)

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]) -> None:
        if not messages or not messages[0].guild:
            return
        guild   = messages[0].guild
        channel = messages[0].channel
        if self._is_channel_ignored(guild.id, channel.id):
            return
        entry = await _audit(guild, discord.AuditLogAction.message_bulk_delete)

        pairs: list[tuple[str, str]] = [
            ("Channel", channel.mention),
            ("Count",   f"`{len(messages)}`"),
        ]
        if entry:
            pairs.append(("Deleted By", _action_by(entry)))

        embed = _build_embed(
            "Bulk Message Deletion",
            C_DELETE,
            f"`{len(messages)}` messages were deleted at once in {channel.mention}\n\n"
            + _fields(*pairs),
        )
        embed.set_footer(text=f"Guild ID: {guild.id}")
        await self.send_log(guild, "message", embed)

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent) -> None:
        guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
        if not guild:
            return
        total    = len(payload.message_ids)
        cached   = len(payload.cached_messages)
        uncached = total - cached

        embed = _build_embed(
            "Bulk Message Deletion (Raw)",
            C_DELETE,
            f"`{total}` messages were wiped from <#{payload.channel_id}>\n\n"
            + _fields(
                ("Channel",       f"<#{payload.channel_id}>"),
                ("Total Deleted", f"`{total}`"),
                ("Cached",        f"`{cached}`"),
                ("Uncached",      f"`{uncached}`"),
            ),
        )
        embed.set_footer(text=f"Guild ID: {guild.id}")
        await self.send_log(guild, "message", embed)

    @commands.Cog.listener()
    async def on_guild_channel_pins_update(
        self, channel: discord.TextChannel, last_pin: datetime | None
    ) -> None:
        embed = _build_embed(
            "Channel Pins Updated",
            C_INFO,
            f"The pinned messages in {channel.mention} were changed.\n\n"
            + _fields(
                ("Channel",  channel.mention),
                ("Last Pin", _fmt_full(last_pin) if last_pin else "All pins removed"),
            ),
        )
        embed.set_footer(text=f"Channel ID: {channel.id}")
        await self.send_log(channel.guild, "message", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  MEMBER EVENTS                                                          #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self._is_user_ignored(member.guild.id, member.id):
            return
        age = _now() - member.created_at.replace(tzinfo=timezone.utc)
        new_flag = f"Account is only `{age.days}` day(s) old — possible alt." if age.days < 7 else None

        pairs: list[tuple[str, str]] = [
            ("User",           f"{member.mention} - {member.name}"),
            ("Account Created", _fmt_full(member.created_at)),
            ("Member Count",   f"`{member.guild.member_count}`"),
        ]
        if new_flag:
            pairs.append(("New Account Warning", new_flag))

        embed = _build_embed(
            "Member Joined",
            C_JOIN,
            f"**{member}** joined the server.\n\n" + _fields(*pairs),
        )
        embed.set_author(name=str(member), icon_url=_avatar(member))
        embed.set_thumbnail(url=_avatar(member))
        embed.set_footer(text=f"User ID: {member.id}")
        await self.send_log(member.guild, "member", embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if self._is_user_ignored(member.guild.id, member.id):
            return
        guild = member.guild
        await asyncio.sleep(0.7)

        entry = await _audit(guild, discord.AuditLogAction.kick, target_id=member.id)
        if entry and (_now() - entry.created_at.replace(tzinfo=timezone.utc)).total_seconds() < 10:
            embed = _build_embed(
                "Member Kicked",
                C_MOD,
                f"**{member}** was kicked from the server.\n\n"
                + _fields(
                    ("User",       f"{member.mention} - {member.name}"),
                    ("Kicked By",  _action_by(entry)),
                    ("Reason",     _reason(entry)),
                ),
            )
            embed.set_author(name=str(member), icon_url=_avatar(member))
            embed.set_thumbnail(url=_avatar(member))
            embed.set_footer(text=f"User ID: {member.id}")
            await self.send_log(guild, "mod", embed)
            return

        roles = [r.mention for r in member.roles if r != guild.default_role]
        pairs: list[tuple[str, str]] = [
            ("User",         f"{member.mention} - {member.name}"),
            ("Member Count", f"`{guild.member_count}`"),
            ("Joined At",    _fmt_full(member.joined_at) if member.joined_at else "Unknown"),
        ]
        if roles:
            pairs.append((f"Roles ({len(roles)})", _trunc(" ".join(roles), 900)))

        embed = _build_embed(
            "Member Left",
            C_LEAVE,
            f"**{member}** left the server.\n\n" + _fields(*pairs),
        )
        embed.set_author(name=str(member), icon_url=_avatar(member))
        embed.set_thumbnail(url=_avatar(member))
        embed.set_footer(text=f"User ID: {member.id}")
        await self.send_log(guild, "member", embed)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        changes: list[tuple[str, str]] = []

        if before.nick != after.nick:
            changes.append(("Nickname — Before", before.nick or "*(none)*"))
            changes.append(("Nickname — After",  after.nick  or "*(none)*"))

        added_roles   = [r for r in after.roles  if r not in before.roles]
        removed_roles = [r for r in before.roles if r not in after.roles]
        if added_roles:
            changes.append(("Roles Added",   " ".join(r.mention for r in added_roles)))
        if removed_roles:
            changes.append(("Roles Removed", " ".join(r.mention for r in removed_roles)))

        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until:
                changes.append(("Timed Out Until", _fmt_full(after.timed_out_until)))
            else:
                changes.append(("Timeout", "Timeout was lifted."))

        if before.guild_avatar != after.guild_avatar:
            changes.append(("Server Avatar", "Updated"))

        if not changes:
            return

        entry = await _audit(after.guild, discord.AuditLogAction.member_update, target_id=after.id)

        embed = _build_embed(
            "Member Updated",
            C_UPDATE,
            f"**{after}**'s profile was changed.\n\n"
            + _fields(
                ("Member",     f"{after.mention} - {after.name}"),
                ("Changed By", _action_by(entry)),
            )
            + "\n" + _fields(*changes),
        )
        embed.set_author(name=str(after), icon_url=_avatar(after))
        embed.set_thumbnail(url=_avatar(after))
        embed.set_footer(text=f"User ID: {after.id}")
        await self.send_log(after.guild, "member", embed)

    @commands.Cog.listener()
    async def on_user_update(self, before: discord.User, after: discord.User) -> None:
        changes: list[tuple[str, str]] = []
        if before.name          != after.name:          changes += [("Username — Before", before.name),          ("Username — After", after.name)]
        if before.discriminator != after.discriminator: changes += [("Discriminator — Before", before.discriminator), ("Discriminator — After", after.discriminator)]
        if before.avatar        != after.avatar:        changes.append(("Global Avatar", "Updated"))
        if not changes:
            return

        for guild in self.bot.guilds:
            if not guild.get_member(after.id):
                continue
            embed = _build_embed(
                "User Profile Updated",
                C_INFO,
                f"**{after}** updated their global Discord profile.\n\n"
                + _fields(("User", f"{after.mention} — {after.id}"))
                + "\n" + _fields(*changes),
            )
            embed.set_author(name=str(after), icon_url=_avatar(after))
            embed.set_thumbnail(url=_avatar(after))
            embed.set_footer(text=f"User ID: {after.id}")
            await self.send_log(guild, "member", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  MODERATION EVENTS                                                      #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        entry = await _audit(guild, discord.AuditLogAction.ban, target_id=user.id)
        embed = _build_embed(
            "Member Banned",
            C_MOD,
            f"**{user}** was permanently banned from the server.\n\n"
            + _fields(
                ("Banned User", f"{user.mention} - {user.name}"),
                ("Banned By",   _action_by(entry)),
                ("Reason",      _reason(entry)),
            ),
        )
        embed.set_author(name=str(user), icon_url=_avatar(user))
        embed.set_thumbnail(url=_avatar(user))
        embed.set_footer(text=f"User ID: {user.id}")
        await self.send_log(guild, "mod", embed)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        entry = await _audit(guild, discord.AuditLogAction.unban, target_id=user.id)
        pairs: list[tuple[str, str]] = [
            ("Unbanned User", f"{user.mention} - {user.name}"),
            ("Unbanned By",   _action_by(entry)),
        ]
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Member Unbanned",
            C_JOIN,
            f"**{user}** was unbanned and may rejoin the server.\n\n" + _fields(*pairs),
        )
        embed.set_author(name=str(user), icon_url=_avatar(user))
        embed.set_thumbnail(url=_avatar(user))
        embed.set_footer(text=f"User ID: {user.id}")
        await self.send_log(guild, "mod", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  CHANNEL EVENTS                                                         #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        entry   = await _audit(channel.guild, discord.AuditLogAction.channel_create)
        ch_type = str(channel.type).replace("_", " ").title()

        pairs: list[tuple[str, str]] = [
            ("Channel",    channel.mention if hasattr(channel, "mention") else f"#{channel.name}"),
            ("Type",       ch_type),
            ("Created By", _action_by(entry)),
        ]
        if hasattr(channel, "category") and channel.category:
            pairs.append(("Category", channel.category.name))
        if hasattr(channel, "topic") and channel.topic:
            pairs.append(("Topic", _trunc(channel.topic, 512)))
        if hasattr(channel, "slowmode_delay") and channel.slowmode_delay:
            pairs.append(("Slowmode", f"`{channel.slowmode_delay}s`"))
        if hasattr(channel, "nsfw") and channel.nsfw:
            pairs.append(("NSFW", "`Yes`"))
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Channel Created",
            C_CREATE,
            f"A new **{ch_type}** channel was created.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Channel ID: {channel.id}")
        await self.send_log(channel.guild, "channel", embed)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        entry   = await _audit(channel.guild, discord.AuditLogAction.channel_delete)
        ch_type = str(channel.type).replace("_", " ").title()

        pairs: list[tuple[str, str]] = [
            ("Channel",    f"#{channel.name}"),
            ("Type",       ch_type),
            ("Deleted By", _action_by(entry)),
        ]
        if hasattr(channel, "category") and channel.category:
            pairs.append(("Category", channel.category.name))
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Channel Deleted",
            C_DELETE,
            f"A **{ch_type}** channel was permanently deleted.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Channel ID: {channel.id}")
        await self.send_log(channel.guild, "channel", embed)

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        changes: list[tuple[str, str]] = []

        if before.name != after.name:
            changes += [("Name — Before", f"`{before.name}`"), ("Name — After", f"`{after.name}`")]
        if hasattr(before, "topic") and before.topic != after.topic:
            changes += [("Topic — Before", before.topic or "*(none)*"), ("Topic — After", after.topic or "*(none)*")]
        if hasattr(before, "slowmode_delay") and before.slowmode_delay != after.slowmode_delay:
            changes += [("Slowmode — Before", f"`{before.slowmode_delay}s`"), ("Slowmode — After", f"`{after.slowmode_delay}s`")]
        if hasattr(before, "nsfw") and before.nsfw != after.nsfw:
            changes += [("NSFW — Before", str(before.nsfw)), ("NSFW — After", str(after.nsfw))]
        if hasattr(before, "bitrate") and before.bitrate != after.bitrate:
            changes += [("Bitrate — Before", f"`{before.bitrate // 1000}kbps`"), ("Bitrate — After", f"`{after.bitrate // 1000}kbps`")]
        if hasattr(before, "user_limit") and before.user_limit != after.user_limit:
            changes += [
                ("User Limit — Before", f"`{before.user_limit or 'Unlimited'}`"),
                ("User Limit — After",  f"`{after.user_limit  or 'Unlimited'}`"),
            ]

        perm_lines = []
        all_targets = set(before.overwrites) | set(after.overwrites)
        for target in all_targets:
            bef_ow = before.overwrites.get(target, discord.PermissionOverwrite())
            aft_ow = after.overwrites.get(target,  discord.PermissionOverwrite())
            if bef_ow == aft_ow:
                continue
            bef_p = discord.Permissions(**{k: v for k, v in bef_ow if v is True})
            aft_p = discord.Permissions(**{k: v for k, v in aft_ow if v is True})
            added, removed = _diff_permissions(bef_p, aft_p)
            label = f"@{getattr(target, 'display_name', getattr(target, 'name', str(target)))}"
            if added:   perm_lines.append(f"{label} gained: {', '.join(added)}")
            if removed: perm_lines.append(f"{label} lost: {', '.join(removed)}")
        if perm_lines:
            changes.append(("Permission Overwrites", "\n".join(perm_lines)))

        if not changes:
            return

        entry = await _audit(after.guild, discord.AuditLogAction.channel_update)
        ch_mention = after.mention if hasattr(after, "mention") else f"#{after.name}"

        pairs: list[tuple[str, str]] = [
            ("Channel",    ch_mention),
            ("Updated By", _action_by(entry)),
        ]
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Channel Updated",
            C_UPDATE,
            f"The channel {ch_mention} was modified.\n\n"
            + _fields(*pairs) + "\n" + _fields(*changes),
        )
        embed.set_footer(text=f"Channel ID: {after.id}")
        await self.send_log(after.guild, "channel", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  ROLE EVENTS                                                            #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        entry = await _audit(role.guild, discord.AuditLogAction.role_create)
        pairs: list[tuple[str, str]] = [
            ("Role",        role.mention),
            ("Color",       str(role.color)),
            ("Created By",  _action_by(entry)),
            ("Hoisted",     "`Yes`" if role.hoist else "`No`"),
            ("Mentionable", "`Yes`" if role.mentionable else "`No`"),
            ("Position",    f"`{role.position}`"),
        ]
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Role Created",
            C_CREATE,
            f"A new role was added to the server.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Role ID: {role.id}")
        await self.send_log(role.guild, "role", embed)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        entry = await _audit(role.guild, discord.AuditLogAction.role_delete)
        pairs: list[tuple[str, str]] = [
            ("Role Name",  f"`{role.name}`"),
            ("Color",      str(role.color)),
            ("Deleted By", _action_by(entry)),
            ("Position",   f"`{role.position}`"),
        ]
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Role Deleted",
            C_DELETE,
            f"A role was permanently removed from the server.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Role ID: {role.id}")
        await self.send_log(role.guild, "role", embed)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        changes: list[tuple[str, str]] = []

        if before.name        != after.name:        changes += [("Name — Before",        before.name),             ("Name — After",        after.name)]
        if before.color       != after.color:       changes += [("Color — Before",       str(before.color)),       ("Color — After",       str(after.color))]
        if before.hoist       != after.hoist:       changes += [("Hoisted — Before",     str(before.hoist)),       ("Hoisted — After",     str(after.hoist))]
        if before.mentionable != after.mentionable: changes += [("Mentionable — Before", str(before.mentionable)), ("Mentionable — After", str(after.mentionable))]
        if before.position    != after.position:    changes += [("Position — Before",    f"`{before.position}`"),  ("Position — After",    f"`{after.position}`")]

        if before.permissions != after.permissions:
            added, removed = _diff_permissions(before.permissions, after.permissions)
            if added:   changes.append(("Permissions Added",   ", ".join(added)))
            if removed: changes.append(("Permissions Removed", ", ".join(removed)))

        if not changes:
            return

        entry = await _audit(after.guild, discord.AuditLogAction.role_update, target_id=after.id)
        pairs: list[tuple[str, str]] = [
            ("Role",       after.mention),
            ("Updated By", _action_by(entry)),
        ]
        if entry and entry.reason:
            pairs.append(("Reason", entry.reason))

        embed = _build_embed(
            "Role Updated",
            C_UPDATE,
            f"The role **{after.name}** was modified.\n\n"
            + _fields(*pairs) + "\n" + _fields(*changes),
        )
        embed.set_footer(text=f"Role ID: {after.id}")
        await self.send_log(after.guild, "role", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  GUILD EVENTS                                                           #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild) -> None:
        changes: list[tuple[str, str]] = []

        if before.name               != after.name:               changes += [("Name — Before",               before.name),                         ("Name — After",               after.name)]
        if before.icon               != after.icon:               changes.append(("Icon",               "Changed"))
        if before.banner             != after.banner:             changes.append(("Banner",             "Changed"))
        if before.splash             != after.splash:             changes.append(("Invite Splash",      "Changed"))
        if before.owner_id           != after.owner_id:           changes += [("Owner — Before", f"<@{before.owner_id}>"), ("Owner — After", f"<@{after.owner_id}>")]
        if before.verification_level != after.verification_level: changes += [("Verification — Before", str(before.verification_level)), ("Verification — After", str(after.verification_level))]
        if before.explicit_content_filter != after.explicit_content_filter:
            changes += [("Explicit Filter — Before", str(before.explicit_content_filter)), ("Explicit Filter — After", str(after.explicit_content_filter))]
        if before.default_notifications != after.default_notifications:
            changes += [("Notifications — Before", str(before.default_notifications)), ("Notifications — After", str(after.default_notifications))]
        if before.mfa_level != after.mfa_level:
            changes += [("2FA Level — Before", str(before.mfa_level)), ("2FA Level — After", str(after.mfa_level))]

        if not changes:
            return

        entry = await _audit(after, discord.AuditLogAction.guild_update)

        embed = _build_embed(
            "Server Updated",
            C_UPDATE,
            f"The server **{after.name}** settings were changed.\n\n"
            + _fields(("Updated By", _action_by(entry))) + "\n"
            + _fields(*changes),
        )
        embed.set_thumbnail(url=after.icon.url if after.icon else None)
        embed.set_footer(text=f"Guild ID: {after.id}")
        await self.send_log(after, "guild", embed)

    @commands.Cog.listener()
    async def on_guild_emojis_update(
        self,
        guild: discord.Guild,
        before: list[discord.Emoji],
        after: list[discord.Emoji],
    ) -> None:
        added   = [e for e in after  if e not in before]
        removed = [e for e in before if e not in after]
        updated = [e for e in after  if e in before and e.name != next((b.name for b in before if b.id == e.id), e.name)]

        for emoji in added:
            entry = await _audit(guild, discord.AuditLogAction.emoji_create)
            embed = _build_embed(
                "Emoji Created",
                C_CREATE,
                f"A new emoji was added to the server.\n\n"
                + _fields(
                    ("Emoji",    f"{emoji} — `:{emoji.name}:`"),
                    ("ID",       f"`{emoji.id}`"),
                    ("Added By", _action_by(entry)),
                    ("Animated", "`Yes`" if emoji.animated else "`No`"),
                ),
            )
            embed.set_thumbnail(url=emoji.url)
            embed.set_footer(text=f"Emoji ID: {emoji.id}")
            await self.send_log(guild, "emoji", embed)

        for emoji in removed:
            entry = await _audit(guild, discord.AuditLogAction.emoji_delete)
            embed = _build_embed(
                "Emoji Deleted",
                C_DELETE,
                f"An emoji was removed from the server.\n\n"
                + _fields(
                    ("Name",       f"`:{emoji.name}:`"),
                    ("ID",         f"`{emoji.id}`"),
                    ("Removed By", _action_by(entry)),
                ),
            )
            embed.set_footer(text=f"Emoji ID: {emoji.id}")
            await self.send_log(guild, "emoji", embed)

        for emoji in updated:
            old_name = next((b.name for b in before if b.id == emoji.id), "?")
            entry = await _audit(guild, discord.AuditLogAction.emoji_update)
            embed = _build_embed(
                "Emoji Renamed",
                C_UPDATE,
                f"An emoji was renamed.\n\n"
                + _fields(
                    ("Before",     f"`:{old_name}:`"),
                    ("After",      f"`:{emoji.name}:`"),
                    ("Updated By", _action_by(entry)),
                ),
            )
            embed.set_thumbnail(url=emoji.url)
            embed.set_footer(text=f"Emoji ID: {emoji.id}")
            await self.send_log(guild, "emoji", embed)

    @commands.Cog.listener()
    async def on_guild_stickers_update(
        self,
        guild: discord.Guild,
        before: list[discord.GuildSticker],
        after: list[discord.GuildSticker],
    ) -> None:
        added   = [s for s in after  if s not in before]
        removed = [s for s in before if s not in after]

        for s in added:
            embed = _build_embed(
                "Sticker Created",
                C_CREATE,
                f"A new sticker was added to the server.\n\n"
                + _fields(
                    ("Name",        s.name),
                    ("Description", s.description or "*(none)*"),
                ),
            )
            embed.set_footer(text=f"Sticker ID: {s.id}")
            await self.send_log(guild, "emoji", embed)

        for s in removed:
            embed = _build_embed(
                "Sticker Deleted",
                C_DELETE,
                f"A sticker was removed from the server.\n\n" + _fields(("Name", s.name)),
            )
            embed.set_footer(text=f"Sticker ID: {s.id}")
            await self.send_log(guild, "emoji", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  INVITE EVENTS                                                          #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        embed = _build_embed(
            "Invite Created",
            C_CREATE,
            f"A new invite link was generated.\n\n"
            + _fields(
                ("Channel",    invite.channel.mention if invite.channel else "Unknown"),
                ("Code",       f"`discord.gg/{invite.code}`"),
                ("Created By", invite.inviter.mention if invite.inviter else "System"),
                ("Max Uses",   f"`{invite.max_uses}`" if invite.max_uses else "`Unlimited`"),
                ("Expires",    _fmt(invite.expires_at, "F") if invite.expires_at else "`Never`"),
                ("Max Age",    f"`{invite.max_age}s`" if invite.max_age else "`Permanent`"),
                ("Temporary",  "`Yes`" if invite.temporary else "`No`"),
            ),
        )
        embed.set_footer(text=f"Code: {invite.code}")
        await self.send_log(invite.guild, "invite", embed)

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        embed = _build_embed(
            "Invite Deleted",
            C_DELETE,
            f"An invite link was removed or expired.\n\n"
            + _fields(
                ("Code",    f"`{invite.code}`"),
                ("Channel", invite.channel.mention if invite.channel else "Unknown"),
            ),
        )
        embed.set_footer(text=f"Code: {invite.code}")
        await self.send_log(invite.guild, "invite", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  VOICE EVENTS                                                           #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after:  discord.VoiceState,
    ) -> None:
        def _vc_count(ch) -> str:
            if not ch:
                return "—"
            lim = f"/{ch.user_limit}" if ch.user_limit else ""
            return f"`{len(ch.members)}{lim}`"

        embed: discord.Embed | None = None

        if before.channel is None and after.channel is not None:
            embed = _build_embed(
                "Joined Voice Channel",
                C_JOIN,
                f"**{member}** joined a voice channel.\n\n"
                + _fields(
                    ("Member",    f"{member.mention} - {member.name}"),
                    ("Channel",   after.channel.mention),
                    ("Users Now", _vc_count(after.channel)),
                ),
            )

        elif before.channel is not None and after.channel is None:
            embed = _build_embed(
                "Left Voice Channel",
                C_LEAVE,
                f"**{member}** left a voice channel.\n\n"
                + _fields(
                    ("Member",     f"{member.mention} - {member.name}"),
                    ("Channel",    before.channel.mention),
                    ("Users Left", _vc_count(before.channel)),
                ),
            )

        elif before.channel != after.channel:
            embed = _build_embed(
                "Moved Voice Channel",
                C_UPDATE,
                f"**{member}** was moved to a different voice channel.\n\n"
                + _fields(
                    ("Member", f"{member.mention} - {member.name}"),
                    ("From",   before.channel.mention),
                    ("To",     after.channel.mention),
                ),
            )

        elif before.self_mute != after.self_mute:
            state = "Self-Muted" if after.self_mute else "Self-Unmuted"
            embed = _build_embed(
                f"Member {state}",
                C_INFO,
                f"**{member}** toggled their microphone.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Channel", after.channel.mention if after.channel else "—"),
                    ("State",   state),
                ),
            )

        elif before.self_deaf != after.self_deaf:
            state = "Self-Deafened" if after.self_deaf else "Self-Undeafened"
            embed = _build_embed(
                f"Member {state}",
                C_INFO,
                f"**{member}** toggled their audio.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Channel", after.channel.mention if after.channel else "—"),
                    ("State",   state),
                ),
            )

        elif before.mute != after.mute:
            await asyncio.sleep(0.5)
            entry = await _audit(member.guild, discord.AuditLogAction.member_update, target_id=member.id)
            state = "Server-Muted" if after.mute else "Server-Unmuted"
            embed = _build_embed(
                f"Member {state}",
                C_WARN,
                f"**{member}** was server-muted by a moderator.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Done By", _action_by(entry)),
                    ("Channel", after.channel.mention if after.channel else "—"),
                ),
            )

        elif before.deaf != after.deaf:
            await asyncio.sleep(0.5)
            entry = await _audit(member.guild, discord.AuditLogAction.member_update, target_id=member.id)
            state = "Server-Deafened" if after.deaf else "Server-Undeafened"
            embed = _build_embed(
                f"Member {state}",
                C_WARN,
                f"**{member}** was server-deafened by a moderator.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Done By", _action_by(entry)),
                    ("Channel", after.channel.mention if after.channel else "—"),
                ),
            )

        elif before.self_stream != after.self_stream:
            state = "Started Streaming" if after.self_stream else "Stopped Streaming"
            embed = _build_embed(
                f"Member {state}",
                C_INFO,
                f"**{member}** changed their stream state.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Channel", after.channel.mention if after.channel else "—"),
                ),
            )

        elif before.self_video != after.self_video:
            state = "Camera On" if after.self_video else "Camera Off"
            embed = _build_embed(
                f"Member {state}",
                C_INFO,
                f"**{member}** toggled their camera.\n\n"
                + _fields(
                    ("Member",  f"{member.mention} - {member.name}"),
                    ("Channel", after.channel.mention if after.channel else "—"),
                ),
            )

        if embed:
            embed.set_author(name=str(member), icon_url=_avatar(member))
            embed.set_thumbnail(url=_avatar(member))
            embed.set_footer(text=f"User ID: {member.id}")
            await self.send_log(member.guild, "voice", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  THREAD EVENTS                                                          #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread) -> None:
        parent   = thread.parent
        is_forum = parent is not None and isinstance(parent, discord.ForumChannel)

        if is_forum:
            pairs: list[tuple[str, str]] = [
                ("Post Title",    thread.mention),
                ("Forum Channel", parent.mention),
                ("Author",        f"<@{thread.owner_id}>"),
            ]
            if thread.applied_tags:
                pairs.append(("Tags", ", ".join(f"`{t.name}`" for t in thread.applied_tags)))
            embed = _build_embed(
                "Forum Post Created",
                C_CREATE,
                f"A new post was made in the forum channel {parent.mention}.\n\n" + _fields(*pairs),
            )
        else:
            embed = _build_embed(
                "Thread Created",
                C_CREATE,
                f"A new thread was opened.\n\n"
                + _fields(
                    ("Thread",         thread.mention),
                    ("Parent Channel", parent.mention if parent else "Unknown"),
                    ("Owner",          f"<@{thread.owner_id}>"),
                    ("Type",           str(thread.type).replace("_", " ").title()),
                    ("Auto-Archive",   f"`{thread.auto_archive_duration} min`"),
                ),
            )
        embed.set_footer(text=f"Thread ID: {thread.id}")
        await self.send_log(thread.guild, "thread", embed)

    @commands.Cog.listener()
    async def on_thread_delete(self, thread: discord.Thread) -> None:
        embed = _build_embed(
            "Thread Deleted",
            C_DELETE,
            f"A thread was permanently deleted.\n\n"
            + _fields(
                ("Thread",         f"#{thread.name}"),
                ("Parent Channel", thread.parent.mention if thread.parent else "Unknown"),
                ("Owner",          f"<@{thread.owner_id}>"),
            ),
        )
        embed.set_footer(text=f"Thread ID: {thread.id}")
        await self.send_log(thread.guild, "thread", embed)

    @commands.Cog.listener()
    async def on_thread_update(self, before: discord.Thread, after: discord.Thread) -> None:
        changes: list[tuple[str, str]] = []

        if before.name     != after.name:     changes += [("Name — Before",     before.name),          ("Name — After",     after.name)]
        if before.archived != after.archived: changes += [("Archived — Before", str(before.archived)), ("Archived — After", str(after.archived))]
        if before.locked   != after.locked:   changes += [("Locked — Before",   str(before.locked)),   ("Locked — After",   str(after.locked))]
        if before.slowmode_delay != after.slowmode_delay:
            changes += [("Slowmode — Before", f"`{before.slowmode_delay}s`"), ("Slowmode — After", f"`{after.slowmode_delay}s`")]
        if before.auto_archive_duration != after.auto_archive_duration:
            changes += [("Auto-Archive — Before", f"`{before.auto_archive_duration} min`"), ("Auto-Archive — After", f"`{after.auto_archive_duration} min`")]

        if not changes:
            return

        embed = _build_embed(
            "Thread Updated",
            C_UPDATE,
            f"A thread was modified.\n\n"
            + _fields(("Thread", after.mention)) + "\n" + _fields(*changes),
        )
        embed.set_footer(text=f"Thread ID: {after.id}")
        await self.send_log(after.guild, "thread", embed)

    @commands.Cog.listener()
    async def on_thread_member_join(self, member: discord.ThreadMember) -> None:
        embed = _build_embed(
            "Joined Thread",
            C_JOIN,
            f"A user joined a thread.\n\n"
            + _fields(
                ("User",   f"<@{member.id}>"),
                ("Thread", member.thread.mention),
            ),
        )
        embed.set_footer(text=f"User ID: {member.id} • Thread ID: {member.thread_id}")
        await self.send_log(member.thread.guild, "thread", embed)

    @commands.Cog.listener()
    async def on_thread_member_remove(self, member: discord.ThreadMember) -> None:
        embed = _build_embed(
            "Left Thread",
            C_LEAVE,
            f"A user left a thread.\n\n"
            + _fields(
                ("User",   f"<@{member.id}>"),
                ("Thread", member.thread.mention),
            ),
        )
        embed.set_footer(text=f"User ID: {member.id} • Thread ID: {member.thread_id}")
        await self.send_log(member.thread.guild, "thread", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  STAGE EVENTS                                                           #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_stage_instance_create(self, stage: discord.StageInstance) -> None:
        embed = _build_embed(
            "Stage Started",
            C_CREATE,
            f"A live Stage session has begun.\n\n"
            + _fields(
                ("Topic",   stage.topic),
                ("Channel", f"<#{stage.channel_id}>"),
                ("Privacy", str(stage.privacy_level).replace("_", " ").title()),
            ),
        )
        embed.set_footer(text=f"Stage ID: {stage.id}")
        await self.send_log(stage.guild, "stage", embed)

    @commands.Cog.listener()
    async def on_stage_instance_delete(self, stage: discord.StageInstance) -> None:
        embed = _build_embed(
            "Stage Ended",
            C_DELETE,
            f"The Stage session has ended.\n\n"
            + _fields(
                ("Topic",   stage.topic),
                ("Channel", f"<#{stage.channel_id}>"),
            ),
        )
        embed.set_footer(text=f"Stage ID: {stage.id}")
        await self.send_log(stage.guild, "stage", embed)

    @commands.Cog.listener()
    async def on_stage_instance_update(
        self, before: discord.StageInstance, after: discord.StageInstance
    ) -> None:
        if before.topic == after.topic and before.privacy_level == after.privacy_level:
            return

        changes: list[tuple[str, str]] = []
        if before.topic != after.topic:
            changes += [("Topic — Before", before.topic), ("Topic — After", after.topic)]
        if before.privacy_level != after.privacy_level:
            changes += [("Privacy — Before", str(before.privacy_level)), ("Privacy — After", str(after.privacy_level))]

        embed = _build_embed(
            "Stage Updated",
            C_UPDATE,
            f"The Stage session was modified.\n\n"
            + _fields(("Channel", f"<#{after.channel_id}>")) + "\n" + _fields(*changes),
        )
        embed.set_footer(text=f"Stage ID: {after.id}")
        await self.send_log(after.guild, "stage", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  WEBHOOK EVENTS                                                         #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel: discord.TextChannel) -> None:
        entry_create = await _audit(channel.guild, discord.AuditLogAction.webhook_create)
        entry_delete = await _audit(channel.guild, discord.AuditLogAction.webhook_delete)
        entry_update = await _audit(channel.guild, discord.AuditLogAction.webhook_update)

        entries = [e for e in [entry_create, entry_delete, entry_update] if e]
        if entries:
            latest = max(entries, key=lambda e: e.created_at)
            action_map = {
                discord.AuditLogAction.webhook_create: ("Webhook Created", C_CREATE),
                discord.AuditLogAction.webhook_delete: ("Webhook Deleted", C_DELETE),
                discord.AuditLogAction.webhook_update: ("Webhook Updated", C_UPDATE),
            }
            title, color = action_map.get(latest.action, ("Webhook Changed", C_INFO))
            responsible  = _action_by(latest)
        else:
            title, color = "Webhook Changed", C_INFO
            responsible  = "Unknown"

        pairs: list[tuple[str, str]] = [
            ("Channel", channel.mention),
            ("Done By", responsible),
        ]
        if entries:
            target = entries[0].target
            if hasattr(target, "name") and target.name:
                pairs.append(("Webhook Name", f"`{target.name}`"))

        embed = _build_embed(
            title,
            color,
            f"A webhook in {channel.mention} was created, edited, or deleted.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Channel ID: {channel.id}")
        await self.send_log(channel.guild, "webhook", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  SCHEDULED EVENT EVENTS                                                 #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_scheduled_event_create(self, event: discord.ScheduledEvent) -> None:
        pairs: list[tuple[str, str]] = [
            ("Name",      event.name),
            ("Organizer", event.creator.mention if event.creator else "Unknown"),
            ("Starts",    _fmt_full(event.start_time)),
        ]
        if event.end_time:
            pairs.append(("Ends", _fmt_full(event.end_time)))
        if event.description:
            pairs.append(("Description", _trunc(event.description, 512)))
        if event.channel_id:
            pairs.append(("Channel", f"<#{event.channel_id}>"))

        embed = _build_embed(
            "Scheduled Event Created",
            C_CREATE,
            f"A new server event has been scheduled.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Event ID: {event.id}")
        await self.send_log(event.guild, "guild", embed)

    @commands.Cog.listener()
    async def on_scheduled_event_delete(self, event: discord.ScheduledEvent) -> None:
        embed = _build_embed(
            "Scheduled Event Deleted",
            C_DELETE,
            f"A server event was cancelled and removed.\n\n"
            + _fields(
                ("Name",    event.name),
                ("Was Set", _fmt(event.start_time)),
            ),
        )
        embed.set_footer(text=f"Event ID: {event.id}")
        await self.send_log(event.guild, "guild", embed)

    @commands.Cog.listener()
    async def on_scheduled_event_update(
        self, before: discord.ScheduledEvent, after: discord.ScheduledEvent
    ) -> None:
        if before.status != after.status:
            status_map = {
                discord.EventStatus.active:    ("Event Started",   C_JOIN),
                discord.EventStatus.ended:     ("Event Ended",     C_LEAVE),
                discord.EventStatus.cancelled: ("Event Cancelled", C_DELETE),
            }
            title, color = status_map.get(after.status, ("Event Updated", C_UPDATE))
            embed = _build_embed(
                title,
                color,
                f"A scheduled event changed status.\n\n" + _fields(("Name", after.name)),
            )
            embed.set_footer(text=f"Event ID: {after.id}")
            await self.send_log(after.guild, "guild", embed)
            return

        changes: list[tuple[str, str]] = []
        if before.name        != after.name:        changes += [("Name — Before",        before.name),                    ("Name — After",        after.name)]
        if before.description != after.description: changes += [("Description — Before", before.description or "*(none)*"), ("Description — After", after.description or "*(none)*")]
        if before.start_time  != after.start_time:  changes += [("Start Time — Before",  _fmt(before.start_time)),        ("Start Time — After",  _fmt(after.start_time))]
        if before.end_time    != after.end_time:    changes += [("End Time — Before",    _fmt(before.end_time)),          ("End Time — After",    _fmt(after.end_time))]
        if not changes:
            return

        embed = _build_embed(
            "Scheduled Event Updated",
            C_UPDATE,
            f"A scheduled event was modified.\n\n"
            + _fields(("Event", after.name)) + "\n" + _fields(*changes),
        )
        embed.set_footer(text=f"Event ID: {after.id}")
        await self.send_log(after.guild, "guild", embed)

    @commands.Cog.listener()
    async def on_scheduled_event_user_add(self, event: discord.ScheduledEvent, user: discord.User) -> None:
        embed = _build_embed(
            "Event RSVP — Interested",
            C_JOIN,
            f"A member signed up to attend a scheduled event.\n\n"
            + _fields(
                ("Member", f"{user.mention} - {user.name}"),
                ("Event",  event.name),
                ("Starts", _fmt(event.start_time)),
            ),
        )
        embed.set_author(name=str(user), icon_url=_avatar(user))
        embed.set_footer(text=f"Event ID: {event.id} • User ID: {user.id}")
        await self.send_log(event.guild, "guild", embed)

    @commands.Cog.listener()
    async def on_scheduled_event_user_remove(self, event: discord.ScheduledEvent, user: discord.User) -> None:
        embed = _build_embed(
            "Event RSVP — Removed",
            C_LEAVE,
            f"A member removed their RSVP from a scheduled event.\n\n"
            + _fields(
                ("Member", f"{user.mention} - {user.name}"),
                ("Event",  event.name),
                ("Starts", _fmt(event.start_time)),
            ),
        )
        embed.set_author(name=str(user), icon_url=_avatar(user))
        embed.set_footer(text=f"Event ID: {event.id} • User ID: {user.id}")
        await self.send_log(event.guild, "guild", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  INTEGRATION EVENTS                                                     #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_integration_create(self, integration: discord.Integration) -> None:
        pairs: list[tuple[str, str]] = [
            ("Name",    integration.name),
            ("Type",    integration.type),
            ("Enabled", "`Yes`" if integration.enabled else "`No`"),
        ]
        if hasattr(integration, "account") and integration.account:
            pairs.append(("Account", f"`{integration.account.name}`"))

        embed = _build_embed(
            "Integration Added",
            C_CREATE,
            f"A new integration was connected to the server.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Integration ID: {integration.id}")
        await self.send_log(integration.guild, "guild", embed)

    @commands.Cog.listener()
    async def on_integration_delete(self, integration: discord.Integration) -> None:
        embed = _build_embed(
            "Integration Removed",
            C_DELETE,
            f"An integration was disconnected from the server.\n\n"
            + _fields(
                ("Name", integration.name),
                ("Type", integration.type),
            ),
        )
        embed.set_footer(text=f"Integration ID: {integration.id}")
        await self.send_log(integration.guild, "guild", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  AUTO-MOD EVENTS                                                        #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_automod_rule_create(self, rule: discord.AutoModRule) -> None:
        embed = _build_embed(
            "Auto-Mod Rule Created",
            C_CREATE,
            f"A new Auto-Moderation rule was set up.\n\n"
            + _fields(
                ("Rule Name",  rule.name),
                ("Enabled",    str(rule.enabled)),
                ("Event Type", str(rule.event_type)),
                ("Creator",    f"<@{rule.creator_id}>"),
            ),
        )
        embed.set_footer(text=f"Rule ID: {rule.id}")
        await self.send_log(rule.guild, "mod", embed)

    @commands.Cog.listener()
    async def on_automod_rule_delete(self, rule: discord.AutoModRule) -> None:
        embed = _build_embed(
            "Auto-Mod Rule Deleted",
            C_DELETE,
            f"An Auto-Moderation rule was removed.\n\n"
            + _fields(
                ("Rule Name",  rule.name),
                ("Event Type", str(rule.event_type)),
            ),
        )
        embed.set_footer(text=f"Rule ID: {rule.id}")
        await self.send_log(rule.guild, "mod", embed)

    @commands.Cog.listener()
    async def on_automod_rule_update(self, rule: discord.AutoModRule) -> None:
        embed = _build_embed(
            "Auto-Mod Rule Updated",
            C_UPDATE,
            f"An Auto-Moderation rule was modified.\n\n"
            + _fields(
                ("Rule Name",  rule.name),
                ("Enabled",    str(rule.enabled)),
                ("Event Type", str(rule.event_type)),
            ),
        )
        embed.set_footer(text=f"Rule ID: {rule.id}")
        await self.send_log(rule.guild, "mod", embed)

    @commands.Cog.listener()
    async def on_automod_action(self, execution: discord.AutoModAction) -> None:
        pairs: list[tuple[str, str]] = [
            ("User",    f"<@{execution.user_id}>"),
            ("Channel", f"<#{execution.channel_id}>" if execution.channel_id else "DM / Unknown"),
            ("Action",  str(execution.action.type)),
        ]
        if execution.content:
            pairs.append(("Content", _trunc(execution.content, 700)))
        if execution.matched_content:
            pairs.append(("Matched", f"`{_trunc(execution.matched_content, 256)}`"))

        embed = _build_embed(
            "Auto-Mod Action Taken",
            C_WARN,
            f"Auto-Moderation triggered and took an action.\n\n" + _fields(*pairs),
        )
        embed.set_footer(text=f"Rule ID: {execution.rule_id} • Guild ID: {execution.guild_id}")
        await self.send_log(execution.guild, "mod", embed)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
    #  COMMAND LOGS                                                           #
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return

        if isinstance(error, (commands.MissingPermissions, commands.NotOwner)):
            embed = _build_embed(
                "Permission Denied",
                C_WARN,
                f"**{ctx.author}** tried to use a command without permission.\n\n"
                + _fields(
                    ("User",    f"{ctx.author.mention} — {ctx.author.id}"),
                    ("Channel", ctx.channel.mention),
                    ("Command", f"`{ctx.command}`"),
                    ("Error",   str(error)[:512]),
                ),
            )
            embed.set_footer(text=f"User ID: {ctx.author.id}")
            if ctx.guild:
                await self.send_log(ctx.guild, "mod", embed)
            return

        if ctx.guild:
            embed = _build_embed(
                "Command Error",
                C_DELETE,
                f"An error occurred while running a command.\n\n"
                + _fields(
                    ("Command", f"`{ctx.command}`"),
                    ("User",    f"{ctx.author.mention} — {ctx.author.id}"),
                    ("Channel", ctx.channel.mention),
                    ("Error",   _trunc(str(error))),
                ),
            )
            embed.set_footer(text=f"User ID: {ctx.author.id}")
            await self.send_log(ctx.guild, "mod", embed)

    @commands.Cog.listener()
    async def on_command_completion(self, ctx: commands.Context) -> None:
        if not ctx.guild:
            return
        embed = _build_embed(
            "Command Executed",
            C_INFO,
            f"A command was successfully executed.\n\n"
            + _fields(
                ("Command", f"`{ctx.command}`"),
                ("User",    f"{ctx.author.mention} — {ctx.author.id}"),
                ("Channel", ctx.channel.mention),
            ),
        )
        embed.set_footer(text=f"User ID: {ctx.author.id}")
        await self.send_log(ctx.guild, "mod", embed)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or interaction.type != discord.InteractionType.application_command:
            return
        command_name = interaction.command.name if interaction.command else "Unknown"
        embed = _build_embed(
            "Slash Command Used",
            C_INFO,
            f"A slash command was executed.\n\n"
            + _fields(
                ("Command", f"`/{command_name}`"),
                ("User",    f"{interaction.user.mention} - {interaction.user.name}"),
                ("Channel", interaction.channel.mention if interaction.channel else "Unknown"),
            ),
        )
        embed.set_footer(text=f"User ID: {interaction.user.id}")
        await self.send_log(interaction.guild, "mod", embed)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #
#  SETUP                                                                      #
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ #

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logging(bot))