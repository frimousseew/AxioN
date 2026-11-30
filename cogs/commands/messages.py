import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
from datetime import datetime, timedelta
import aiosqlite
from pathlib import Path

MESSAGES_DB = Path("db/messages.db")
INVITE_DB   = "db/invite.db"

EMOJIES = {
    "check": "<:Lovebite_Tick:1575858735887159316>",
    "cross": "<:crossout:1575858163004088370>",
}

PAGE_SIZE = 10
MEDALS    = ["🥇", "🥈", "🥉"]


# ── duration helper ───────────────────────────────────────────────────────────

def _fmt(minutes: int) -> str:
    """Convert minutes → 'Xh Xm Xs'."""
    secs = minutes * 60
    h    = secs // 3600
    m    = (secs % 3600) // 60
    s    = secs % 60
    return f"{h}h {m}m {s}s"


# ── leaderboard view ──────────────────────────────────────────────────────────

class LeaderboardView(discord.ui.View):
    def __init__(self, ctx, rows, title, subtitle, footer_tag, kind="messages"):
        super().__init__(timeout=120)
        self.ctx         = ctx
        self.rows        = rows
        self.title       = title
        self.subtitle    = subtitle
        self.footer_tag  = footer_tag
        self.kind        = kind
        self.page        = 0
        self.total_pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        self._update_buttons()

    def _update_buttons(self):
        self.prev_btn.disabled = self.page == 0
        self.next_btn.disabled = self.page >= self.total_pages - 1

    def _build_embed(self) -> discord.Embed:
        start  = self.page * PAGE_SIZE
        slice_ = self.rows[start: start + PAGE_SIZE]
        lines  = []
        for rel_idx, (user_id, value) in enumerate(slice_):
            abs_idx = start + rel_idx + 1
            member  = self.ctx.guild.get_member(user_id)
            mention = f"<@{user_id}>" if member else f"User {user_id}"
            medal   = MEDALS[abs_idx - 1] if abs_idx <= 3 else f"`#{abs_idx}`"
            if self.kind == "voice":
                stat = f"**{_fmt(value or 0)}**"
            elif self.kind == "invites":
                stat = f"**{value:,}** invites"
            else:
                stat = f"**{value:,}** messages"
            lines.append(f"{medal} {mention} · {stat}")

        embed = discord.Embed(
            title=self.title,
            description=self.subtitle + "\n\n" + "\n".join(lines),
            color=0x5865F2,
        )
        embed.set_footer(text=f"Page {self.page + 1}/{self.total_pages} | {self.footer_tag}")
        if self.ctx.guild.icon:
            embed.set_thumbnail(url=self.ctx.guild.icon.url)
        return embed

    async def _refresh(self, interaction: discord.Interaction):
        self._update_buttons()
        await interaction.response.edit_message(
            embed=self._build_embed(), view=self,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @discord.ui.button(label="◀ Previous", style=discord.ButtonStyle.secondary)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
        self.page -= 1
        await self._refresh(interaction)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.secondary)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
        self.page += 1
        await self._refresh(interaction)


# ── cog ───────────────────────────────────────────────────────────────────────

class Messages(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.init_db())

    async def init_db(self):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    guild_id INTEGER,
                    user_id  INTEGER,
                    date     TEXT,
                    count    INTEGER,
                    PRIMARY KEY (guild_id, user_id, date)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS blacklisted_channels (
                    guild_id   INTEGER,
                    channel_id INTEGER,
                    PRIMARY KEY (guild_id, channel_id)
                )
            """)
            # voice_sessions — tracks an active voice session per user
            # state columns: is_muted, is_deafened, is_afk (0/1)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS voice_sessions (
                    guild_id    INTEGER,
                    user_id     INTEGER,
                    channel_id  INTEGER,
                    start       INTEGER,
                    mute_start  INTEGER DEFAULT 0,
                    deaf_start  INTEGER DEFAULT 0,
                    afk_start   INTEGER DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            # Migrate: add new columns if they don't exist yet
            for col in ("mute_start", "deaf_start", "afk_start"):
                try:
                    await db.execute(
                        f"ALTER TABLE voice_sessions ADD COLUMN {col} INTEGER DEFAULT 0"
                    )
                except Exception:
                    pass

            # voice_minutes — accumulated time per user per day
            await db.execute("""
                CREATE TABLE IF NOT EXISTS voice_minutes (
                    guild_id INTEGER,
                    user_id  INTEGER,
                    date     TEXT,
                    minutes  INTEGER DEFAULT 0,
                    muted    INTEGER DEFAULT 0,
                    deafened INTEGER DEFAULT 0,
                    afk      INTEGER DEFAULT 0,
                    PRIMARY KEY (guild_id, user_id, date)
                )
            """)
            # Migrate: add new columns if they don't exist yet
            for col in ("muted", "deafened", "afk"):
                try:
                    await db.execute(
                        f"ALTER TABLE voice_minutes ADD COLUMN {col} INTEGER DEFAULT 0"
                    )
                except Exception:
                    pass

            await db.commit()

    # ── shared helpers ────────────────────────────────────────────────────────

    def _build_container(self, text: str, thumbnail_url: str = None) -> Container:
        if thumbnail_url:
            section = Section(
                TextDisplay(text),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=thumbnail_url),
                    description="Thumbnail",
                ),
                id=1,
            )
        else:
            section = Section(TextDisplay(text), id=1)
        return Container(
            section,
            Separator(),
            TextDisplay("-# Made with ❤️ by AxioN Development"),
        )

    async def _send_layout(self, ctx, container: Container):
        view = LayoutView(timeout=None)
        view.add_item(container)
        await ctx.send(view=view, allowed_mentions=discord.AllowedMentions.none())

    async def _send_paginated_leaderboard(self, ctx, rows, title, subtitle, footer_tag, kind="messages"):
        if not rows:
            embed = discord.Embed(title=title, description="No data found for this period.", color=0x5865F2)
            return await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        lb_view = LeaderboardView(ctx, rows, title, subtitle, footer_tag, kind)
        view    = lb_view if lb_view.total_pages > 1 else discord.ui.View()
        await ctx.send(
            embed=lb_view._build_embed(), view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    # ── DB write helpers ──────────────────────────────────────────────────────

    async def _flush_session(self, db, guild_id: int, user_id: int, now_ts: int, today: str):
        """Commit elapsed time from an active session row into voice_minutes."""
        async with db.execute(
            "SELECT start, mute_start, deaf_start, afk_start FROM voice_sessions "
            "WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            return

        start, mute_start, deaf_start, afk_start = row

        total_secs = max(0, now_ts - start)
        minutes    = max(1, total_secs // 60)

        muted_mins   = max(0, (now_ts - mute_start) // 60) if mute_start else 0
        deafened_mins = max(0, (now_ts - deaf_start) // 60) if deaf_start else 0
        afk_mins     = max(0, (now_ts - afk_start) // 60) if afk_start else 0

        await db.execute(
            "INSERT OR IGNORE INTO voice_minutes (guild_id, user_id, date, minutes, muted, deafened, afk) "
            "VALUES (?, ?, ?, 0, 0, 0, 0)",
            (guild_id, user_id, today),
        )
        await db.execute(
            "UPDATE voice_minutes SET minutes = minutes + ?, muted = muted + ?, "
            "deafened = deafened + ?, afk = afk + ? "
            "WHERE guild_id = ? AND user_id = ? AND date = ?",
            (minutes, muted_mins, deafened_mins, afk_mins, guild_id, user_id, today),
        )
        await db.execute(
            "DELETE FROM voice_sessions WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )

    async def _start_session(self, db, guild_id: int, user_id: int, channel_id: int,
                             now_ts: int, is_muted: bool, is_deafened: bool, is_afk: bool):
        await db.execute(
            "INSERT OR REPLACE INTO voice_sessions "
            "(guild_id, user_id, channel_id, start, mute_start, deaf_start, afk_start) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                guild_id, user_id, channel_id, now_ts,
                now_ts if is_muted    else 0,
                now_ts if is_deafened else 0,
                now_ts if is_afk      else 0,
            ),
        )

    async def _update_state(self, db, guild_id: int, user_id: int, now_ts: int, today: str,
                            field: str, started: bool):
        """Toggle a sub-state (muted/deafened/afk) mid-session."""
        async with db.execute(
            f"SELECT {field}_start FROM voice_sessions WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return

        col_start = row[0] or 0

        if started and col_start == 0:
            # state just turned ON — record start timestamp
            await db.execute(
                f"UPDATE voice_sessions SET {field}_start = ? WHERE guild_id = ? AND user_id = ?",
                (now_ts, guild_id, user_id),
            )
        elif not started and col_start > 0:
            # state just turned OFF — accumulate elapsed time
            elapsed_mins = max(0, (now_ts - col_start) // 60)
            col_map = {"mute": "muted", "deaf": "deafened", "afk": "afk"}
            db_col  = col_map.get(field, field)
            await db.execute(
                "INSERT OR IGNORE INTO voice_minutes (guild_id, user_id, date, minutes, muted, deafened, afk) "
                "VALUES (?, ?, ?, 0, 0, 0, 0)",
                (guild_id, user_id, today),
            )
            await db.execute(
                f"UPDATE voice_minutes SET {db_col} = {db_col} + ? "
                f"WHERE guild_id = ? AND user_id = ? AND date = ?",
                (elapsed_mins, guild_id, user_id, today),
            )
            await db.execute(
                f"UPDATE voice_sessions SET {field}_start = 0 WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )

    # ── listeners ─────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT 1 FROM blacklisted_channels WHERE guild_id = ? AND channel_id = ?",
                (message.guild.id, message.channel.id),
            ) as cur:
                if await cur.fetchone():
                    return
            today = datetime.utcnow().strftime("%Y-%m-%d")
            await db.execute(
                "INSERT OR IGNORE INTO messages (guild_id, user_id, date, count) VALUES (?, ?, ?, 0)",
                (message.guild.id, message.author.id, today),
            )
            await db.execute(
                "UPDATE messages SET count = count + 1 WHERE guild_id = ? AND user_id = ? AND date = ?",
                (message.guild.id, message.author.id, today),
            )
            await db.commit()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member,
                                    before: discord.VoiceState,
                                    after: discord.VoiceState):
        if member.bot or not member.guild:
            return

        guild_id = member.guild.id
        user_id  = member.id
        now_ts   = int(datetime.utcnow().timestamp())
        today    = datetime.utcnow().strftime("%Y-%m-%d")

        async with aiosqlite.connect(MESSAGES_DB) as db:

            # ── joined a channel ──────────────────────────────────────────────
            if before.channel is None and after.channel is not None:
                is_afk = (
                    member.guild.afk_channel is not None
                    and after.channel.id == member.guild.afk_channel.id
                )
                await self._start_session(
                    db, guild_id, user_id, after.channel.id, now_ts,
                    is_muted    = after.self_mute or after.mute,
                    is_deafened = after.self_deaf or after.deaf,
                    is_afk      = is_afk,
                )

            # ── left a channel ────────────────────────────────────────────────
            elif before.channel is not None and after.channel is None:
                await self._flush_session(db, guild_id, user_id, now_ts, today)

            # ── moved channels ────────────────────────────────────────────────
            elif (before.channel is not None and after.channel is not None
                  and before.channel.id != after.channel.id):
                await self._flush_session(db, guild_id, user_id, now_ts, today)
                is_afk = (
                    member.guild.afk_channel is not None
                    and after.channel.id == member.guild.afk_channel.id
                )
                await self._start_session(
                    db, guild_id, user_id, after.channel.id, now_ts,
                    is_muted    = after.self_mute or after.mute,
                    is_deafened = after.self_deaf or after.deaf,
                    is_afk      = is_afk,
                )

            # ── state changed within same channel ─────────────────────────────
            else:
                # Mute toggled
                was_muted = before.self_mute or before.mute
                now_muted = after.self_mute  or after.mute
                if was_muted != now_muted:
                    await self._update_state(db, guild_id, user_id, now_ts, today, "mute", now_muted)

                # Deafen toggled
                was_deaf = before.self_deaf or before.deaf
                now_deaf = after.self_deaf  or after.deaf
                if was_deaf != now_deaf:
                    await self._update_state(db, guild_id, user_id, now_ts, today, "deaf", now_deaf)

            await db.commit()

    # ── voice stats command ───────────────────────────────────────────────────

    @commands.command(name="voicestats", aliases=["vs", "voicetime", "v"])
    async def voicestats(self, ctx, member: discord.Member = None):
        """Shows detailed voice stats for a user."""
        member   = member or ctx.author
        guild_id = ctx.guild.id
        today    = datetime.utcnow().strftime("%Y-%m-%d")

        # week start (Monday)
        now          = datetime.utcnow()
        week_start   = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")

        async with aiosqlite.connect(MESSAGES_DB) as db:
            # all-time
            async with db.execute(
                "SELECT SUM(minutes), SUM(muted), SUM(deafened), SUM(afk) "
                "FROM voice_minutes WHERE guild_id = ? AND user_id = ?",
                (guild_id, member.id),
            ) as cur:
                row = await cur.fetchone()
            at_total, at_muted, at_deaf, at_afk = (
                row[0] or 0, row[1] or 0, row[2] or 0, row[3] or 0
            )

            # daily
            async with db.execute(
                "SELECT minutes, muted, deafened, afk FROM voice_minutes "
                "WHERE guild_id = ? AND user_id = ? AND date = ?",
                (guild_id, member.id, today),
            ) as cur:
                row = await cur.fetchone()
            d_total, d_muted, d_deaf, d_afk = (
                row[0] or 0, row[1] or 0, row[2] or 0, row[3] or 0
            ) if row else (0, 0, 0, 0)

            # weekly
            async with db.execute(
                "SELECT SUM(minutes), SUM(muted), SUM(deafened), SUM(afk) "
                "FROM voice_minutes WHERE guild_id = ? AND user_id = ? AND date >= ?",
                (guild_id, member.id, week_start),
            ) as cur:
                row = await cur.fetchone()
            w_total, w_muted, w_deaf, w_afk = (
                row[0] or 0, row[1] or 0, row[2] or 0, row[3] or 0
            )

        lines = [
            f"### {member.display_name}'s Voice Stats\n",
            f"{member.display_name} spent a total of **{_fmt(at_total)}** in voice channels!\n",

            f"**All Time Breakdown:**",
            f"> ▶ · Total: **{_fmt(at_total)}**",
            f"> ▶ · Muted: **{_fmt(at_muted)}**",
            f"> ▶ · Deafened: **{_fmt(at_deaf)}**",
            f"> ▶ · AFK: **{_fmt(at_afk)}**\n",

            f"**Daily Breakdown:**",
            f"> ▶ · Total: **{_fmt(d_total)}**",
            f"> ▶ · Muted: **{_fmt(d_muted)}**",
            f"> ▶ · Deafened: **{_fmt(d_deaf)}**",
            f"> ▶ · AFK: **{_fmt(d_afk)}**\n",

            f"**Weekly Breakdown:**",
            f"> ▶ · Total: **{_fmt(w_total)}**",
            f"> ▶ · Muted: **{_fmt(w_muted)}**",
            f"> ▶ · Deafened: **{_fmt(w_deaf)}**",
            f"> ▶ · AFK: **{_fmt(w_afk)}**",
        ]

        lv   = discord.ui.LayoutView(timeout=None)
        cont = discord.ui.Container(accent_color=0x5865F2)

        if member.display_avatar:
            sec = discord.ui.Section(
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                    description=f"{member.display_name} avatar",
                )
            )
            sec.add_item(discord.ui.TextDisplay("\n".join(lines)))
            cont.add_item(sec)
        else:
            cont.add_item(discord.ui.TextDisplay("\n".join(lines)))

        cont.add_item(discord.ui.Separator())
        cont.add_item(discord.ui.TextDisplay(
            "-# Voice state are being updated at real time"
        ))
        lv.add_item(cont)
        await ctx.send(view=lv, allowed_mentions=discord.AllowedMentions.none())

    # ── message stat commands ─────────────────────────────────────────────────

    async def get_messages_layout(self, ctx, member: discord.Member = None) -> Container:
        member = member or ctx.author
        today  = datetime.utcnow().strftime("%Y-%m-%d")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT date, count FROM messages WHERE guild_id = ? AND user_id = ?",
                (ctx.guild.id, member.id),
            ) as cur:
                data = await cur.fetchall()
        if not data:
            return self._build_container(
                f"# **AxioN Message Tracker**\n"
                f"> {member.display_name} has no recorded messages.",
                member.display_avatar.url,
            )
        total       = sum(r[1] for r in data)
        today_count = sum(r[1] for r in data if r[0] == today)
        unique_days = set(r[0] for r in data)
        daily_avg   = round(total / len(unique_days), 2) if unique_days else 0
        return self._build_container(
            f"# **AxioN Message Tracker**\n"
            f"> **User**: {member.display_name}\n"
            f"> **Total Messages**: {total:,}\n"
            f"> **Daily Average**: {daily_avg:,}\n"
            f"> **Today's Messages**: {today_count:,}",
            member.display_avatar.url,
        )

    async def get_blacklist_layout(self, ctx) -> Container:
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT channel_id FROM blacklisted_channels WHERE guild_id = ?",
                (ctx.guild.id,),
            ) as cur:
                rows = await cur.fetchall()
        channels = "\n".join(f"> <#{r[0]}>" for r in rows) if rows else "> No blacklisted channels."
        return self._build_container(
            f"# **AxioN Blacklist Tracker**\n"
            f"> Blacklisted channels:\n{channels}"
        )

    @commands.command(name="messages", aliases=["m", "msg", "msgs"])
    async def messages(self, ctx, member: discord.Member = None):
        container = await self.get_messages_layout(ctx, member)
        await self._send_layout(ctx, container)

    @commands.command(name="addmessages", aliases=["addmsg", "addmsgs", "addmessage"])
    @commands.has_permissions(administrator=True)
    async def addmessages(self, ctx, member: discord.Member, count: int):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            await db.execute(
                "INSERT OR IGNORE INTO messages (guild_id, user_id, date, count) VALUES (?, ?, ?, 0)",
                (ctx.guild.id, member.id, today),
            )
            await db.execute(
                "UPDATE messages SET count = count + ? WHERE guild_id = ? AND user_id = ? AND date = ?",
                (count, ctx.guild.id, member.id, today),
            )
            await db.commit()
        container = self._build_container(
            f"# **AxioN Message Tracker**\n"
            f"> {EMOJIES['check']} Added **{count:,}** messages to {member.display_name}."
        )
        await self._send_layout(ctx, container)

    @commands.command(name="removemessages", aliases=["removemsg", "removemsgs", "removemessage"])
    @commands.has_permissions(administrator=True)
    async def removemessages(self, ctx, member: discord.Member, count: int):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT date, count FROM messages WHERE guild_id = ? AND user_id = ? ORDER BY date DESC",
                (ctx.guild.id, member.id),
            ) as cur:
                records = await cur.fetchall()
            remaining = count
            for date, row_count in records:
                if remaining <= 0:
                    break
                if row_count <= remaining:
                    await db.execute(
                        "DELETE FROM messages WHERE guild_id = ? AND user_id = ? AND date = ?",
                        (ctx.guild.id, member.id, date),
                    )
                    remaining -= row_count
                else:
                    await db.execute(
                        "UPDATE messages SET count = count - ? WHERE guild_id = ? AND user_id = ? AND date = ?",
                        (remaining, ctx.guild.id, member.id, date),
                    )
                    remaining = 0
            await db.commit()
        container = self._build_container(
            f"# **AxioN Message Tracker**\n"
            f"> {EMOJIES['check']} Removed **{count:,}** messages from {member.display_name}."
        )
        await self._send_layout(ctx, container)

    # ── leaderboards ──────────────────────────────────────────────────────────

    @commands.group(name="lb", aliases=["leaderboard"], invoke_without_command=True)
    async def leaderboard(self, ctx):
        await self.lb_messages(ctx)

    @leaderboard.command(name="m", aliases=["msg", "message", "messages"])
    async def lb_messages(self, ctx):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(count) as total FROM messages WHERE guild_id = ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id,),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Messages Leaderboard",
            "The messages are being updated in real-time!",
            "All-time total messages", "messages",
        )

    @leaderboard.command(name="daily", aliases=["dailymsg", "dailymessage", "dailymessages"])
    async def lb_daily(self, ctx):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, count FROM messages WHERE guild_id = ? AND date = ? ORDER BY count DESC",
                (ctx.guild.id, today),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Daily Messages Leaderboard",
            "The messages are being updated in real-time!",
            f"Messages sent today ({today})", "messages",
        )

    @leaderboard.command(name="monthly", aliases=["monthlymsg", "monthlymessage", "monthlymessages"])
    async def lb_monthly(self, ctx):
        current_month = datetime.utcnow().strftime("%Y-%m")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(count) as total FROM messages WHERE guild_id = ? AND date LIKE ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id, f"{current_month}%"),
            ) as cur:
                data = await cur.fetchall()
        month_name = datetime.utcnow().strftime("%B %Y")
        await self._send_paginated_leaderboard(
            ctx, data, "Monthly Messages Leaderboard",
            "The messages are being updated in real-time!",
            f"Messages sent in {month_name}", "messages",
        )

    @leaderboard.command(name="yearly", aliases=["yearlymsg", "yearlymessage", "yearlymessages"])
    async def lb_yearly(self, ctx):
        current_year = datetime.utcnow().strftime("%Y")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(count) as total FROM messages WHERE guild_id = ? AND date LIKE ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id, f"{current_year}%"),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Yearly Messages Leaderboard",
            "The messages are being updated in real-time!",
            f"Messages sent in {current_year}", "messages",
        )

    @leaderboard.command(name="voice", aliases=["v"])
    async def lb_voice(self, ctx):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(minutes) as total FROM voice_minutes WHERE guild_id = ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id,),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Voice Leaderboard",
            "Voice time is being updated in real-time!",
            "All-time total voice time", "voice",
        )

    @leaderboard.command(name="vdaily", aliases=["voicedaily"])
    async def lb_voice_daily(self, ctx):
        today = datetime.utcnow().strftime("%Y-%m-%d")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, minutes FROM voice_minutes WHERE guild_id = ? AND date = ? ORDER BY minutes DESC",
                (ctx.guild.id, today),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Daily Voice Leaderboard",
            "Voice time is being updated in real-time!",
            f"Voice time today ({today})", "voice",
        )

    @leaderboard.command(name="vmonthly", aliases=["voicemonthly"])
    async def lb_voice_monthly(self, ctx):
        current_month = datetime.utcnow().strftime("%Y-%m")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(minutes) as total FROM voice_minutes WHERE guild_id = ? AND date LIKE ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id, f"{current_month}%"),
            ) as cur:
                data = await cur.fetchall()
        month_name = datetime.utcnow().strftime("%B %Y")
        await self._send_paginated_leaderboard(
            ctx, data, "Monthly Voice Leaderboard",
            "Voice time is being updated in real-time!",
            f"Voice time in {month_name}", "voice",
        )

    @leaderboard.command(name="vyearly", aliases=["voiceyearly"])
    async def lb_voice_yearly(self, ctx):
        current_year = datetime.utcnow().strftime("%Y")
        async with aiosqlite.connect(MESSAGES_DB) as db:
            async with db.execute(
                "SELECT user_id, SUM(minutes) as total FROM voice_minutes WHERE guild_id = ? AND date LIKE ? "
                "GROUP BY user_id ORDER BY total DESC",
                (ctx.guild.id, f"{current_year}%"),
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Yearly Voice Leaderboard",
            "Voice time is being updated in real-time!",
            f"Voice time in {current_year}", "voice",
        )

    @leaderboard.command(name="invite", aliases=["i", "invites", "inv"])
    async def lb_invite(self, ctx):
        guild_id = ctx.guild.id
        table    = f"invites_{guild_id}"
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"""
                CREATE TABLE IF NOT EXISTS {table} (
                    user_id INTEGER PRIMARY KEY,
                    total   INTEGER DEFAULT 0,
                    fake    INTEGER DEFAULT 0,
                    left    INTEGER DEFAULT 0,
                    rejoin  INTEGER DEFAULT 0
                )
            """)
            await db.commit()
            async with db.execute(
                f"SELECT user_id, total FROM {table} ORDER BY total DESC"
            ) as cur:
                data = await cur.fetchall()
        await self._send_paginated_leaderboard(
            ctx, data, "Invite Leaderboard",
            "Top inviters in this server!",
            "All-time total invites", "invites",
        )

    # ── blacklist commands ────────────────────────────────────────────────────

    @commands.command(name="blacklistchannel")
    @commands.has_permissions(administrator=True)
    async def blacklistchannel(self, ctx, channel_id: int):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            await db.execute(
                "INSERT OR IGNORE INTO blacklisted_channels (guild_id, channel_id) VALUES (?, ?)",
                (ctx.guild.id, channel_id),
            )
            await db.commit()
        await self._send_layout(ctx, self._build_container(
            f"# **AxioN Blacklist Tracker**\n"
            f"> {EMOJIES['check']} Channel <#{channel_id}> has been blacklisted."
        ))

    @commands.command(name="unblacklistchannel")
    @commands.has_permissions(administrator=True)
    async def unblacklistchannel(self, ctx, channel: str = None):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            if channel and channel.lower() == "all":
                await db.execute(
                    "DELETE FROM blacklisted_channels WHERE guild_id = ?", (ctx.guild.id,)
                )
                await db.commit()
                msg = "All channels have been unblacklisted."
            else:
                try:
                    cid = int(channel.strip("<#>")) if channel else None
                    if cid is None:
                        raise ValueError
                except (ValueError, AttributeError):
                    return await ctx.send("Please provide a valid channel mention/ID or `all`.")
                await db.execute(
                    "DELETE FROM blacklisted_channels WHERE guild_id = ? AND channel_id = ?",
                    (ctx.guild.id, cid),
                )
                await db.commit()
                msg = f"Channel <#{cid}> has been unblacklisted."
        await self._send_layout(ctx, self._build_container(
            f"# **AxioN Blacklist Tracker**\n> {EMOJIES['check']} {msg}"
        ))

    @commands.command(name="blacklistedchannels")
    async def blacklistedchannels(self, ctx):
        container = await self.get_blacklist_layout(ctx)
        await self._send_layout(ctx, container)

    # ── clear commands ────────────────────────────────────────────────────────

    @commands.command(name="clearmsg", aliases=["delmsg", "deletemsg", "clearmessages", "clearmsgs"])
    @commands.has_permissions(administrator=True)
    async def clearmsg(self, ctx, member: discord.Member, amount: str = "all"):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            if amount.lower() == "all":
                await db.execute(
                    "DELETE FROM messages WHERE guild_id = ? AND user_id = ?",
                    (ctx.guild.id, member.id),
                )
                await db.commit()
                return await self._send_layout(ctx, self._build_container(
                    f"# **AxioN Message Tracker**\n"
                    f"> {EMOJIES['check']} Cleared **all** message data for {member.display_name}."
                ))
            try:
                amount_int = int(amount)
                if amount_int <= 0:
                    raise ValueError
            except ValueError:
                return await self._send_layout(ctx, self._build_container(
                    f"# **AxioN Message Tracker**\n"
                    f"> {EMOJIES['cross']} Please provide a valid number or `all`."
                ))
            async with db.execute(
                "SELECT date, count FROM messages WHERE guild_id = ? AND user_id = ? ORDER BY date DESC",
                (ctx.guild.id, member.id),
            ) as cur:
                records = await cur.fetchall()
            total_messages = sum(r[1] for r in records)
            if total_messages == 0:
                return await self._send_layout(ctx, self._build_container(
                    f"# **AxioN Message Tracker**\n"
                    f"> {EMOJIES['cross']} {member.display_name} has no message data to clear."
                ))
            if amount_int >= total_messages:
                await db.execute(
                    "DELETE FROM messages WHERE guild_id = ? AND user_id = ?",
                    (ctx.guild.id, member.id),
                )
                await db.commit()
                return await self._send_layout(ctx, self._build_container(
                    f"# **AxioN Message Tracker**\n"
                    f"> {EMOJIES['check']} Cleared **{total_messages:,}** messages for {member.display_name} (all available)."
                ))
            remaining = amount_int
            for date, count in records:
                if remaining <= 0:
                    break
                if count <= remaining:
                    await db.execute(
                        "DELETE FROM messages WHERE guild_id = ? AND user_id = ? AND date = ?",
                        (ctx.guild.id, member.id, date),
                    )
                    remaining -= count
                else:
                    await db.execute(
                        "UPDATE messages SET count = count - ? WHERE guild_id = ? AND user_id = ? AND date = ?",
                        (remaining, ctx.guild.id, member.id, date),
                    )
                    remaining = 0
            await db.commit()
        await self._send_layout(ctx, self._build_container(
            f"# **AxioN Message Tracker**\n"
            f"> {EMOJIES['check']} Cleared **{amount_int:,}** messages for {member.display_name}."
        ))

    @commands.command(name="resetmymessages", aliases=["rmm", "clearmymessages", "clearmymessage"])
    async def resetmymessages(self, ctx):
        async with aiosqlite.connect(MESSAGES_DB) as db:
            await db.execute(
                "DELETE FROM messages WHERE guild_id = ? AND user_id = ?",
                (ctx.guild.id, ctx.author.id),
            )
            await db.commit()
        await self._send_layout(ctx, self._build_container(
            f"# **AxioN Message Tracker**\n"
            f"> {EMOJIES['check']} Your messages have been reset."
        ))

    # ── error handlers ────────────────────────────────────────────────────────

    @addmessages.error
    @removemessages.error
    @blacklistchannel.error
    @unblacklistchannel.error
    @clearmsg.error
    async def admin_command_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await self._send_layout(ctx, self._build_container(
                f"# **AxioN Message Tracker**\n"
                f"> {EMOJIES['cross']} You need **Administrator** permission to use this command."
            ))
        elif isinstance(error, commands.MemberNotFound):
            await self._send_layout(ctx, self._build_container(
                f"# **AxioN Message Tracker**\n"
                f"> {EMOJIES['cross']} Member not found."
            ))


async def setup(bot):
    await bot.add_cog(Messages(bot))