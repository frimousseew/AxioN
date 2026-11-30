"""
vanityguard.py
──────────────
Protects the server's vanity URL by detecting and restoring unauthorized changes.

How it works
────────────
• On enable  → saves the guild's current vanity URL to the DB as the "protected" URL.
• On guild_update → if the vanity URL changes AND VanityGuard is enabled, the bot will:
    1. Immediately restore the original vanity URL
    2. Find the culprit via Discord audit logs
    3. Apply the configured punishment (ban/kick/dehoisting) if not whitelisted
• Commands: vanityguard enable | disable | status | logs | punishment | whitelist

.env keys used
──────────────
    TOKEN – the main bot's Discord token (configured in main bot setup)
"""

import os
import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
import aiosqlite
import logging
from datetime import datetime, timezone, timedelta
from utils.Tools import *
from utils.config import OWNER_IDS

logger = logging.getLogger('discord')

DATABASE_PATH    = 'db/vanityguard.db'

# ── Accent palette (matches verification.py) ─────────────────────────────────
CV2_COLORS = {
    'primary':   0x5865F2,
    'success':   0x23A55A,
    'warning':   0xFAA81A,
    'error':     0xED4245,
    'secondary': 0x4F545C,
    'neutral':   0x1A1818,
    'vanity':    0xF4C430,   # gold — used for vanity-specific cards
}

PUNISHMENTS = ["ban", "kick", "dehoistandremoveroles"]


def _is_global_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


# ─────────────────────────── TIME HELPER ──────────────────────────────────────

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
        section = Section(
            TextDisplay(text),
            accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url))
        )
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
    view = LayoutView(timeout=None)
    lines = [f"### {title}\n"]
    for name, value in fields:
        lines.append(f"**{name}**\n{value}\n")
    body = "\n".join(lines)
    if thumbnail_url:
        section = Section(
            TextDisplay(body),
            accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url))
        )
        children = [section]
    else:
        children = [TextDisplay(body)]
    if footer:
        children += [Separator(visible=False), TextDisplay(f"-# {footer}")]
    view.add_item(Container(*children, accent_color=accent))
    return view


# ─────────────────────────── DB HELPERS ───────────────────────────────────────

async def _get_config(guild_id: int) -> dict | None:
    """Return the vanityguard row for this guild, or None if not configured."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.cursor() as cur:
            await cur.execute(
                "SELECT * FROM vanityguard_config WHERE guild_id = ?",
                (guild_id,)
            )
            row = await cur.fetchone()
            return dict(row) if row else None


async def _save_config(guild_id: int, **kwargs):
    """Upsert one or more columns for a guild row."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Make sure the row exists first
        await db.execute(
            "INSERT OR IGNORE INTO vanityguard_config (guild_id) VALUES (?)",
            (guild_id,)
        )
        for col, val in kwargs.items():
            await db.execute(
                f"UPDATE vanityguard_config SET {col} = ? WHERE guild_id = ?",
                (val, guild_id)
            )
        await db.commit()


async def _get_whitelist(guild_id: int) -> list[int]:
    async with aiosqlite.connect(DATABASE_PATH) as db:
        async with db.cursor() as cur:
            await cur.execute(
                "SELECT user_id FROM vanityguard_whitelist WHERE guild_id = ?",
                (guild_id,)
            )
            rows = await cur.fetchall()
            return [r[0] for r in rows]


async def _add_whitelist(guild_id: int, user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO vanityguard_whitelist (guild_id, user_id) VALUES (?, ?)",
            (guild_id, user_id)
        )
        await db.commit()


async def _remove_whitelist(guild_id: int, user_id: int):
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "DELETE FROM vanityguard_whitelist WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        await db.commit()


# ─────────────────────────── PUNISHMENT HELPER ────────────────────────────────

async def _punish(
    guild: discord.Guild,
    member: discord.Member,
    mode: str,
    reason: str,
    log_channel: discord.TextChannel | None
):
    """Apply punishment to the member who changed the vanity URL."""
    action_taken = "none"
    try:
        if mode == "ban":
            await guild.ban(member, reason=reason, delete_message_days=0)
            action_taken = "banned"
        elif mode == "kick":
            await guild.kick(member, reason=reason)
            action_taken = "kicked"
        elif mode == "dehoistandremoveroles":
            safe_roles = [r for r in member.roles if not r.managed and r != guild.default_role]
            if safe_roles:
                await member.remove_roles(*safe_roles, reason=reason)
            action_taken = "de-hoisted & roles removed"
    except discord.Forbidden:
        action_taken = "failed (missing permissions)"
    except Exception as e:
        logger.error(f"[VanityGuard] Punishment error: {e}", exc_info=True)
        action_taken = "failed (error)"

    if log_channel:
        try:
            current_time = utc_to_ist(discord.utils.utcnow())
            embed = discord.Embed(
                title="<:anti:1389892187805974558> VanityGuard — Vanity URL Tampered",
                color=0xED4245,
                timestamp=current_time
            )
            embed.add_field(
                name="Member",
                value=f"{member.mention} (`{member.id}`)\n{member.name}",
                inline=False
            )
            embed.add_field(name="Action Taken", value=action_taken.title(), inline=True)
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.set_thumbnail(url=member.display_avatar.url)
            await log_channel.send(embed=embed)
        except Exception:
            pass

    return action_taken


# ─────────────────────────── COG ──────────────────────────────────────────────

class VanityGuard(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.loop.create_task(self._setup())

    # ── Startup ───────────────────────────────────────────────────────────────

    async def _setup(self):
        await self._create_tables()
        logger.info("[VanityGuard] Cog initialized and ready")

    async def _create_tables(self):
        async with aiosqlite.connect(DATABASE_PATH) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS vanityguard_config (
                    guild_id        INTEGER PRIMARY KEY,
                    enabled         BOOLEAN DEFAULT 0,
                    vanity_code     TEXT,
                    guard_role_id   INTEGER,
                    log_channel_id  INTEGER,
                    punishment      TEXT    DEFAULT 'ban',
                    created_at      TEXT    DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS vanityguard_whitelist (
                    guild_id  INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.commit()

    # ── Vanity change listener ────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild):
        """Fires when any guild attribute changes — we care about vanityURLCode."""
        if before.vanity_url_code == after.vanity_url_code:
            return

        config = await _get_config(after.id)
        if not config or not config['enabled']:
            return

        saved_code = config['vanity_code']
        if not saved_code:
            return

        # Someone removed / changed the vanity
        if after.vanity_url_code != saved_code:
            logger.warning(
                "[VanityGuard] Vanity tampered in %s: %s → %s",
                after.name, saved_code, after.vanity_url_code
            )

            # Attempt to restore
            try:
                await after.edit(vanity_code=saved_code, reason="VanityGuard: auto-restoring vanity URL")
                logger.info("[VanityGuard] Vanity restored in %s", after.name)
            except discord.Forbidden:
                logger.error("[VanityGuard] Cannot restore vanity in %s — missing Manage Guild perm", after.name)
            except Exception as e:
                logger.error("[VanityGuard] Restore error in %s: %s", after.name, e)

            # Find who did it via audit log
            culprit = None
            try:
                async for entry in after.audit_logs(limit=5, action=discord.AuditLogAction.guild_update):
                    if entry.changes.before.vanity_url_code != entry.changes.after.vanity_url_code:
                        culprit = entry.user
                        break
            except Exception:
                pass

            whitelist = await _get_whitelist(after.id)
            log_channel = after.get_channel(config['log_channel_id']) if config.get('log_channel_id') else None

            if culprit and culprit.id not in whitelist and culprit.id != self.bot.user.id:
                member = after.get_member(culprit.id)
                if member:
                    punishment = config.get('punishment', 'ban')
                    await _punish(
                        after, member, punishment,
                        f"VanityGuard: changed vanity URL ({saved_code} → {after.vanity_url_code})",
                        log_channel
                    )

    # ── Command group ─────────────────────────────────────────────────────────

    @commands.hybrid_group(
        name="vanityguard",
        aliases=["antivanity", "vg"],
        invoke_without_command=True,
        description="Protect your server's vanity URL."
    )
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vanityguard(self, ctx):
        await ctx.send_help(ctx.command)

    # ── enable ────────────────────────────────────────────────────────────────

    @vanityguard.command(name="enable", description="Enable VanityGuard for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_enable(self, ctx):
        try:
            # ── Verify owner ──────────────────────────────────────────────────
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can manage VanityGuard.",
                    CV2_COLORS['error']
                ))
                return

            # ── Verify server has vanity URL ──────────────────────────────────
            if not ctx.guild.vanity_url_code:
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> No Vanity URL\n\nThis server does not have a vanity URL.\n"
                    "VanityGuard only works on servers with a custom vanity URL (requires Level 3 boost).",
                    CV2_COLORS['error']
                ))
                return

            config = await _get_config(ctx.guild.id)
            if config and config['enabled']:
                await ctx.send(view=_cv2(
                    "### <a:Warning3:1531646980735107122> Already Enabled\n\nVanityGuard is already active in this server.",
                    CV2_COLORS['warning']
                ))
                return

            # ── Enable VanityGuard ────────────────────────────────────────────
            await _save_config(
                ctx.guild.id,
                enabled=1,
                vanity_code=ctx.guild.vanity_url_code,
            )

            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2_fields(
                title="<:anti:1389892187805974558> VanityGuard Enabled",
                fields=[
                    ("Protected Vanity", f"`discord.gg/{ctx.guild.vanity_url_code}`"),
                    ("Status", "<:Lovebite_Tick:1575858735887159316> Active — Bot will detect and restore vanity URL changes"),
                    ("<:Info:1474400038208929853> How It Works",
                     "When someone changes your vanity URL, AxioN will:\n"
                     "1. Immediately restore the original vanity URL\n"
                     "2. Identify the culprit via audit logs\n"
                     "3. Apply the configured punishment (ban/kick/dehoisting)"),
                ],
                accent=CV2_COLORS['success'],
                footer=f"Enabled at {current_time.strftime('%I:%M %p IST')}"
            ))

        except Exception as e:
            logger.error(f"[VanityGuard] enable error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred. Please try again.", CV2_COLORS['error']))

    # ── disable ───────────────────────────────────────────────────────────────

    @vanityguard.command(name="disable", description="Disable VanityGuard for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_disable(self, ctx):
        try:
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can manage VanityGuard.",
                    CV2_COLORS['error']
                ))
                return

            config = await _get_config(ctx.guild.id)
            if not config or not config['enabled']:
                await ctx.send(view=_cv2(
                    "### <a:Warning3:1531646980735107122> Not Enabled\n\nVanityGuard is not currently active in this server.",
                    CV2_COLORS['warning']
                ))
                return

            await _save_config(ctx.guild.id, enabled=0)

            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                "### <:Lovebite_Tick:1575858735887159316> VanityGuard Disabled\n\n"
                "VanityGuard has been turned off.\n"
                "Your vanity URL is **no longer protected**.",
                accent=CV2_COLORS['neutral'],
                footer=f"Disabled at {current_time.strftime('%I:%M %p IST')}"
            ))

        except Exception as e:
            logger.error(f"[VanityGuard] disable error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred. Please try again.", CV2_COLORS['error']))

    # ── status ────────────────────────────────────────────────────────────────

    @vanityguard.command(name="status", description="Show VanityGuard status for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_status(self, ctx):
        try:
            config = await _get_config(ctx.guild.id)
            if not config:
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> Not Configured\n\nVanityGuard has not been set up.\nRun `/vanityguard enable` to get started.",
                    CV2_COLORS['error']
                ))
                return

            enabled        = bool(config['enabled'])
            vanity_code    = config.get('vanity_code') or "Not saved"
            live_vanity    = ctx.guild.vanity_url_code or "None"
            log_channel    = ctx.guild.get_channel(config['log_channel_id']) if config.get('log_channel_id') else None
            punishment     = config.get('punishment', 'ban')
            whitelist      = await _get_whitelist(ctx.guild.id)

            current_time = utc_to_ist(discord.utils.utcnow())

            wl_lines = []
            for uid in whitelist:
                m = ctx.guild.get_member(uid)
                wl_lines.append(f"• {m.mention if m else f'`{uid}`'}")
            wl_text = "\n".join(wl_lines) if wl_lines else "No whitelisted users"

            # ── Status ────────────────────────────────────────────────────────
            if enabled:
                status_line, accent = "<:Lovebite_Tick:1575858735887159316> Active & Protecting", CV2_COLORS['success']
            else:
                status_line, accent = "<:crossout:1575858163004088370> Disabled", CV2_COLORS['error']

            fields = [
                ("Status", f"**Guard:** {status_line}\n**Punishment:** {punishment.title()}"),
                ("Protected Vanity",
                 f"**Saved:** `discord.gg/{vanity_code}`\n"
                 f"**Live:** `discord.gg/{live_vanity}`"),
                ("Log Channel",
                 log_channel.mention if log_channel else "Not set — use `/vanityguard logs`"),
                ("Whitelist", wl_text),
            ]

            await ctx.send(view=_cv2_fields(
                title="<:anti:1389892187805974558> VanityGuard Status",
                fields=fields,
                accent=accent,
                footer=f"Checked at {current_time.strftime('%I:%M %p IST')}"
            ))

        except Exception as e:
            logger.error(f"[VanityGuard] status error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    # ── punishment ────────────────────────────────────────────────────────────

    @vanityguard.command(name="punishment", description="Set punishment for vanity tampering.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_punishment(self, ctx, mode: str = None):
        try:
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can change VanityGuard settings.",
                    CV2_COLORS['error']
                ))
                return

            config = await _get_config(ctx.guild.id)
            if not config:
                await ctx.send(view=_cv2(
                    "VanityGuard is not set up. Run `/vanityguard enable` first.",
                    CV2_COLORS['error']
                ))
                return

            if not mode:
                await ctx.send(view=_cv2(
                    f"### <:settings:1245072042307620966> Punishment Mode\n\n"
                    f"**Current:** `{config.get('punishment', 'ban')}`\n\n"
                    f"**Available modes:**\n"
                    f"• `ban` — permanently ban the member\n"
                    f"• `kick` — kick the member\n"
                    f"• `dehoistandremoveroles` — strip all roles\n\n"
                    f"Usage: `/vanityguard punishment <mode>`",
                    CV2_COLORS['primary']
                ))
                return

            mode = mode.lower()
            if mode not in PUNISHMENTS:
                await ctx.send(view=_cv2(
                    f"### <:crossout:1575858163004088370> Invalid Mode\n\nUse one of: `{'`, `'.join(PUNISHMENTS)}`",
                    CV2_COLORS['error']
                ))
                return

            await _save_config(ctx.guild.id, punishment=mode)
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Punishment Updated\n\nPunishment mode set to **{mode}**.",
                accent=CV2_COLORS['success'],
                footer=f"Updated at {current_time.strftime('%I:%M %p IST')}"
            ))

        except Exception as e:
            logger.error(f"[VanityGuard] punishment error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    # ── logs ──────────────────────────────────────────────────────────────────

    # ── logs ──────────────────────────────────────────────────────────────────

    @vanityguard.command(name="logs", description="Set the VanityGuard log channel.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_logs(self, ctx, channel: discord.TextChannel = None):
        try:
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2(
                    "### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can change VanityGuard settings.",
                    CV2_COLORS['error']
                ))
                return

            config = await _get_config(ctx.guild.id)
            if not config:
                await ctx.send(view=_cv2(
                    "VanityGuard is not set up. Run `/vanityguard enable` first.",
                    CV2_COLORS['error']
                ))
                return

            if not channel:
                # Show current and instructions
                current = ctx.guild.get_channel(config['log_channel_id']) if config.get('log_channel_id') else None
                await ctx.send(view=_cv2(
                    f"### <:Commands:1462107056290140286> VanityGuard Logs\n\n"
                    f"**Current log channel:** {current.mention if current else 'Not set'}\n\n"
                    f"Provide a channel to set it: `/vanityguard logs #channel`\n"
                    f"To disable: `/vanityguard logs off`",
                    CV2_COLORS['primary']
                ))
                return

            await _save_config(ctx.guild.id, log_channel_id=channel.id)
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Log Channel Set\n\nVanityGuard logs will now be sent to {channel.mention}.",
                accent=CV2_COLORS['success'],
                footer=f"Updated at {current_time.strftime('%I:%M %p IST')}"
            ))

        except Exception as e:
            logger.error(f"[VanityGuard] logs error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    # ── whitelist ─────────────────────────────────────────────────────────────

    @vanityguard.group(name="whitelist", invoke_without_command=True, description="Manage the VanityGuard whitelist.")
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def vg_whitelist(self, ctx):
        await ctx.send_help(ctx.command)

    @vg_whitelist.command(name="add", description="Whitelist a user from VanityGuard punishment.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def wl_add(self, ctx, user: discord.Member):
        try:
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can manage the whitelist.", CV2_COLORS['error']))
                return
            await _add_whitelist(ctx.guild.id, user.id)
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Whitelisted\n\n{user.mention} (`{user.id}`) has been added to the VanityGuard whitelist.",
                accent=CV2_COLORS['success'],
                footer=f"Updated at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"[VanityGuard] whitelist add error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @vg_whitelist.command(name="remove", description="Remove a user from the VanityGuard whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def wl_remove(self, ctx, user: discord.Member):
        try:
            if ctx.guild.owner_id != ctx.author.id and not _is_global_owner(ctx.author.id):
                await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Owner Only\n\nOnly the **Server Owner** can manage the whitelist.", CV2_COLORS['error']))
                return
            whitelist = await _get_whitelist(ctx.guild.id)
            if user.id not in whitelist:
                await ctx.send(view=_cv2(f"{user.mention} is not in the whitelist.", CV2_COLORS['warning']))
                return
            await _remove_whitelist(ctx.guild.id, user.id)
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Removed from Whitelist\n\n{user.mention} (`{user.id}`) has been removed from the VanityGuard whitelist.",
                accent=CV2_COLORS['success'],
                footer=f"Updated at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"[VanityGuard] whitelist remove error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))

    @vg_whitelist.command(name="list", description="Show all whitelisted users.")
    @blacklist_check()
    @ignore_check()
    @commands.check_any(commands.has_permissions(administrator=True), commands.is_owner())
    async def wl_list(self, ctx):
        try:
            whitelist = await _get_whitelist(ctx.guild.id)
            if not whitelist:
                await ctx.send(view=_cv2("### <:Commands:1462107056290140286> Whitelist\n\nNo users are whitelisted.", CV2_COLORS['neutral']))
                return
            lines = []
            for uid in whitelist:
                m = ctx.guild.get_member(uid)
                lines.append(f"• {m.mention if m else f'Unknown'} — `{uid}`")
            current_time = utc_to_ist(discord.utils.utcnow())
            await ctx.send(view=_cv2(
                f"### <:Commands:1462107056290140286> VanityGuard Whitelist ({len(whitelist)})\n\n" + "\n".join(lines),
                accent=CV2_COLORS['primary'],
                footer=f"Checked at {current_time.strftime('%I:%M %p IST')}"
            ))
        except Exception as e:
            logger.error(f"[VanityGuard] whitelist list error: {e}", exc_info=True)
            await ctx.send(view=_cv2("An error occurred.", CV2_COLORS['error']))


async def setup(bot: commands.Bot):
    await bot.add_cog(VanityGuard(bot))
    logger.info("[VanityGuard] Cog loaded successfully")