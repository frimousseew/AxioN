from discord.ext import commands, tasks
from discord import ui
import discord
import aiosqlite
import random
import string
from typing import Optional
from datetime import datetime, timedelta
from utils.config import OWNER_IDS


def load_owner_ids():
    return OWNER_IDS


async def is_staff(user, staff_ids):
    return user.id in staff_ids


async def is_owner_or_staff(ctx):
    return await is_staff(ctx.author, ctx.cog.staff) or ctx.author.id in OWNER_IDS


def parse_duration(duration_str: str):
    """
    Parse a duration string like 1m, 1min, 1h, 1d, 1w, 1y into a timedelta.
    Returns (timedelta, human_readable_str) or raises ValueError.
    """
    duration_str = duration_str.strip().lower()
    units = {
        "min": timedelta(minutes=1),
        "h": timedelta(hours=1),
        "d": timedelta(days=1),
        "w": timedelta(weeks=1),
        "m": timedelta(days=30),
        "y": timedelta(days=365),
    }
    labels = {
        "min": "Minute(s)",
        "h": "Hour(s)",
        "d": "Day(s)",
        "w": "Week(s)",
        "m": "Month(s)",
        "y": "Year(s)",
    }
    for suffix in sorted(units.keys(), key=len, reverse=True):
        if duration_str.endswith(suffix):
            num_str = duration_str[: -len(suffix)]
            if num_str.isdigit():
                num = int(num_str)
                return units[suffix] * num, f"{num} {labels[suffix]}"
    raise ValueError(f"Invalid duration: `{duration_str}`. Examples: `1m`, `1h`, `1d`, `1w`, `1y`, `10min`")


def generate_code(length=16):
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choices(chars, k=length))


# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    if title:
        text += f"### {title}\n"
    text += description
    c.add_item(ui.TextDisplay(text))
    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))
    view.add_item(c)
    return view


# ─── Custom V2 Paginator ─────────────────────────────────────────────────────

class V2Paginator(ui.LayoutView):
    def __init__(self, entries: list[str], title: str, author: discord.User):
        super().__init__(timeout=120)
        self.entries = entries
        self.title = title
        self.author = author
        self.per_page = 10
        self.max_pages = max(1, (len(entries) + self.per_page - 1) // self.per_page)
        self.current_page = 1

        self.container = ui.Container()
        self.text_display = ui.TextDisplay(self.get_page_content())
        self.container.add_item(self.text_display)

        self.container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        self.prev_btn = ui.Button(label="Previous", style=discord.ButtonStyle.blurple, disabled=True)
        self.next_btn = ui.Button(label="Next", style=discord.ButtonStyle.blurple, disabled=self.max_pages <= 1)

        self.prev_btn.callback = self.go_prev
        self.next_btn.callback = self.go_next

        self.container.add_item(ui.ActionRow(self.prev_btn, self.next_btn))
        self.add_item(self.container)

    def get_page_content(self):
        start = (self.current_page - 1) * self.per_page
        end = start + self.per_page
        page_entries = self.entries[start:end]
        content = "\n".join(page_entries)
        return f"### {self.title} (Page {self.current_page}/{self.max_pages})\n\n{content}\n\n-#  Requested by {self.author.display_name} "

    async def update_view(self, interaction: discord.Interaction):
        if interaction.user != self.author:
            return await interaction.response.send_message("This menu is not for you.", ephemeral=True)
        self.prev_btn.disabled = self.current_page == 1
        self.next_btn.disabled = self.current_page == self.max_pages
        
        # Remove old TextDisplay and add the new one with updated content
        self.container.clear_items()
        self.text_display = ui.TextDisplay(self.get_page_content())
        self.container.add_item(self.text_display)
        self.container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        self.container.add_item(ui.ActionRow(self.prev_btn, self.next_btn))
        
        await interaction.response.edit_message(view=self)

    async def go_prev(self, interaction: discord.Interaction):
        self.current_page -= 1
        await self.update_view(interaction)

    async def go_next(self, interaction: discord.Interaction):
        self.current_page += 1
        await self.update_view(interaction)


# ─── Time Select (np add) ────────────────────────────────────────────────────

class TimeSelect(ui.Select):
    def __init__(self, user, db_path, author):
        super().__init__(placeholder="Select the duration")
        self.user = user
        self.db_path = db_path
        self.author = author

        self.options = [
            discord.SelectOption(label="10 Minutes", description="Trial for 10 minutes", value="10m"),
            discord.SelectOption(label="1 Week", description="No prefix for 1 week", value="1w"),
            discord.SelectOption(label="3 Weeks", description="No prefix for 3 weeks", value="3w"),
            discord.SelectOption(label="1 Month", description="No prefix for 1 Month", value="1m"),
            discord.SelectOption(label="3 Months", description="No prefix for 3 Months.", value="3m"),
            discord.SelectOption(label="6 Months", description="No prefix for 6 Months.", value="6m"),
            discord.SelectOption(label="1 Year", description="No prefix for 1 Year.", value="1y"),
            discord.SelectOption(label="3 Years", description="No prefix for 3 Years.", value="3y"),
            discord.SelectOption(label="Lifetime", description="No prefix Permanently.", value="lifetime"),
        ]

    async def callback(self, interaction: discord.Interaction):
        if interaction.user != self.author:
            return await interaction.response.send_message("You can't select this option.", ephemeral=True)

        duration_mapping = {
            "10m": timedelta(minutes=10),
            "1w": timedelta(weeks=1),
            "3w": timedelta(weeks=3),
            "1m": timedelta(days=30),
            "3m": timedelta(days=90),
            "6m": timedelta(days=180),
            "1y": timedelta(days=365),
            "3y": timedelta(days=365 * 3),
            "lifetime": None,
        }

        selected_duration = self.values[0]
        expiry_time = None

        if selected_duration != "lifetime":
            expiry_time = datetime.utcnow() + duration_mapping[selected_duration]
            expiry_str = expiry_time.isoformat()
        else:
            expiry_str = None

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT INTO np (id, expiry_time) VALUES (?, ?)", (self.user.id, expiry_str))
            await db.commit()

        expiry_text = "**Lifetime**" if selected_duration == "lifetime" else f"{expiry_time.strftime('%Y-%m-%d %H:%M:%S')} UTC"
        expiry_timestamp = "None (Permanent)" if selected_duration == "lifetime" else f"<t:{int(expiry_time.timestamp())}:f>"

        guild = interaction.client.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(self.user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role:
                    await member.add_roles(role, reason="No prefix added")

        log_channel = interaction.client.get_channel(1463706496302055540)
        if log_channel:
            log_view = v2_msg(
                "User Added to No Prefix",
                f"**User**: {self.user.mention} ({self.user.id})\n\n"
                f"**Added By**: {self.author.mention}\n"
                f"<:MekoTimer:1575871857880600667> **Expiry Time**: {expiry_text}\n"
                f"<a:Lovebite_pink_arrow:1575879733705572493> **Timestamp**: {expiry_timestamp}\n\n"
                f"<:tec_add:1458836818614030398> **Tier**: **{self.values[0].upper()}**"
            )
            await log_channel.send(view=log_view)

        res_view = v2_msg(
            "Added No Prefix",
            f"**Added Global No Prefix**:\n"
            f"**User**: {self.user.mention} (ID: {self.user.id})\n\n"
            f"__**Additional Info**__:\n"
            f"**Added By**: {self.author.mention}\n"
            f"<:MekoTimer:1575871857880600667> **Expiry Time:** {expiry_text}\n"
            f"**Timestamp:** {expiry_timestamp}\n\n"
            f"-# DM will be sent to the user in case No prefix is expired."
        )
        await interaction.response.edit_message(embed=None, view=res_view)


class TimeSelectView(ui.LayoutView):
    def __init__(self, user, db_path, author):
        super().__init__()
        self.user = user
        self.db_path = db_path
        self.author = author

        c = ui.Container()
        c.add_item(ui.TextDisplay("### Select No Prefix Duration\n**Choose the duration for how long no-prefix should be enabled for this user:**"))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.ActionRow(TimeSelect(user, db_path, author)))
        self.add_item(c)


# ─── Persistent Claim Button (np embed) ──────────────────────────────────────

class PersistentClaimView(ui.LayoutView):
    def __init__(self, embed_id: str, duration_seconds: int, duration_label: str, db_path: str):
        super().__init__(timeout=None)
        self.embed_id = embed_id
        self.duration_seconds = duration_seconds
        self.duration_label = duration_label
        self.db_path = db_path

        c = ui.Container()
        c.add_item(ui.TextDisplay(
            f"### <a:Giveaway:1575879611714379897> Free No Prefix!\n"
            f"**<a:Lovebite_pink_arrow:1575879733705572493> Click the button below to claim your free No Prefix!**\n\n"
            f"<:MekoTimer:1575871857880600667> **Duration**: **{duration_label}**\n\n"
            f"<:B2R_Arrow:1575879470701617186> Use bot commands without any prefix\n"
            f"<:B2R_Arrow:1575879470701617186> One claim per user\n"
            f"<:B2R_Arrow:1575879470701617186> Cannot be claimed if you already have NP active\n\n"
            f"-# *Limited — first come, first served!*\n"
            f"-# AxioN — No Free Prefix"
        ))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        btn = ui.Button(
            label="Claim Free Non Prefix",
            style=discord.ButtonStyle.success,
            custom_id=f"cnp_{embed_id}"
        )
        btn.callback = self.claim_callback
        c.add_item(ui.ActionRow(btn))
        self.add_item(c)

    async def claim_callback(self, interaction: discord.Interaction):
        user = interaction.user

        async with aiosqlite.connect(self.db_path) as db:
            # check embed usage limits
            async with db.execute("SELECT max_uses, uses FROM np_embeds WHERE embed_id = ?", (self.embed_id,)) as cur:
                row = await cur.fetchone()
            if row:
                max_uses, uses = row
                if max_uses and uses >= max_uses:
                    err_view = v2_msg("Error", "<:crossx:1531646651163217920> This embed has reached its maximum number of uses.")
                    return await interaction.response.send_message(view=err_view, ephemeral=True)

            async with db.execute("SELECT id FROM np WHERE id = ?", (user.id,)) as cursor:
                if await cursor.fetchone():
                    err_view = v2_msg("Error", "<:crossx:1531646651163217920> You already have an active No Prefix!")
                    return await interaction.response.send_message(view=err_view, ephemeral=True)

            delta = timedelta(seconds=self.duration_seconds)
            expiry_time = datetime.utcnow() + delta

            await db.execute("INSERT INTO np (id, expiry_time) VALUES (?, ?)", (user.id, expiry_time.isoformat()))
            # increment uses
            await db.execute("UPDATE np_embeds SET uses = uses + 1 WHERE embed_id = ?", (self.embed_id,))
            await db.commit()

        guild = interaction.client.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role:
                    await member.add_roles(role, reason="Claimed NP via embed button")

        expiry_timestamp = f"<t:{int(expiry_time.timestamp())}:f>"

        res_view = v2_msg(
            "<:tec_add:1458836818614030398> No Prefix Claimed!",
            f"You've successfully claimed **{self.duration_label}** of Global No Prefix!\n\n"
            f"<:MekoTimer:1575871857880600667> **Expires**: {expiry_timestamp}\n\n"
            f"You can now use bot commands without a prefix.\n\n"
            f"-# AxioN - No Prefix"
        )
        await interaction.response.send_message(view=res_view, ephemeral=True)

        log_channel = interaction.client.get_channel(1463706496302055540)
        if log_channel:
            log_view = v2_msg(
                "NP Claimed via View",
                f"**User**: {user.mention} (ID: {user.id})\n"
                f"**Duration**: {self.duration_label}\n"
                f"<:MekoTimer:1575871857880600667> **Expires**: {expiry_timestamp}"
            )
            await log_channel.send(view=log_view)


# ─── Cog ─────────────────────────────────────────────────────────────────────

class NoPrefix(commands.Cog):
    def __init__(self, client):
        self.client = client
        self.staff = set()
        self.db_path = "db/np.db"
        self.client.loop.create_task(self.load_staff())
        self.client.loop.create_task(self.setup_database())
        self.expiry_check.start()

    async def setup_database(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""CREATE TABLE IF NOT EXISTS np (id INTEGER PRIMARY KEY)""")
            async with db.execute("PRAGMA table_info(np);") as cursor:
                columns = [info[1] for info in await cursor.fetchall()]

            if "expiry_time" not in columns:
                await db.execute("ALTER TABLE np ADD COLUMN expiry_time TEXT NULL;")

            if "enabled" not in columns:
                await db.execute("ALTER TABLE np ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1;")

            await db.execute("UPDATE np SET expiry_time = NULL WHERE expiry_time IS NULL;")

            await db.execute("""CREATE TABLE IF NOT EXISTS autonp (guild_id INTEGER PRIMARY KEY)""")
            await db.execute("""
                CREATE TABLE IF NOT EXISTS np_codes (
                    code TEXT PRIMARY KEY,
                    duration_seconds INTEGER NOT NULL,
                    duration_label TEXT NOT NULL,
                    created_by INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    used_by INTEGER NULL,
                    used_at TEXT NULL
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS np_embeds (
                    embed_id TEXT PRIMARY KEY,
                    duration_seconds INTEGER NOT NULL,
                    duration_label TEXT NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER,
                    created_at TEXT NOT NULL,
                    max_uses INTEGER NOT NULL DEFAULT 0,
                    uses INTEGER NOT NULL DEFAULT 0
                )
            """)
            await db.commit()

        await self.load_persistent_views()
        await self._migrate_np_embeds_columns()

    async def load_persistent_views(self):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT embed_id, duration_seconds, duration_label FROM np_embeds") as cursor:
                rows = await cursor.fetchall()

        for embed_id, duration_seconds, duration_label in rows:
            view = PersistentClaimView(embed_id, duration_seconds, duration_label, self.db_path)
            self.client.add_view(view)

    async def _migrate_np_embeds_columns(self):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("PRAGMA table_info(np_embeds);") as cursor:
                cols = [info[1] for info in await cursor.fetchall()]
            if "max_uses" not in cols:
                await db.execute("ALTER TABLE np_embeds ADD COLUMN max_uses INTEGER NOT NULL DEFAULT 0;")
            if "uses" not in cols:
                await db.execute("ALTER TABLE np_embeds ADD COLUMN uses INTEGER NOT NULL DEFAULT 0;")
            await db.commit()

    async def load_staff(self):
        await self.client.wait_until_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM staff") as cursor:
                self.staff = {row[0] for row in await cursor.fetchall()}

    # ─── Expiry Task ──────────────────────────────────────────────────────────

    @tasks.loop(minutes=10)
    async def expiry_check(self):
        async with aiosqlite.connect(self.db_path) as db:
            now = datetime.utcnow().isoformat()
            async with db.execute("SELECT id FROM np WHERE expiry_time IS NOT NULL AND expiry_time <= ?", (now,)) as cursor:
                expired_users = [row[0] for row in await cursor.fetchall()]

            if expired_users:
                await db.execute("DELETE FROM np WHERE id IN ({})".format(",".join("?" * len(expired_users))), expired_users)
                await db.commit()

                for user_id in expired_users:
                    user = self.client.get_user(user_id)
                    if user:
                        log_channel = self.client.get_channel(1463706496302055540)
                        if log_channel:
                            log_view = v2_msg(
                                "No Prefix Expired",
                                f"**User**: {user.mention} (ID: {user.id})\n\n"
                                f"**Removed By**: Auto Expiry\n\n"
                                f"-# No Prefix Removal Log"
                            )
                            await log_channel.send(content="<#1463706496302055540>", view=log_view)

                        guild = self.client.get_guild(699587669059174461)
                        if guild:
                            member = guild.get_member(user.id)
                            if member:
                                role = guild.get_role(1295883122902302771)
                                if role in member.roles:
                                    await member.remove_roles(role)

                        dm_view = v2_msg(
                            "No Prefix Expired",
                            "<a:WARN:1575859117623353424> Your No Prefix status has **Expired**. You will now require the prefix to use commands.\n\n"
                            "-# AxioN - No Prefix, Join support to regain access."
                        )
                        support_btn = ui.Button(label="Support", style=discord.ButtonStyle.link, url="https://discord.gg/rxb5vXp5dg")
                        c = dm_view.children[0]
                        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
                        c.add_item(ui.ActionRow(support_btn))

                        try:
                            await user.send(content=f"{user.mention}", view=dm_view)
                        except (discord.Forbidden, discord.HTTPException):
                            pass

    @expiry_check.before_loop
    async def before_expiry_check(self):
        await self.client.wait_until_ready()

    # ─── np group ────────────────────────────────────────────────────────────

    @commands.group(name="np", help="Manage no-prefix users.")
    async def _np(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    # ─── np list ─────────────────────────────────────────────────────────────

    @_np.command(name="list", help="List all no-prefix users.")
    @commands.check(is_owner_or_staff)
    async def np_list(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np") as cursor:
                ids = [row[0] for row in await cursor.fetchall()]

        if not ids:
            return await ctx.reply(
                view=v2_msg("No Prefix Users", "No users in the no-prefix list.", ctx.author), 
                mention_author=False
            )

        entries = [f"`#{i+1}` <@{uid}> (ID: {uid})" for i, uid in enumerate(ids)]
        view = V2Paginator(entries, f"No Prefix Users [{len(ids)}]", ctx.author)
        
        # Added allowed_mentions here to kill the pings
        await ctx.reply(view=view, mention_author=False, allowed_mentions=discord.AllowedMentions.none())

    @_np.command(name="toggle", help="Toggle your No Prefix on/off via buttons.")
    async def np_toggle(self, ctx):
        class ToggleView(ui.LayoutView):
            def __init__(self, author, db_path, client):
                super().__init__(timeout=120)
                self.author = author
                self.db_path = db_path
                self.client = client

                c = ui.Container()
                c.add_item(ui.TextDisplay("### Toggle No Prefix\nUse the buttons below to enable or disable your No Prefix."))
                c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

                enable_btn = ui.Button(label="Enable", style=discord.ButtonStyle.success)
                disable_btn = ui.Button(label="Disable", style=discord.ButtonStyle.danger)

                enable_btn.callback = self.enable_callback
                disable_btn.callback = self.disable_callback

                c.add_item(ui.ActionRow(enable_btn, disable_btn))
                self.add_item(c)

            async def enable_callback(self, interaction: discord.Interaction):
                if interaction.user != self.author:
                    return await interaction.response.send_message("This menu is not for you.", ephemeral=True)

                async with aiosqlite.connect(self.db_path) as db:
                    async with db.execute("SELECT id FROM np WHERE id = ?", (self.author.id,)) as cursor:
                        if not await cursor.fetchone():
                            return await interaction.response.send_message(view=v2_msg("Error", "You don't have No Prefix active.", self.author), ephemeral=True)
                    await db.execute("UPDATE np SET enabled = 1 WHERE id = ?", (self.author.id,))
                    await db.commit()

                guild = interaction.client.get_guild(699587669059174461)
                if guild:
                    member = guild.get_member(self.author.id)
                    if member:
                        role = guild.get_role(1295883122902302771)
                        if role:
                            await member.add_roles(role, reason="User enabled No Prefix")

                await interaction.response.edit_message(view=v2_msg("No Prefix Enabled", "Your No Prefix has been enabled.", self.author))

            async def disable_callback(self, interaction: discord.Interaction):
                if interaction.user != self.author:
                    return await interaction.response.send_message("This menu is not for you.", ephemeral=True)

                async with aiosqlite.connect(self.db_path) as db:
                    async with db.execute("SELECT id FROM np WHERE id = ?", (self.author.id,)) as cursor:
                        if not await cursor.fetchone():
                            return await interaction.response.send_message(view=v2_msg("Error", "You don't have No Prefix active.", self.author), ephemeral=True)
                    await db.execute("UPDATE np SET enabled = 0 WHERE id = ?", (self.author.id,))
                    await db.commit()

                guild = interaction.client.get_guild(699587669059174461)
                if guild:
                    member = guild.get_member(self.author.id)
                    if member:
                        role = guild.get_role(1295883122902302771)
                        if role in member.roles:
                            await member.remove_roles(role, reason="User disabled No Prefix")

                await interaction.response.edit_message(view=v2_msg("No Prefix Disabled", "Your No Prefix has been disabled.", self.author))

        await ctx.reply(view=ToggleView(ctx.author, self.db_path, self.client))

    # ─── np add ──────────────────────────────────────────────────────────────

    @_np.command(name="add", help="Add a user to no-prefix with a duration dropdown.")
    @commands.check(is_owner_or_staff)
    async def np_add(self, ctx, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np WHERE id = ?", (user.id,)) as cursor:
                if await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Error", f"**{user.mention}** is already in the No Prefix list.", ctx.author))

        view = TimeSelectView(user, self.db_path, ctx.author)
        await ctx.reply(view=view)

    # ─── np remove ───────────────────────────────────────────────────────────

    @_np.command(name="remove", help="Remove a user from no-prefix.")
    @commands.check(is_owner_or_staff)
    async def np_remove(self, ctx, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np WHERE id = ?", (user.id,)) as cursor:
                if not await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Error", f"**{user.mention}** is not in the No Prefix list.", ctx.author))

            await db.execute("DELETE FROM np WHERE id = ?", (user.id,))
            await db.commit()

        guild = ctx.bot.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role in member.roles:
                    await member.remove_roles(role)

        res_view = v2_msg(
            "Removed No Prefix",
            f"**User**: {user.mention} (ID: {user.id})\n\n"
            f"**Removed By**: {ctx.author.mention}",
            ctx.author
        )
        await ctx.reply(view=res_view)

        log_channel = ctx.bot.get_channel(1463706496302055540)
        if log_channel:
            log_view = v2_msg(
                "No Prefix Removed",
                f"**User**: {user.mention} (ID: {user.id})\n\n"
                f"**Removed By**: {ctx.author.mention}\n\n"
                f"-# No Prefix Removal Log"
            )
            await log_channel.send(view=log_view)

    # ─── np status / np stats ────────────────────────────────────────────────

    @_np.command(name="status", aliases=["stats"], help="Check a user's No Prefix status and expiry.")
    @commands.check(is_owner_or_staff)
    async def np_status(self, ctx, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id, expiry_time FROM np WHERE id = ?", (user.id,)) as cursor:
                result = await cursor.fetchone()

        if not result:
            return await ctx.reply(view=v2_msg("No Prefix Status", f"**{user.mention}** is not in the No Prefix list.", ctx.author))

        _, expires = result
        if expires and expires != "Null":
            expire_time = datetime.fromisoformat(expires)
            expire_timestamp = f"<t:{int(expire_time.timestamp())}:F>"
        else:
            expire_time = "Lifetime"
            expire_timestamp = "Lifetime"

        res_view = v2_msg(
            "No Prefix Status",
            f"**User**: {user.mention} (ID: {user.id})\n\n"
            f"**<:MekoTimer:1575871857880600667> Expiry**: {expire_time} ({expire_timestamp})",
            ctx.author
        )
        await ctx.reply(view=res_view)

    # ─── np gen ──────────────────────────────────────────────────────────────

    @_np.command(name="gen", help="Generate a redeemable NP code. e.g: np gen 1m, np gen 2w, np gen 1y")
    @commands.check(is_owner_or_staff)
    async def np_gen(self, ctx, duration: str):
        try:
            delta, label = parse_duration(duration)
        except ValueError as e:
            return await ctx.reply(view=v2_msg("Invalid Duration", str(e), ctx.author))

        code = generate_code()
        now = datetime.utcnow().isoformat()

        async with aiosqlite.connect(self.db_path) as db:
            while True:
                async with db.execute("SELECT 1 FROM np_codes WHERE code = ?", (code,)) as cursor:
                    if not await cursor.fetchone():
                        break
                code = generate_code()

            await db.execute(
                "INSERT INTO np_codes (code, duration_seconds, duration_label, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                (code, int(delta.total_seconds()), label, ctx.author.id, now),
            )
            await db.commit()

        res_view = v2_msg(
            "<:tec_add:1458836818614030398> NP Code Generated",
            f"**Code**: `{code}`\n"
            f"**Duration**: {label}\n\n"
            f"**Generated By**: {ctx.author.mention}\n\n"
            f"Share this code — anyone can redeem it with `np redeem {code}`\n\n"
            f"-# One-time use code. Cannot be reused once claimed.",
            ctx.author
        )
        await ctx.reply(view=res_view)

        log_channel = self.client.get_channel(1463706496302055540)
        if log_channel:
            log_view = v2_msg(
                "NP Code Generated",
                f"**Code**: `{code}`\n"
                f"**Duration**: {label}\n"
                f"**Generated By**: {ctx.author.mention} (ID: {ctx.author.id})"
            )
            await log_channel.send(view=log_view)

    # ─── np redeem ───────────────────────────────────────────────────────────

    @_np.command(name="redeem", help="Redeem a no-prefix code. Usage: np redeem <code>")
    async def np_redeem(self, ctx, code: str):
        code = code.upper().strip()
        user = ctx.author

        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT duration_seconds, duration_label, used_by FROM np_codes WHERE code = ?", (code,)) as cursor:
                row = await cursor.fetchone()

            if not row:
                return await ctx.reply(view=v2_msg("Invalid Code", "<:crossx:1531646651163217920> Invalid code. Please check and try again.", user))

            duration_seconds, duration_label, used_by = row

            if used_by is not None:
                return await ctx.reply(view=v2_msg("Code Already Used", "<:crossx:1531646651163217920> This code has already been redeemed.", user))

            async with db.execute("SELECT id FROM np WHERE id = ?", (user.id,)) as cursor:
                if await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Already Has No Prefix", "<:crossx:1531646651163217920> You already have an active No Prefix. You cannot redeem a code while one is active.", user))

            delta = timedelta(seconds=duration_seconds)
            expiry_time = datetime.utcnow() + delta
            now = datetime.utcnow().isoformat()

            await db.execute("INSERT INTO np (id, expiry_time) VALUES (?, ?)", (user.id, expiry_time.isoformat()))
            await db.execute("UPDATE np_codes SET used_by = ?, used_at = ? WHERE code = ?", (user.id, now, code))
            await db.commit()

        guild = self.client.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role:
                    await member.add_roles(role, reason="NP code redeemed")

        expiry_timestamp = f"<t:{int(expiry_time.timestamp())}:f>"

        res_view = v2_msg(
            "<:tec_add:1458836818614030398> No Prefix Redeemed!",
            f"Successfully redeemed **{duration_label}** of Global No Prefix!\n\n"
            f"<:MekoTimer:1575871857880600667> **Expires**: {expiry_timestamp}\n\n"
            f"You can now use bot commands without a prefix.\n\n"
            f"-# AxioN - No Prefix",
            user
        )
        await ctx.reply(view=res_view)

        log_channel = self.client.get_channel(1463706496302055540)
        if log_channel:
            log_view = v2_msg(
                "NP Code Redeemed",
                f"**User**: {user.mention} (ID: {user.id})\n\n"
                f"**Code**: `{code}`\n**Duration**: {duration_label}\n"
                f"<:MekoTimer:1575871857880600667> **Expires**: {expiry_timestamp}"
            )
            await log_channel.send(view=log_view)

    # ─── np embed ────────────────────────────────────────────────────────────

    @_np.group(name="embed", invoke_without_command=True, help="Manage claimable NP embeds")
    @commands.check(is_owner_or_staff)
    async def np_embed(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    @np_embed.command(name="add", help="Create a claimable NP embed: np embed add <duration> [max_uses]")
    @commands.check(is_owner_or_staff)
    async def embed_add(self, ctx, duration: str, max_uses: int = 0):
        try:
            delta, label = parse_duration(duration)
        except ValueError as e:
            return await ctx.reply(view=v2_msg("Invalid Duration", str(e), ctx.author))

        embed_id = generate_code(8)
        async with aiosqlite.connect(self.db_path) as db:
            while True:
                async with db.execute("SELECT 1 FROM np_embeds WHERE embed_id = ?", (embed_id,)) as cursor:
                    if not await cursor.fetchone():
                        break
                embed_id = generate_code(8)

        view = PersistentClaimView(embed_id, int(delta.total_seconds()), label, self.db_path)
        self.client.add_view(view)

        msg = await ctx.send(view=view)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO np_embeds (embed_id, duration_seconds, duration_label, channel_id, message_id, created_at, max_uses, uses) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (embed_id, int(delta.total_seconds()), label, ctx.channel.id, msg.id, datetime.utcnow().isoformat(), max_uses, 0),
            )
            await db.commit()

        try:
            await ctx.message.delete()
        except (discord.Forbidden, discord.HTTPException):
            pass

    @np_embed.command(name="remove", help="Remove an NP embed by message id (owner only)")
    @commands.is_owner()
    async def embed_remove(self, ctx, message_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT embed_id, channel_id FROM np_embeds WHERE message_id = ?", (message_id,)) as cursor:
                row = await cursor.fetchone()
            if not row:
                return await ctx.reply(view=v2_msg("Error", "Embed not found.", ctx.author))
            embed_id, channel_id = row
            await db.execute("DELETE FROM np_embeds WHERE message_id = ?", (message_id,))
            await db.commit()

        channel = self.client.get_channel(channel_id)
        if channel:
            try:
                msg = await channel.fetch_message(message_id)
                await msg.edit(view=None)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

        await ctx.reply(view=v2_msg("Embed Removed", f"Removed embed `{embed_id}` (message {message_id}).", ctx.author))

    @np_embed.command(name="list", help="List NP embeds (owner only)")
    @commands.is_owner()
    async def embed_list(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT embed_id, message_id, channel_id, duration_label FROM np_embeds") as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.reply(view=v2_msg("NP Embeds", "No NP embeds found.", ctx.author))

        entries = []
        for embed_id, message_id, channel_id, duration_label in rows:
            channel = self.client.get_channel(channel_id)
            guild_name = channel.guild.name if channel and getattr(channel, 'guild', None) else "Unknown Guild"
            entries.append(f"`{message_id}` — {guild_name} — {duration_label} — `{embed_id}`")

        view = V2Paginator(entries, f"NP Embeds [{len(entries)}]", ctx.author)
        await ctx.reply(view=view)

    # ─── np reset ────────────────────────────────────────────────────────────

    @_np.command(name="reset", help="Reset/clear all users from the no-prefix list.")
    @commands.is_owner()
    async def np_reset(self, ctx):
        class ResetConfirmView(ui.LayoutView):
            def __init__(self, ctx, db_path, client):
                super().__init__(timeout=60)
                self.ctx = ctx
                self.db_path = db_path
                self.client = client
                
                c = ui.Container()
                c.add_item(ui.TextDisplay("### Confirm Reset\nAre you sure you want to remove **ALL** users from the no-prefix list? This action cannot be undone."))

                yes_btn = ui.Button(label="Yes", style=discord.ButtonStyle.danger)
                no_btn = ui.Button(label="No", style=discord.ButtonStyle.secondary)
                yes_btn.callback = self.yes_callback
                no_btn.callback = self.no_callback

                c.add_item(ui.ActionRow(yes_btn, no_btn))
                self.add_item(c)

            async def yes_callback(self, interaction: discord.Interaction):
                if interaction.user != self.ctx.author:
                    return await interaction.response.send_message("This interaction is not for you.", ephemeral=True)

                async with aiosqlite.connect(self.db_path) as db:
                    async with db.execute("SELECT COUNT(*) FROM np") as cursor:
                        count = (await cursor.fetchone())[0]
                    await db.execute("DELETE FROM np")
                    await db.commit()

                import asyncio
                guild = self.client.get_guild(699587669059174461)
                if guild:
                    role = guild.get_role(1295883122902302771)
                    if role:
                        members_with_role = [m for m in guild.members if role in m.roles]
                        await asyncio.gather(
                            *[m.remove_roles(role, reason="Global no-prefix reset") for m in members_with_role],
                            return_exceptions=True,
                        )

                res_view = v2_msg("<:tick_red:1374052118020882563> No-Prefix Reset Complete", f"Successfully removed **{count}** users from the no-prefix list.")
                await interaction.response.edit_message(view=res_view)

                log_channel = self.client.get_channel(1463706496302055540)
                if log_channel:
                    log_view = v2_msg(
                        "No-Prefix List Reset",
                        f"**Reset By**: {self.ctx.author.mention}\n"
                        f"**<:info:1374723970376405113> Users Removed**: {count}\n\n"
                        f"-# No Prefix Reset Log"
                    )
                    await log_channel.send(content="<#1463706496302055540>", view=log_view)

            async def no_callback(self, interaction: discord.Interaction):
                if interaction.user != self.ctx.author:
                    return await interaction.response.send_message("This interaction is not for you.", ephemeral=True)
                res_view = v2_msg("Reset Cancelled", "No changes have been made to the no-prefix list.")
                await interaction.response.edit_message(view=res_view)

        await ctx.reply(view=ResetConfirmView(ctx, self.db_path, self.client))

    @commands.group(name="noprefix", invoke_without_command=True, help="Manage your personal No Prefix state.")
    async def noprefix(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    @noprefix.command(name="enable", help="Enable your No Prefix if you have it active.")
    async def noprefix_enable(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np WHERE id = ?", (ctx.author.id,)) as cursor:
                if not await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Error", "You don't have No Prefix active.", ctx.author))
            await db.execute("UPDATE np SET enabled = 1 WHERE id = ?", (ctx.author.id,))
            await db.commit()

        guild = ctx.bot.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(ctx.author.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role:
                    await member.add_roles(role, reason="User enabled No Prefix")

        await ctx.reply(view=v2_msg("No Prefix Enabled", "Your No Prefix has been enabled.", ctx.author))

    @noprefix.command(name="disable", help="Disable your No Prefix if you have it active.")
    async def noprefix_disable(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT id FROM np WHERE id = ?", (ctx.author.id,)) as cursor:
                if not await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Error", "You don't have No Prefix active.", ctx.author))
            await db.execute("UPDATE np SET enabled = 0 WHERE id = ?", (ctx.author.id,))
            await db.commit()

        guild = ctx.bot.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(ctx.author.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role in member.roles:
                    await member.remove_roles(role, reason="User disabled No Prefix")

        await ctx.reply(view=v2_msg("No Prefix Disabled", "Your No Prefix has been disabled.", ctx.author))

    # ─── autonp group ─────────────────────────────────────────────────────────

    @commands.group(name="autonp", help="Manage auto no-prefix for partner guilds.")
    @commands.is_owner()
    async def autonp(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    @autonp.group(name="guild", help="Manage partner guilds for auto no-prefix.")
    async def autonp_guild(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)

    @autonp_guild.command(name="add")
    async def add_guild(self, ctx, guild_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (guild_id,)) as cursor:
                if await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", "Guild is already added.", ctx.author))
            await db.execute("INSERT INTO autonp (guild_id) VALUES (?)", (guild_id,))
            await db.commit()
        await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", f"Guild `{guild_id}` added to auto no-prefix.", ctx.author))

    @autonp_guild.command(name="remove")
    async def remove_guild(self, ctx, guild_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (guild_id,)) as cursor:
                if not await cursor.fetchone():
                    return await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", "Guild is not in auto no-prefix.", ctx.author))
            await db.execute("DELETE FROM autonp WHERE guild_id = ?", (guild_id,))
            await db.commit()
        await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", f"Guild `{guild_id}` removed from auto no-prefix.", ctx.author))

    @autonp_guild.command(name="list")
    @commands.check(is_owner_or_staff)
    async def list_guilds(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT guild_id FROM autonp") as cursor:
                guilds = [row[0] for row in await cursor.fetchall()]
        if not guilds:
            return await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", "No guilds in auto no-prefix.", ctx.author), mention_author=False)
        desc = "Guilds in auto no-prefix:\n" + "\n".join(str(g) for g in guilds)
        await ctx.reply(view=v2_msg("Auto No-Prefix Guilds", desc, ctx.author), mention_author=False)

    # ─── Listeners & Helpers ──────────────────────────────────────────────────

    async def is_user_in_np(self, user_id):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM np WHERE id = ?", (user_id,)) as cursor:
                return await cursor.fetchone() is not None

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if before.premium_since == after.premium_since:
            return

        if before.premium_since is None and after.premium_since is not None:
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (after.guild.id,)) as cursor:
                    if not await cursor.fetchone():
                        return
            if not await self.is_user_in_np(after.id):
                await self.add_np(after, timedelta(days=60))
                log_channel = self.client.get_channel(1302312378578243765)
                if log_channel:
                    log_view = v2_msg(
                        "Added No Prefix For Boosting Partnered Server!",
                        f"**User**: {after.mention} (ID: {after.id})\n**Server**: {after.guild.name}"
                    )
                    message = await log_channel.send(view=log_view)
                    await message.publish()

        elif before.premium_since is not None and after.premium_since is None:
            await self.handle_boost_removal(after)

    async def handle_boost_removal(self, user):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT 1 FROM autonp WHERE guild_id = ?", (user.guild.id,)) as cursor:
                if not await cursor.fetchone():
                    return
        if await self.is_user_in_np(user.id):
            await self.remove_np(user)
            log_channel = self.client.get_channel(1302312616735281286)
            if log_channel:
                log_view = v2_msg(
                    "Removed No Prefix Due to Unboosting Partner Server",
                    f"**User**: {user.mention} (ID: {user.id})\n**Server**: {user.guild.name}"
                )
                message = await log_channel.send(view=log_view)
                await message.publish()

    async def add_np(self, user, duration):
        expiry_time = datetime.utcnow() + duration
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT INTO np (id, expiry_time) VALUES (?, ?)", (user.id, expiry_time.isoformat()))
            await db.commit()

        dm_view = v2_msg(
            "Congratulations — You Got 2 Months No Prefix!",
            "You've been credited 2 months of global No Prefix for boosting our Partnered Servers. You can now use my commands without prefix. If you wish to remove it, please reach out [Support Server](https://discord.gg/rxb5vXp5dg)."
        )
        try:
            await user.send(view=dm_view)
        except (discord.Forbidden, discord.HTTPException):
            pass

        guild = self.client.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role:
                    await member.add_roles(role)

    async def remove_np(self, user):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT expiry_time FROM np WHERE id = ?", (user.id,)) as cursor:
                row = await cursor.fetchone()
            if row is None or row[0] is None:
                return
            await db.execute("DELETE FROM np WHERE id = ?", (user.id,))
            await db.commit()

        dm_view = v2_msg(
            "<a:Warning:1299512982006665216> Global No Prefix Expired",
            f"Hey {user.mention}, your global no prefix has expired!\n\n__**Reason:**__ Unboosting our partnered Server.\nIf you think this is a mistake then please reach out [Support Server](https://discord.gg/rxb5vXp5dg)."
        )
        try:
            await user.send(view=dm_view)
        except (discord.Forbidden, discord.HTTPException):
            pass

        guild = self.client.get_guild(699587669059174461)
        if guild:
            member = guild.get_member(user.id)
            if member:
                role = guild.get_role(1295883122902302771)
                if role and role in member.roles:
                    await member.remove_roles(role)