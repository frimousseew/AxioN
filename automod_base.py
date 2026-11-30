"""
automod_base.py
Shared mixin for all automod cogs.
Provides: DB helpers, ignore checks, violation tracking, logging, punishment execution.
"""
import discord
import aiosqlite
import asyncio
import datetime
from datetime import timedelta

DB = "db/automod.db"

# How many violations within the decay window before escalating
ESCALATION = {
    1: "warn",   # 1st offence  → warn (delete only)
    2: "mute",   # 2nd offence  → mute
    3: "kick",   # 3rd offence  → kick
    4: "ban",    # 4th+ offence → ban
}
DECAY_SECONDS = 600   # violation history resets after 10 minutes


class AutomodBase:
    """Mixin — inherit alongside commands.Cog."""

    # ── internal violation tracker ──────────────────────────────────────────
    # { (guild_id, user_id, module) : [timestamps] }
    _violations: dict = {}

    # ── DB: status checks ───────────────────────────────────────────────────
    async def is_automod_enabled(self, guild_id: int) -> bool:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT enabled FROM automod WHERE guild_id = ?", (guild_id,)
            ) as cur:
                row = await cur.fetchone()
                return bool(row and row[0])

    async def is_module_enabled(self, guild_id: int, event: str) -> bool:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT punishment FROM automod_punishments WHERE guild_id = ? AND event = ?",
                (guild_id, event)
            ) as cur:
                return await cur.fetchone() is not None

    async def get_punishment(self, guild_id: int, event: str) -> str | None:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT punishment FROM automod_punishments WHERE guild_id = ? AND event = ?",
                (guild_id, event)
            ) as cur:
                row = await cur.fetchone()
                return row[0] if row else None

    # ── DB: ignore lists ────────────────────────────────────────────────────
    async def get_ignored_channels(self, guild_id: int) -> list[int]:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT id FROM automod_ignored WHERE guild_id = ? AND type = 'channel'",
                (guild_id,)
            ) as cur:
                return [r[0] for r in await cur.fetchall()]

    async def get_ignored_roles(self, guild_id: int) -> list[int]:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT id FROM automod_ignored WHERE guild_id = ? AND type = 'role'",
                (guild_id,)
            ) as cur:
                return [r[0] for r in await cur.fetchall()]

    async def is_ignored(self, message: discord.Message) -> bool:
        """Returns True if the channel or any of the user's roles is on the ignore list."""
        gid = message.guild.id
        ignored_ch = await self.get_ignored_channels(gid)
        if message.channel.id in ignored_ch:
            return True
        ignored_ro = await self.get_ignored_roles(gid)
        return any(r.id in ignored_ro for r in message.author.roles)

    # ── Violation tracker ───────────────────────────────────────────────────
    def record_violation(self, guild_id: int, user_id: int, module: str) -> int:
        """
        Records a violation and returns the current count within DECAY_SECONDS.
        Old violations outside the decay window are pruned automatically.
        """
        key  = (guild_id, user_id, module)
        now  = datetime.datetime.utcnow()
        lst  = AutomodBase._violations.get(key, [])
        lst  = [t for t in lst if (now - t).total_seconds() < DECAY_SECONDS]
        lst.append(now)
        AutomodBase._violations[key] = lst
        return len(lst)

    def get_escalated_action(self, count: int, configured: str | None) -> str:
        """
        Returns the action to take based on violation count.
        The configured punishment acts as a ceiling — we never exceed it.
        e.g. if configured = "kick", we won't ban even on the 4th hit.
        """
        ceiling_order = ["warn", "mute", "kick", "ban"]
        escalated     = ESCALATION.get(min(count, max(ESCALATION)), "ban")

        if configured is None:
            return "warn"

        cfg_idx  = ceiling_order.index(configured.lower()) if configured.lower() in ceiling_order else 3
        esc_idx  = ceiling_order.index(escalated)
        return ceiling_order[min(cfg_idx, esc_idx)]

    # ── Punishment execution ─────────────────────────────────────────────────
    async def apply_punishment(
        self,
        action: str,
        guild: discord.Guild,
        user: discord.Member,
        reason: str,
    ) -> str:
        """
        Executes the resolved action and returns a human-readable label.
        Raises nothing — all errors are swallowed.
        """
        label = "Deleted"
        try:
            if action == "warn":
                label = "Warned"

            elif action == "mute":
                if (
                    guild.me.guild_permissions.moderate_members
                    and guild.me.top_role > user.top_role
                    and user.id != guild.owner_id
                ):
                    await user.timeout(timedelta(minutes=10), reason=reason)
                    label = "Muted (10m)"

            elif action == "kick":
                if guild.me.guild_permissions.kick_members and user.id != guild.owner_id:
                    await user.kick(reason=reason)
                    label = "Kicked"

            elif action == "ban":
                if guild.me.guild_permissions.ban_members and user.id != guild.owner_id:
                    await user.ban(reason=reason, delete_message_seconds=86400)
                    label = "Banned"

        except (discord.Forbidden, discord.HTTPException):
            pass

        return label

    # ── Logging ─────────────────────────────────────────────────────────────
    async def log_action(
        self,
        guild:   discord.Guild,
        user:    discord.Member,
        channel: discord.abc.GuildChannel,
        module:  str,
        action:  str,
        reason:  str,
        violation_count: int = 1,
    ) -> None:
        async with aiosqlite.connect(DB) as db:
            async with db.execute(
                "SELECT log_channel FROM automod_logging WHERE guild_id = ?", (guild.id,)
            ) as cur:
                row = await cur.fetchone()

        if not (row and row[0]):
            return

        log_ch = guild.get_channel(row[0])
        if not log_ch:
            return

        embed = discord.Embed(
            title=f"<a:Gear:1462107110698520859> Automod Log: {module}",
            color=0x1A1818,
            description=(
                f"> **User:** {user.mention} (`{user.id}`)\n"
                f"> **Action:** `{action}`\n"
                f"> **Channel:** {channel.mention}\n"
                f"> **Violation #:** `{violation_count}` (resets after {DECAY_SECONDS//60}m)\n"
                f"> **Reason:** {reason}"
            ),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        try:
            embed.set_footer(
                text="AxioN Security Intelligence",
                icon_url=self.bot.user.display_avatar.url
            )
        except Exception:
            pass

        try:
            await log_ch.send(embed=embed)
        except Exception:
            pass

    # ── Notification ─────────────────────────────────────────────────────────
    async def notify(
        self,
        channel: discord.abc.Messageable,
        user:    discord.Member,
        action:  str,
        module:  str,
    ) -> None:
        verb_map = {
            "Warned":      "warned",
            "Muted (10m)": "muted",
            "Kicked":      "kicked",
            "Banned":      "banned",
            "Deleted":     "flagged",
        }
        verb = verb_map.get(action, "actioned")
        embed = discord.Embed(
            description=(
                f"<:Lovebite_Tick:1575858735887159316> "
                f"{user.mention} has been **{verb}** for **{module}**."
            ),
            color=0x1A1818,
        )
        try:
            await channel.send(embed=embed, delete_after=8)
        except Exception:
            pass

    # ── Common pre-flight checks ─────────────────────────────────────────────
    async def should_process(
        self, message: discord.Message, event: str
    ) -> bool:
        """
        Returns False if we should skip this message entirely.
        Checks: DM, bot, automod enabled, module enabled, owner/bot bypass, ignore lists.
        """
        if not message.guild or message.author.bot:
            return False
        if not await self.is_automod_enabled(message.guild.id):
            return False
        if not await self.is_module_enabled(message.guild.id, event):
            return False
        if message.author.id in {message.guild.owner_id, self.bot.user.id}:
            return False
        if await self.is_ignored(message):
            return False
        return True