import discord
from discord.ext import commands, tasks
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail, ActionRow, Button
import aiosqlite
import asyncio
import random
import datetime
import os
import json
import uuid
import bisect
from PIL import Image
from typing import List
try:
    # pip install discord-games
    from discord_games import button_games as btn
except ModuleNotFoundError:
    try:
        from games import button_games as btn  # older layout of the same library
    except ModuleNotFoundError:
        btn = None

DB_PATH = "db/economy.db"
CURRENCY = "ZDollars"
CURRENCY_EMOJI = "<:mnv_dollar:1575957588716036327>"
PLACEHOLDER = "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"
OWNERS = [1465650123320066182, 1538901478834704434, 1195272287428030498]  # Add bot owner IDs here
CARDS_PATH = 'data/cards/'

# ─────────────────────────── CARD CLASS ─────────────────────────── #

class Card:
    suits = ["clubs", "diamonds", "hearts", "spades"]

    def __init__(self, suit: str, value: int, down=False):
        self.suit = suit
        self.value = value
        self.down = down
        self.symbol = self.name[0].upper()

    @property
    def name(self) -> str:
        if self.value <= 10:
            return str(self.value)
        else:
            return {
                11: 'jack',
                12: 'queen',
                13: 'king',
                14: 'ace',
            }[self.value]

    @property
    def image(self):
        return (
            f"{self.symbol if self.name != '10' else '10'}" \
            f"{self.suit[0].upper()}.png" \
            if not self.down else "red_back.png"
        )

    def flip(self):
        self.down = not self.down
        return self

    def __str__(self) -> str:
        return f'{self.name.title()} of {self.suit.title()}'

    def __repr__(self) -> str:
        return str(self)

# ─────────────────────────── HELPERS ─────────────────────────── #

def _cv2(content: str, footer: str = "-#  AxioN Economy ", thumbnail_url: str = None) -> LayoutView:
    """Standard V2 Layout for static responses."""
    section = Section(
        TextDisplay(content),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumbnail_url or PLACEHOLDER),
            description="Thumbnail"
        )
    )
    container = Container(section, Separator(), TextDisplay(footer))
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view

def _mg_view(content: str, buttons: list, color=0x2b2d31) -> LayoutView:
    """Builder for Minigame V2 Layouts."""
    view = LayoutView(timeout=60)
    container = Container(accent_color=color)
    container.add_item(TextDisplay(content))
    
    row = ActionRow()
    for i, btn in enumerate(buttons):
        if i > 0 and i % 5 == 0:
            container.add_item(row)
            row = ActionRow()
        row.add_item(btn)
    if buttons:
        container.add_item(row)
        
    view.add_item(container)
    return view

# ─────────────────────────── DATABASE ─────────────────────────── #

async def init_db():
    os.makedirs("db", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS economy (
                user_id INTEGER,
                guild_id INTEGER,
                wallet INTEGER DEFAULT 0,
                bank INTEGER DEFAULT 0,
                bank_limit INTEGER DEFAULT 10000,
                level INTEGER DEFAULT 1,
                xp INTEGER DEFAULT 0,
                total_earned INTEGER DEFAULT 0,
                last_daily TEXT DEFAULT NULL,
                last_work TEXT DEFAULT NULL,
                last_rob TEXT DEFAULT NULL,
                last_lottery TEXT DEFAULT NULL,
                last_beg TEXT DEFAULT NULL,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        # Safe alter for new columns if they don't exist
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN job TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN loan_amount INTEGER DEFAULT 0")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN loan_due TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN loan_daily_borrowed INTEGER DEFAULT 0")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN loan_daily_date TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN bounty INTEGER DEFAULT 0")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN last_weekly TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN last_bank_interest TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN last_fish TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN last_hunt TEXT DEFAULT NULL")
        except: pass
        try:
            await db.execute("ALTER TABLE economy ADD COLUMN last_dig TEXT DEFAULT NULL")
        except: pass
        await db.execute("""
            CREATE TABLE IF NOT EXISTS investments (
                user_id INTEGER,
                guild_id INTEGER,
                stock TEXT,
                amount INTEGER DEFAULT 0,
                invested_at TEXT,
                PRIMARY KEY (user_id, guild_id, stock)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS lottery (
                guild_id INTEGER PRIMARY KEY,
                pot INTEGER DEFAULT 0,
                ticket_price INTEGER DEFAULT 100,
                last_draw TEXT DEFAULT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER,
                receiver_id INTEGER,
                guild_id INTEGER,
                amount INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS gambling_stats (
                user_id INTEGER,
                guild_id INTEGER,
                games_played INTEGER DEFAULT 0,
                games_won INTEGER DEFAULT 0,
                total_wagered INTEGER DEFAULT 0,
                total_profit INTEGER DEFAULT 0,
                biggest_win INTEGER DEFAULT 0,
                biggest_loss INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS animals (
                animal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                guild_id INTEGER,
                animal_name TEXT,
                rarity TEXT,
                emoji TEXT,
                caught_at TEXT,
                UNIQUE(user_id, guild_id, animal_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS animal_shop (
                guild_id INTEGER PRIMARY KEY,
                animals TEXT,
                last_reset TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS job_applications (
               app_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                guild_id INTEGER,
                job_id TEXT,
                status TEXT DEFAULT 'pending',
                applied_at TEXT,
                UNIQUE(user_id, guild_id, job_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS disabled_economy_channels (
                guild_id INTEGER,
                channel_id INTEGER,
                disabled_at TEXT,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)
        await db.commit()


async def get_user(user_id: int, guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM economy WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id)
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                await db.execute(
                    "INSERT INTO economy (user_id, guild_id) VALUES (?, ?)",
                    (user_id, guild_id)
                )
                await db.commit()
                async with db.execute(
                    "SELECT * FROM economy WHERE user_id = ? AND guild_id = ?",
                    (user_id, guild_id)
                ) as c:
                    row = await c.fetchone()
            return dict(row) if row else {}


async def update_wallet(user_id: int, guild_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE economy SET wallet = wallet + ? WHERE user_id = ? AND guild_id = ?",
            (amount, user_id, guild_id)
        )
        if amount > 0:
            await db.execute(
                "UPDATE economy SET total_earned = total_earned + ? WHERE user_id = ? AND guild_id = ?",
                (amount, user_id, guild_id)
            )
        await db.commit()

async def update_bank(user_id: int, guild_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE economy SET bank = bank + ? WHERE user_id = ? AND guild_id = ?",
            (amount, user_id, guild_id)
        )
        await db.commit()


async def update_bank_limit(user_id: int, guild_id: int, amount: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE economy SET bank_limit = bank_limit + ? WHERE user_id = ? AND guild_id = ?",
            (amount, user_id, guild_id)
        )
        await db.commit()


async def add_xp(user_id: int, guild_id: int, xp: int):
    user = await get_user(user_id, guild_id)
    new_xp = user['xp'] + xp
    new_level = user['level']
    xp_needed = user['level'] * 100
    leveled_up = False

    if new_xp >= xp_needed:
        new_xp -= xp_needed
        new_level += 1
        leveled_up = True

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE economy SET xp = ?, level = ? WHERE user_id = ? AND guild_id = ?",
            (new_xp, new_level, user_id, guild_id)
        )
        await db.commit()
    return leveled_up, new_level




async def update_gambling_stats(user_id: int, guild_id: int, wagered: int, profit: int, won: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO gambling_stats (user_id, guild_id, games_played, games_won, total_wagered, total_profit, biggest_win, biggest_loss)
            VALUES (?, ?, 1, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, guild_id) DO UPDATE SET
                games_played = games_played + 1,
                games_won = games_won + ?,
                total_wagered = total_wagered + ?,
                total_profit = total_profit + ?,
                biggest_win = CASE WHEN ? > biggest_win THEN ? ELSE biggest_win END,
                biggest_loss = CASE WHEN ? > biggest_loss THEN ? ELSE biggest_loss END
        """, (
            user_id, guild_id,
            1 if won else 0, wagered, profit, max(0, profit), max(0, -profit),
            1 if won else 0, wagered, profit,
            max(0, profit), max(0, profit),
            max(0, -profit), max(0, -profit)
        ))
        await db.commit()

# ─────────── JOBS & ANIMALS CONFIG ───────────────────────────────────── #

ANIMALS = {
    "legendary": [{"name": "Dragon", "emoji": "🐉", "price": 5000}, {"name": "Phoenix", "emoji": "🔥", "price": 4500}, {"name": "Unicorn", "emoji": "🦄", "price": 4000}],
    "rare": [{"name": "Tiger", "emoji": "🐯", "price": 1500}, {"name": "Eagle", "emoji": "🦅", "price": 1200}, {"name": "Shark", "emoji": "🦈", "price": 1000}, {"name": "Panda", "emoji": "🐼", "price": 900}],
    "uncommon": [{"name": "Cat", "emoji": "🐱", "price": 300}, {"name": "Dog", "emoji": "🐕", "price": 350}, {"name": "Fox", "emoji": "🦊", "price": 400}, {"name": "Rabbit", "emoji": "🐰", "price": 250}],
    "common": [{"name": "Bird", "emoji": "🐦", "price": 100}, {"name": "Fish", "emoji": "🐟", "price": 80}, {"name": "Butterfly", "emoji": "🦋", "price": 120}],
}

JOBS_DATA = {
    "janitor": {"name": "🧹 Janitor", "salary": (100, 200), "slots": 4},
    "barista": {"name": "☕ Barista", "salary": (150, 300), "slots": 4},
    "cashier": {"name": "🛒 Cashier", "salary": (200, 350), "slots": 4},
    "chef": {"name": "🍳 Chef", "salary": (400, 600), "slots": 3},
    "mechanic": {"name": "🔧 Mechanic", "salary": (350, 550), "slots": 3},
    "programmer": {"name": "💻 Programmer", "salary": (600, 900), "slots": 3},
    "hacker": {"name": "🕵️ Hacker", "salary": (800, 1200), "slots": 3},
    "doctor": {"name": "🩺 Doctor", "salary": (1000, 1500), "slots": 3},
    "pilot": {"name": "✈️ Pilot", "salary": (900, 1400), "slots": 3},
    "teacher": {"name": "📚 Teacher", "salary": (300, 500), "slots": 4},
    "streamer": {"name": "🎮 Streamer", "salary": (400, 1000), "slots": 4},
    "youtuber": {"name": "🎥 YouTuber", "salary": (500, 1100), "slots": 4},
    "artist": {"name": "🎨 Artist", "salary": (250, 600), "slots": 4},
    "musician": {"name": "🎸 Musician", "salary": (300, 700), "slots": 4},
    "writer": {"name": "✍️ Writer", "salary": (200, 500), "slots": 4},
    "police": {"name": "👮 Police Officer", "salary": (600, 900), "slots": 3},
    "firefighter": {"name": "🚒 Firefighter", "salary": (600, 900), "slots": 3},
    "astronaut": {"name": "🚀 Astronaut", "salary": (1500, 2500), "slots": 3},
    "scientist": {"name": "🔬 Scientist", "salary": (1000, 1600), "slots": 3},
    "ceo": {"name": "🏢 CEO", "salary": (2000, 3000), "slots": 3},
    "hitman": {"name": "🕴️ Hitman", "salary": (1500, 4000), "slots": 3}
}

def get_hourly_jobs():
    """Returns 10 available jobs that rotate every hour"""
    current_hour = datetime.datetime.utcnow().replace(minute=0, second=0, microsecond=0).timestamp()
    rng = random.Random(current_hour)
    return rng.sample(list(JOBS_DATA.keys()), 10)

# ─────────────────────────── COG ─────────────────────────── #

class Economy(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(init_db())
        self.loan_checker.start()

    def cog_unload(self):
        self.loan_checker.cancel()

    @tasks.loop(minutes=1)
    async def loan_checker(self):
        """Background task: auto-repay or penalise overdue loans every minute."""
        now = datetime.datetime.utcnow()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT user_id, guild_id, wallet, loan_amount, loan_due FROM economy "
                "WHERE loan_amount > 0 AND loan_due IS NOT NULL"
            ) as cur:
                rows = await cur.fetchall()

            for row in rows:
                due = datetime.datetime.fromisoformat(row['loan_due'])
                if now < due:
                    continue  # not overdue yet

                user_id    = row['user_id']
                guild_id   = row['guild_id']
                loan_amt   = row['loan_amount']
                wallet_bal = row['wallet']
                repay_amt  = int(loan_amt * 1.15)

                if wallet_bal >= repay_amt:
                    # Auto-pay: wallet covers full repayment
                    await db.execute(
                        "UPDATE economy SET wallet = wallet - ?, loan_amount = 0, loan_due = NULL "
                        "WHERE user_id = ? AND guild_id = ?",
                        (repay_amt, user_id, guild_id)
                    )
                    await db.commit()
                    msg = (
                        f"### 🏦 Loan Auto-Repaid\n\n"
                        f"> Your loan of `{loan_amt:,}` {CURRENCY} was due and has been **automatically repaid** "
                        f"from your wallet.\n"
                        f"> 💸 **Total deducted:** `{repay_amt:,}` {CURRENCY} (including 15% interest).\n"
                        f"> Your wallet has been updated."
                    )
                else:
                    # Not enough in wallet — deduct what we can and go negative
                    await db.execute(
                        "UPDATE economy SET wallet = wallet - ?, loan_amount = 0, loan_due = NULL "
                        "WHERE user_id = ? AND guild_id = ?",
                        (repay_amt, user_id, guild_id)
                    )
                    await db.commit()
                    new_balance = wallet_bal - repay_amt
                    msg = (
                        f"### <a:Warning3:1531646980735107122> Loan Overdue — Penalty Applied\n\n"
                        f"> Your loan of `{loan_amt:,}` {CURRENCY} was not repaid in time.\n"
                        f"> 💸 **Repayment (with interest):** `{repay_amt:,}` {CURRENCY}\n"
                        f"> Your wallet balance is now **`{new_balance:,}` {CURRENCY}** (in the red).\n"
                        f"> Earn money to get back to positive!"
                    )

                # DM the user
                try:
                    user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
                    await user.send(msg)
                except Exception:
                    pass  # DMs closed / user not found

    @loan_checker.before_loop
    async def before_loan_checker(self):
        await self.bot.wait_until_ready()

    def _footer(self, ctx) -> str:
        return f"-#  AxioN Economy • Requested by {ctx.author.display_name} "

    # ─── BALANCE ─────────────────────────────────────────────────────── #

    @commands.command(name="balance", aliases=["bal", "cash", "wallet"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def balance(self, ctx, *, member: discord.Member = None):
        target = member or ctx.author
        data = await get_user(target.id, ctx.guild.id)
        net_worth = data['wallet'] + data['bank']

        job_str = f"> 👔 **Job:** {JOBS_DATA[data['job']]['name']}" if data.get('job') else "> 👔 **Job:** Unemployed"

        await ctx.send(view=_cv2(
            f"### {CURRENCY_EMOJI} Balance — {target.display_name}\n"
            f"-# AxioN Economy\n\n"
            f"> 👛 **Wallet:** `{data['wallet']:,}` {CURRENCY}\n"
            f"> 🏦 **Bank:** `{data['bank']:,} / {data['bank_limit']:,}` {CURRENCY}\n"
            f"> 💎 **Net Worth:** `{net_worth:,}` {CURRENCY}\n"
            f"{job_str}\n"
            f"> 📊 **Level:** `{data['level']}` • **XP:** `{data['xp']} / {data['level'] * 100}`",
            footer=self._footer(ctx),
            thumbnail_url=target.display_avatar.url
        ))

    # ─── GIVE ─────────────────────────────────────────────────────────── #

    @commands.group(name="zgive", invoke_without_command=True)
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def give(self, ctx, member: discord.Member, amount: int):
        """Give ZDollars to another member (requires confirmation)."""
        if member.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't give money to yourself!"))
        if member.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't give money to a bot!"))
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))

        sender = await get_user(ctx.author.id, ctx.guild.id)
        loan_amt  = sender.get('loan_amount') or 0
        spendable = sender['wallet'] - loan_amt

        if loan_amt > 0 and amount > spendable:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Loan Restriction\n\n"
                f"> You have an active loan of `{loan_amt:,}` {CURRENCY}.\n"
                f"> You can only send money you had **before** the loan.\n"
                f"> 💸 **Spendable:** `{max(0, spendable):,}` {CURRENCY}"
            ))
        if sender['wallet'] < amount:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> You only have `{sender['wallet']:,}` {CURRENCY} in your wallet."
            ))

        # ── Confirmation prompt ──────────────────────────────────────────
        game_id = str(uuid.uuid4())[:8]
        confirm_view = discord.ui.LayoutView(timeout=30)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### {CURRENCY_EMOJI} Confirm Transfer\n"
                    f"-# AxioN Economy\n\n"
                    f"> 📤 **From:** {ctx.author.mention}\n"
                    f"> 📥 **To:** {member.mention}\n"
                    f"> 💵 **Amount:** `{amount:,}` {CURRENCY}\n\n"
                    f"> Are you sure you want to send this money?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                    description="Recipient"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Confirm", style=discord.ButtonStyle.success, custom_id=f"give_confirm_{game_id}"),
                discord.ui.Button(label="Cancel",  style=discord.ButtonStyle.danger,   custom_id=f"give_cancel_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        confirm_view.add_item(container)
        msg = await ctx.send(view=confirm_view)

        try:
            def check(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"give_confirm_{game_id}", f"give_cancel_{game_id}"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)

            if interaction.data["custom_id"] == f"give_cancel_{game_id}":
                return await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Transfer Cancelled\n\n> The transfer to {member.mention} was cancelled.",
                    footer=self._footer(ctx)
                ))

            # ── Execute transfer ─────────────────────────────────────────
            await interaction.response.defer()
            await get_user(member.id, ctx.guild.id)
            await update_wallet(ctx.author.id, ctx.guild.id, -amount)
            await update_wallet(member.id, ctx.guild.id, amount)

            await msg.edit(view=_cv2(
                f"### {CURRENCY_EMOJI} Transfer Complete!\n"
                f"-# AxioN Economy\n\n"
                f"> 📤 **From:** {ctx.author.mention}\n"
                f"> 📥 **To:** {member.mention}\n"
                f"> 💵 **Amount:** `{amount:,}` {CURRENCY}\n"
                f"> <:Lovebite_Tick:1575858735887159316> Transfer confirmed and sent!",
                footer=self._footer(ctx),
                thumbnail_url=member.display_avatar.url
            ))

            # ── DM the recipient ─────────────────────────────────────────
            try:
                await member.send(
                    f"### {CURRENCY_EMOJI} You Received Money!\n\n"
                    f"> 💵 **Amount:** `{amount:,}` {CURRENCY}\n"
                    f"> 📤 **From:** {ctx.author.mention} (`{ctx.author.display_name}`)\n"
                    f"> 🏦 **Server:** {ctx.guild.name}\n\n"
                    f"> Check your wallet with `bal`!"
                )
            except Exception:
                pass  # DMs disabled — silently skip

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2(
                f"### ⏰ Transfer Expired\n\n> The confirmation timed out. No money was sent.",
                footer=self._footer(ctx)
            ))

    # ─── DAILY ─────────────────────────────────────────────────────────── #

    @commands.command(name="daily")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def daily(self, ctx):
        data = await get_user(ctx.author.id, ctx.guild.id)
        now = datetime.datetime.utcnow()

        if data['last_daily']:
            last = datetime.datetime.fromisoformat(data['last_daily'])
            diff = now - last
            if diff.total_seconds() < 86400:
                remaining = 86400 - diff.total_seconds()
                hours = int(remaining // 3600)
                minutes = int((remaining % 3600) // 60)
                return await ctx.send(view=_cv2(f"### ⏰ Daily Already Claimed\n\n> Come back in **{hours}h {minutes}m** to claim again."))

        reward = random.randint(500, 1500)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE economy SET last_daily = ? WHERE user_id = ? AND guild_id = ?", (now.isoformat(), ctx.author.id, ctx.guild.id))
            await db.commit()

        await update_wallet(ctx.author.id, ctx.guild.id, reward)
        await ctx.send(view=_cv2(f"### 🎁 Daily Claimed!\n\n> {CURRENCY_EMOJI} **Reward:** `{reward:,}` {CURRENCY}\n> 📅 **Next Claim:** In 24 hours", footer=self._footer(ctx)))

    # ─── WORK ─────────────────────────────────────────────────────────── #

    # ─── DAILY & WORK & JOBS ─────────────────────────────────────────── #

    @commands.group(name="jobs", aliases=["job"], invoke_without_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def jobs(self, ctx):
        try:
            if ctx.guild is None:
                return

            available_jobs = get_hourly_jobs()
            if not available_jobs:
                return await ctx.send(
                    view=_cv2(
                        "### <:crossout:1575858163004088370> No Jobs\n\n"
                        "> No jobs are currently available."
                    )
                )

            desc = (
                "### 👔 Hourly Job Market\n"
                "*Jobs update every hour. You can only hold one job at a time.*\n\n"
            )

            try:
                async with aiosqlite.connect(DB_PATH) as db:
                    for j_id in available_jobs:
                        if j_id not in JOBS_DATA:
                            continue

                        job = JOBS_DATA[j_id]
                        cursor = await db.execute(
                            "SELECT COUNT(user_id) FROM economy WHERE job = ? AND guild_id = ?",
                            (j_id, ctx.guild.id)
                        )
                        result = await cursor.fetchone()
                        count = result[0] if result else 0
                        slots = job.get("slots", 1)
                        salary = job.get("salary", [0, 0])

                        if count >= slots:
                            status = "`[FULL]`"
                        else:
                            status = f"`[{count}/{slots}]`"

                        desc += (
                            f"> **{job['name']}** {status} "
                            f"— `{salary[0]}-{salary[1]}` {CURRENCY_EMOJI} "
                            f"*(ID: `{j_id}`)*\n"
                        )
            except Exception as e:
                print(f"Jobs List DB Error: {e}")
                return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to load jobs: {str(e)[:80]}"))

            desc += (
                "\n-# Use `jobs apply <id>` to take a job.\n"
                "-# Use `jobs leave` to quit your current job."
            )

            await ctx.send(
                view=_cv2(
                    desc,
                    footer=self._footer(ctx)
                )
            )
        except Exception as e:
            print(f"Jobs Command Error: {e}")
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    @jobs.command(name="apply")
    async def job_apply(self, ctx, job_id: str):
        try:
            job_id = job_id.lower()

            if job_id not in get_hourly_jobs():
                return await ctx.send(
                    view=_cv2(
                        "### <:crossout:1575858163004088370> Error\n\n"
                        "> That job is not in the current hourly market."
                    )
                )

            job = JOBS_DATA[job_id]

            async with aiosqlite.connect(DB_PATH) as db:
                cursor = await db.execute(
                    "SELECT job FROM economy WHERE user_id = ? AND guild_id = ?",
                    (ctx.author.id, ctx.guild.id)
                )
                user_data = await cursor.fetchone()

                if user_data and user_data[0]:
                    return await ctx.send(
                        view=_cv2(
                            f"### <:crossout:1575858163004088370> Employed\n\n"
                            f"> You already work as a **{JOBS_DATA[user_data[0]]['name']}**.\n"
                            f"> Use `jobs leave` first."
                        )
                    )

                cursor = await db.execute(
                    "SELECT COUNT(user_id) FROM economy WHERE job = ? AND guild_id = ?",
                    (job_id, ctx.guild.id)
                )
                result = await cursor.fetchone()
                count = result[0] if result else 0

                if count >= job["slots"]:
                    return await ctx.send(
                        view=_cv2(
                            f"### <:crossout:1575858163004088370> Position Full\n\n"
                            f"> The **{job['name']}** position is currently full `[{count}/{job['slots']}]`."
                        )
                    )

                try:
                    await db.execute(
                        "UPDATE economy SET job = ? WHERE user_id = ? AND guild_id = ?",
                        (job_id, ctx.author.id, ctx.guild.id)
                    )
                    await db.commit()
                except Exception as e:
                    print(f"Jobs Apply DB Error: {e}")
                    return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to apply for job: {str(e)[:80]}"))
        except Exception as e:
            print(f"Jobs Apply Error: {e}")
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

        await ctx.send(
            view=_cv2(
                f"### 🎉 Hired!\n\n"
                f"> You have been hired as a **{job['name']}**!\n"
                f"> Use `work` to earn your salary."
            )
        )

    @jobs.command(name="leave")
    async def job_leave(self, ctx):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            
            if not data.get('job'):
                return await ctx.send(
                    view=_cv2(
                        "### <:crossout:1575858163004088370> Error\n\n"
                        "> You don't have a job to leave."
                    )
                )

            job_name = JOBS_DATA[data['job']]['name']
            try:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE economy SET job = NULL WHERE user_id = ? AND guild_id = ?",
                        (ctx.author.id, ctx.guild.id)
                    )
                    await db.commit()
            except Exception as e:
                print(f"Jobs Leave DB Error: {e}")
                return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to leave job: {str(e)[:80]}"))
        except Exception as e:
            print(f"Jobs Leave Error: {e}")
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

        await ctx.send(
            view=_cv2(
                f"###  Left Job\n\n"
                f"> You have left your position as **{job_name}**."
            )
        )

    @commands.command(name="work")
    @commands.cooldown(1, 3600, commands.BucketType.user)
    async def work(self, ctx):
        """Work at your current job for salary (1 hour cooldown)."""
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            
            if not data.get('job'):
                return await ctx.send(
                    view=_cv2(
                        "### <:crossout:1575858163004088370> No Job\n\n"
                        "> You don't have a job! Use `jobs apply <id>` to get one."
                    )
                )
            
            job_id = data['job']
            job = JOBS_DATA[job_id]
            earned = random.randint(job['salary'][0], job['salary'][1])
            
            try:
                await update_wallet(ctx.author.id, ctx.guild.id, earned)
                await add_xp(ctx.author.id, ctx.guild.id, 50)
            except Exception as e:
                print(f"Work DB Error: {e}")
                return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to process work shift: {str(e)[:80]}"))
        except Exception as e:
            print(f"Work Error: {e}")
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))
        
        await ctx.send(
            view=_cv2(
                f"### 💼 Work Shift Complete!\n"
                f"-# {job['name']}\n\n"
                f"> {CURRENCY_EMOJI} **Earned:** `{earned:,}` {CURRENCY}\n"
                f"> ⏰ **Next Shift:** In 1 hour",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            )
        )

    # ─── XP & LEVEL ───────────────────────────────────────────────────────── #

    @commands.command(name="zlevel", aliases=["exp"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def level(self, ctx, member: discord.Member = None):
        """View your XP and level."""
        target = member or ctx.author
        data = await get_user(target.id, ctx.guild.id)
        xp_needed = data['level'] * 100
        progress = int((data['xp'] / xp_needed) * 20)
        bar = "█" * progress + "░" * (20 - progress)
        
        await ctx.send(view=_cv2(
            f"### 🎖️ Level — {target.display_name}\n"
            f"-# AxioN Experience System\n\n"
            f"> 🏆 **Level:** `{data['level']}`\n"
            f"> ⭐ **Progress:** `[{bar}]`\n"
            f"> 📊 **XP:** `{data['xp']} / {xp_needed}`\n"
            f"> 📈 **Total XP Earned:** `{data['xp'] + (data['level'] - 1) * 100}`\n\n"
            f"> Next level in: `{xp_needed - data['xp']}` XP",
            footer=self._footer(ctx),
            thumbnail_url=target.display_avatar.url
        ))

    @commands.command(name="gamestats", aliases=["gs", "gambling"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def gamestats(self, ctx, member: discord.Member = None):
        """View your gambling statistics."""
        target = member or ctx.author
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT * FROM gambling_stats WHERE user_id = ? AND guild_id = ?",
                (target.id, ctx.guild.id)
            ) as cursor:
                row = await cursor.fetchone()
        
        if not row:
            return await ctx.send(view=_cv2("### 🎰 No Stats\n\n> No gambling history found."))
        
        games_played, games_won, total_wagered, total_profit, biggest_win, biggest_loss = row[2:]
        win_rate = (games_won / games_played * 100) if games_played > 0 else 0
        
        await ctx.send(view=_cv2(
            f"### 🎰 Gambling Statistics — {target.display_name}\n"
            f"-# AxioN Casino\n\n"
            f"> 🎮 **Games Played:** `{games_played}`\n"
            f"> 🏆 **Games Won:** `{games_won}`\n"
            f"> 📊 **Win Rate:** `{win_rate:.1f}%`\n"
            f"> 💰 **Total Wagered:** `{total_wagered:,}` {CURRENCY}\n"
            f"> 💵 **Total Profit/Loss:** `{total_profit:+,}` {CURRENCY}\n"
            f"> 🔥 **Biggest Win:** `{biggest_win:,}` {CURRENCY}\n"
            f"> ❄️ **Biggest Loss:** `{biggest_loss:,}` {CURRENCY}",
            footer=self._footer(ctx),
            thumbnail_url=target.display_avatar.url
        ))

    # ─── ROB ─────────────────────────────────────────────────────────── #

    @commands.command(name="rob", aliases=["zsteal"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def rob(self, ctx, member: discord.Member):
        """Attempt to rob another member's wallet."""
        if member.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't rob yourself!"))
        if member.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't rob a bot!"))

        robber = await get_user(ctx.author.id, ctx.guild.id)
        victim = await get_user(member.id, ctx.guild.id)
        now = datetime.datetime.utcnow()

        if robber['last_rob']:
            last = datetime.datetime.fromisoformat(robber['last_rob'])
            diff = now - last
            if diff.total_seconds() < 7200:
                remaining = 7200 - diff.total_seconds()
                minutes = int(remaining // 60)
                return await ctx.send(view=_cv2(
                    f"### ⏰ Cooldown\n\n> You can rob again in **{minutes}m**."
                ))

        if victim['wallet'] < 100:
            return await ctx.send(view=_cv2(
                f"### 💸 Not Worth It\n\n"
                f"> {member.display_name} only has `{victim['wallet']:,}` {CURRENCY} — not worth robbing!"
            ))

        success_chance = random.random()

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET last_rob = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        if success_chance > 0.45:
            stolen = random.randint(int(victim['wallet'] * 0.1), int(victim['wallet'] * 0.4))
            await update_wallet(member.id, ctx.guild.id, -stolen)
            await update_wallet(ctx.author.id, ctx.guild.id, stolen)
            await ctx.send(view=_cv2(
                f"### 🦹 Successful Rob!\n"
                f"-# AxioN Economy\n\n"
                f"> You robbed {member.mention} and got away with `{stolen:,}` {CURRENCY}!",
                footer=self._footer(ctx),
                thumbnail_url=member.display_avatar.url
            ))
        else:
            fine = random.randint(100, min(500, robber['wallet']))
            if robber['wallet'] >= fine:
                await update_wallet(ctx.author.id, ctx.guild.id, -fine)
            await ctx.send(view=_cv2(
                f"### 🚔 Caught!\n"
                f"-# AxioN Economy\n\n"
                f"> You were caught trying to rob {member.mention}!\n"
                f"> You paid a fine of `{fine:,}` {CURRENCY}.",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

    # ─── COINFLIP ─────────────────────────────────────────────────────── #

    @commands.command(name="coinflip", aliases=["cf", "flip"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def coinflip(self, ctx, bet: int):
        """Flip a coin — pick Heads or Tails via buttons and double your bet."""
        data = await get_user(ctx.author.id, ctx.guild.id)

        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.",
                footer=self._footer(ctx)
            ))

        game_id = str(uuid.uuid4())[:8]

        def build_pick_view(disabled=False, chosen=None):
            view = discord.ui.LayoutView(timeout=30)
            container = discord.ui.Container(accent_color=0xf1c40f)
            container.add_item(discord.ui.TextDisplay(
                f"### 🪙 Coinflip\n\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                f"> Pick **Heads** or **Tails**!"
            ))
            container.add_item(discord.ui.ActionRow(
                discord.ui.Button(
                    label="🦅 Heads", style=discord.ButtonStyle.primary,
                    custom_id=f"cf_{game_id}_heads",
                    disabled=disabled,
                ),
                discord.ui.Button(
                    label="🪙 Tails", style=discord.ButtonStyle.secondary,
                    custom_id=f"cf_{game_id}_tails",
                    disabled=disabled,
                ),
            ))
            container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            view.add_item(container)
            return view

        msg = await ctx.send(view=build_pick_view())

        try:
            def check(i):
                return (
                    i.user.id == ctx.author.id
                    and i.message.id == msg.id
                    and i.data.get("custom_id") in [f"cf_{game_id}_heads", f"cf_{game_id}_tails"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            choice = interaction.data["custom_id"].split("_")[-1]  # "heads" or "tails"
            await interaction.response.defer()

            # Disable buttons immediately
            await msg.edit(view=build_pick_view(disabled=True, chosen=choice))
            await asyncio.sleep(0.8)

            result = random.choice(["heads", "tails"])
            won = result == choice
            emoji_map = {"heads": "🦅", "tails": "🪙"}

            if won:
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                await msg.edit(view=_cv2(
                    f"### 🪙 You Won!\n"
                    f"-# AxioN Economy\n\n"
                    f"> 🎯 **Your Pick:** {emoji_map[choice]} `{choice.title()}`\n"
                    f"> 🪙 **Flip Result:** {emoji_map[result]} `{result.title()}`\n"
                    f"> {CURRENCY_EMOJI} **Won:** `{bet:,}` {CURRENCY}",
                    footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
                ))
            else:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                await msg.edit(view=_cv2(
                    f"### 🪙 You Lost!\n"
                    f"-# AxioN Economy\n\n"
                    f"> 🎯 **Your Pick:** {emoji_map[choice]} `{choice.title()}`\n"
                    f"> 🪙 **Flip Result:** {emoji_map[result]} `{result.title()}`\n"
                    f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}",
                    footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
                ))

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Timed Out\n\n> You didn't pick in time. No money taken.", footer=self._footer(ctx)))

    # ─── DICE ──────────────────────────────────────────────────────────── #

    @commands.command(name="dice", aliases=["roll"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def dice(self, ctx, bet: int, target: int = None):
        """Roll dice (1-6). Bet money on a target number or just roll."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}."))
        
        if target and (not 1 <= target <= 6):
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Target must be between 1 and 6."))
        
        roll = random.randint(1, 6)
        
        if not target:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            return await ctx.send(view=_cv2(
                f"### 🎲 Dice Roll\n\n"
                f"> 🎲 **Rolled:** `{roll}`\n"
                f"> 💸 **Cost:** `{bet:,}` {CURRENCY}",
                footer=self._footer(ctx)
            ))
        
        won = roll == target
        if won:
            profit = bet * 5
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            await ctx.send(view=_cv2(
                f"### 🎲 You Won!\n\n"
                f"> 🎯 **Target:** `{target}`\n"
                f"> 🎲 **Rolled:** `{roll}`\n"
                f"> {CURRENCY_EMOJI} **Won:** `{profit:,}` {CURRENCY}",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            await ctx.send(view=_cv2(
                f"### 🎲 You Lost!\n\n"
                f"> 🎯 **Target:** `{target}`\n"
                f"> 🎲 **Rolled:** `{roll}`\n"
                f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

    # ─── ROCK PAPER SCISSORS ───────────────────────────────────────────── #

    @commands.command(name="rps", aliases=["rockpaperscissors"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def rps(self, ctx, bet: int):
        """Play rock, paper, scissors for money."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}."))

        game_id = str(uuid.uuid4())[:8]

        def build_rps_pick_view():
            view = discord.ui.LayoutView(timeout=30)
            container = discord.ui.Container(accent_color=0x5865F2)
            container.add_item(discord.ui.TextDisplay(
                f"### ✊✋✌️ Rock Paper Scissors\n\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                f"> Pick your move!"
            ))
            container.add_item(discord.ui.ActionRow(
                discord.ui.Button(label="✊ Rock", style=discord.ButtonStyle.primary, custom_id=f"rps_{game_id}_rock"),
                discord.ui.Button(label="✋ Paper", style=discord.ButtonStyle.primary, custom_id=f"rps_{game_id}_paper"),
                discord.ui.Button(label="✌️ Scissors", style=discord.ButtonStyle.primary, custom_id=f"rps_{game_id}_scissors"),
            ))
            container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            view.add_item(container)
            return view

        msg = await ctx.send(view=build_rps_pick_view())

        try:
            def check(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id", "").startswith(f"rps_{game_id}_")
                )

            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            choice = interaction.data["custom_id"].split("_")[-1]  # rock / paper / scissors

            bot_choice = random.choice(["rock", "paper", "scissors"])

            # Determine winner
            if choice == bot_choice:
                result = "tie"
            elif (choice == "rock" and bot_choice == "scissors") or \
                 (choice == "paper" and bot_choice == "rock") or \
                 (choice == "scissors" and bot_choice == "paper"):
                result = "win"
            else:
                result = "lose"

            emojis = {"rock": "✊", "paper": "✋", "scissors": "✌️"}
            if result == "win":
                profit = bet * 2
                await update_wallet(ctx.author.id, ctx.guild.id, profit)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                message = (
                    f"### <:Lovebite_Tick:1575858735887159316> You Won!\n\n"
                    f"> 🤖 **Bot:** {emojis[bot_choice]} `{bot_choice.title()}`\n"
                    f"> 👤 **You:** {emojis[choice]} `{choice.title()}`\n"
                    f"> {CURRENCY_EMOJI} **Won:** `{profit:,}` {CURRENCY}"
                )
            elif result == "lose":
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                message = (
                    f"### <:crossout:1575858163004088370> You Lost!\n\n"
                    f"> 🤖 **Bot:** {emojis[bot_choice]} `{bot_choice.title()}`\n"
                    f"> 👤 **You:** {emojis[choice]} `{choice.title()}`\n"
                    f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
                )
            else:
                message = (
                    f"### 🤝 Tie!\n\n"
                    f"> 🤖 **Bot:** {emojis[bot_choice]} `{bot_choice.title()}`\n"
                    f"> 👤 **You:** {emojis[choice]} `{choice.title()}`\n"
                    f"> Your bet was returned!"
                )

            await interaction.response.edit_message(
                view=_cv2(message, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url)
            )

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Timed Out\n\n> You didn't pick in time. Game cancelled.", footer=self._footer(ctx)))

    # ─── MINES ─────────────────────────────────────────────────────────── #

    @commands.command(name="mines")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def mines(self, ctx, bet: int, bombs: int = 3):
        """Click squares to find gems. More bombs = higher risk but better multiplier."""
        data = await get_user(ctx.author.id, ctx.guild.id)

        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}."
            ))
        if not 1 <= bombs <= 20:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bombs must be between 1 and 20."))

        grid_size = 25
        bomb_positions = random.sample(range(grid_size), bombs)
        revealed = []
        game_over = False
        cashed_out = False

        def get_multiplier():
            if not revealed:
                return 1.0
            
            # Probability of picking N safe squares in a row
            # P = (Safe/Total) * (Safe-1/Total-1) * ...
            safe_squares = grid_size - bombs
            probability = 1.0
            for i in range(len(revealed)):
                probability *= (safe_squares - i) / (grid_size - i)
            
            # Multiplier is the inverse of probability
            # 0.95 acts as a 5% house edge
            mult = (1 / probability) * 0.95
            return round(mult, 2)

        def build_grid_view():
            nonlocal game_over, cashed_out
            view = discord.ui.LayoutView(timeout=60)
            
            current_mult = get_multiplier()
            potential_win = int(bet * current_mult)
            
            container = discord.ui.Container(
                discord.ui.TextDisplay(
                    f"### 💣 Mines Game\n"
                    f"-# Bet: `{bet:,}` {CURRENCY} • Bombs: `{bombs}`\n\n"
                    f"> 💰 **Current Multiplier:** `{current_mult}x`\n"
                    f"> 💵 **Potential Win:** `{potential_win:,}` {CURRENCY}\n"
                    f"> 🟦 **Revealed:** `{len(revealed)}/{grid_size - bombs}` safe squares"
                ),
                discord.ui.Separator(),
            )

            for row_idx in range(5):
                row = discord.ui.ActionRow()
                for col_idx in range(5):
                    pos = row_idx * 5 + col_idx
                    if pos in revealed:
                        btn = discord.ui.Button(
                            emoji="💎", style=discord.ButtonStyle.success,
                            custom_id=f"mine_{pos}", disabled=True
                        )
                    elif game_over and pos in bomb_positions:
                        btn = discord.ui.Button(
                            emoji="💣", style=discord.ButtonStyle.danger,
                            custom_id=f"mine_{pos}", disabled=True
                        )
                    elif game_over or cashed_out:
                        btn = discord.ui.Button(
                            emoji="⬛", style=discord.ButtonStyle.secondary,
                            custom_id=f"mine_{pos}", disabled=True
                        )
                    else:
                        btn = discord.ui.Button(
                            emoji="⬛", style=discord.ButtonStyle.secondary,
                            custom_id=f"mine_{pos}"
                        )
                    row.add_item(btn)
                container.add_item(row)

            if not game_over and not cashed_out and revealed:
                cashout_row = discord.ui.ActionRow(
                    discord.ui.Button(
                        label=f"Cash Out ({current_mult}x = {potential_win:,})",
                        style=discord.ButtonStyle.primary,
                        custom_id="cashout"
                    )
                )
                container.add_item(cashout_row)

            container.add_item(discord.ui.TextDisplay(
                f"-#  AxioN Economy • {ctx.author.display_name} "
            ))
            view.add_item(container)
            return view

        msg = await ctx.send(view=build_grid_view())

        while not game_over and not cashed_out:
            try:
                def check(interaction):
                    return (
                        interaction.user.id == ctx.author.id
                        and interaction.message.id == msg.id
                        and interaction.data.get("custom_id", "").startswith(("mine_", "cashout"))
                    )

                interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
                custom_id = interaction.data["custom_id"]

                if custom_id == "cashout":
                    cashed_out = True
                    current_mult = get_multiplier()
                    winnings = int(bet * current_mult)
                    await update_wallet(ctx.author.id, ctx.guild.id, winnings - bet)
                    
                    await interaction.response.edit_message(view=build_grid_view())
                    await ctx.send(view=_cv2(
                        f"### 💰 Cashed Out!\n\n"
                        f"> **Multiplier:** `{current_mult}x`\n"
                        f"> **Won:** `{winnings:,}` {CURRENCY}",
                        footer=self._footer(ctx),
                        thumbnail_url=ctx.author.display_avatar.url
                    ))
                else:
                    pos = int(custom_id.split("_")[1])
                    if pos in bomb_positions:
                        game_over = True
                        await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                        await interaction.response.edit_message(view=build_grid_view())
                        await ctx.send(view=_cv2(
                            f"### 💣 BOOM!\n\n"
                            f"> You hit a bomb and lost `{bet:,}` {CURRENCY}!\n"
                            f"> You had revealed `{len(revealed)}` safe squares.",
                            footer=self._footer(ctx),
                            thumbnail_url=ctx.author.display_avatar.url
                        ))
                    else:
                        revealed.append(pos)
                        if len(revealed) == grid_size - bombs:
                            cashed_out = True
                            current_mult = get_multiplier()
                            winnings = int(bet * current_mult)
                            await update_wallet(ctx.author.id, ctx.guild.id, winnings - bet)
                            await interaction.response.edit_message(view=build_grid_view())
                            await ctx.send(view=_cv2(
                                f"### 🏆 Cleared the Board!\n\n"
                                f"> **Won:** `{winnings:,}` {CURRENCY}",
                                footer=self._footer(ctx)
                            ))
                        else:
                            await interaction.response.edit_message(view=build_grid_view())

            except asyncio.TimeoutError:
                if not game_over and not cashed_out:
                    game_over = True
                    # Attempt to disable buttons on timeout
                    try:
                        await msg.edit(view=build_grid_view())
                    except:
                        pass
                    await ctx.send(view=_cv2(
                        f"### ⏰ Game Timed Out\n\n> Game ended due to inactivity. Your bet has been returned."
                    ))
                break

# ─── BANK ─────────────────────────────────────────────────────────── #

    @commands.group(name="bank", invoke_without_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def bank(self, ctx):
        """View your bank balance."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        await ctx.send(view=_cv2(
            f"### 🏦 Bank — {ctx.author.display_name}\n"
            f"-# AxioN Economy\n\n"
            f"> 🏦 **Bank Balance:** `{data['bank']:,} / {data['bank_limit']:,}` {CURRENCY_EMOJI}\n"
            f"> 👛 **Wallet:** `{data['wallet']:,}` {CURRENCY_EMOJI}\n"
            f"> 📈 **Interest Rate:** `2% daily` on stored amount",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @bank.command(name="deposit", aliases=["dep"])
    async def bank_deposit(self, ctx, amount: str):
        """Deposit ZDollars into your bank."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if amount.lower() == "all":
            deposit_amount = data['wallet']
        else:
            try:
                deposit_amount = int(amount)
            except ValueError:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Enter a valid amount or `all`."))

        if deposit_amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))
        
        if data['wallet'] < deposit_amount:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Wallet: `{data['wallet']:,}` {CURRENCY_EMOJI}"
            ))

        space = data['bank_limit'] - data['bank']
        if space <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Bank Full\n\n> Your bank is at capacity!"))
        
        final_amount = min(deposit_amount, space)

        await update_wallet(ctx.author.id, ctx.guild.id, -final_amount)
        await update_bank(ctx.author.id, ctx.guild.id, final_amount)
        
        await ctx.send(view=_cv2(
            f"### 🏦 Deposit Successful\n\n"
            f"> Deposited `{final_amount:,}` {CURRENCY_EMOJI} into your bank.",
            footer=self._footer(ctx)
        ))

    @bank.command(name="withdraw", aliases=["with"])
    async def bank_withdraw(self, ctx, amount: str):
        """Withdraw ZDollars from your bank."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if amount.lower() == "all":
            withdraw_amount = data['bank']
        else:
            try:
                withdraw_amount = int(amount)
            except ValueError:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Enter a valid amount or `all`."))

        if withdraw_amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))
        
        if data['bank'] < withdraw_amount:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Bank: `{data['bank']:,}` {CURRENCY_EMOJI}"
            ))

        await update_bank(ctx.author.id, ctx.guild.id, -withdraw_amount)
        await update_wallet(ctx.author.id, ctx.guild.id, withdraw_amount)
        
        await ctx.send(view=_cv2(
            f"### 🏦 Withdrawal Successful\n\n"
            f"> Withdrew `{withdraw_amount:,}` {CURRENCY_EMOJI} from your bank.",
            footer=self._footer(ctx)
        ))

    @bank.command(name="extend", aliases=["expand"])
    async def bank_extend(self, ctx, amount: str):
        """Pay to increase your bank capacity by 1.5x the amount paid."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if amount.lower() == "all":
            payment = data['wallet']
        else:
            try:
                payment = int(amount)
            except ValueError:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Enter a valid amount or `all`."))

        if payment <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))
            
        if data['wallet'] < payment:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> You only have `{data['wallet']:,}` {CURRENCY_EMOJI} in your wallet."
            ))

        extension_bonus = int(payment * 1.5)
        
        # Execute updates to database
        await update_wallet(ctx.author.id, ctx.guild.id, -payment)
        await update_bank_limit(ctx.author.id, ctx.guild.id, extension_bonus)
        
        # Refresh data to show the new limit correctly in the final message
        new_data = await get_user(ctx.author.id, ctx.guild.id)
        
        await ctx.send(view=_cv2(
            f"### 📈 Bank Capacity Extended\n\n"
            f"> **Paid:** `{payment:,}` {CURRENCY_EMOJI}\n"
            f"> **Capacity Added:** `{extension_bonus:,}` {CURRENCY_EMOJI}\n"
            f"> **New Limit:** `{new_data['bank_limit']:,}` {CURRENCY_EMOJI}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── LEADERBOARD ─────────────────────────────────────────────────────── #

    @commands.group(name="zleaderboard", aliases=["zlb", "top"], invoke_without_command=True)
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def leaderboard(self, ctx):
        """Show server balance leaderboard."""
        await self.balance_top_server(ctx)

    @leaderboard.command(name="server")
    async def balance_top_server(self, ctx):
        """Show top balances in this server."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT user_id, wallet + bank as total FROM economy WHERE guild_id = ? ORDER BY total DESC LIMIT 10",
                (ctx.guild.id,)
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.send(view=_cv2("### 📊 No Data\n\n> No economy data found for this server."))

        medals = ["🥇", "🥈", "🥉"]
        text = ""
        for i, (user_id, total) in enumerate(rows):
            medal = medals[i] if i < 3 else f"`#{i+1}`"
            member = ctx.guild.get_member(user_id)
            name = member.display_name if member else f"User {user_id}"
            text += f"> {medal} **{name}** — `{total:,}` {CURRENCY}\n"

        await ctx.send(view=_cv2(
            f"### 🏆 Server Leaderboard\n"
            f"-# {ctx.guild.name}\n\n"
            f"{text}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.guild.icon.url if ctx.guild.icon else PLACEHOLDER
        ))

    @leaderboard.command(name="global")
    async def balance_top_global(self, ctx):
        """Show global balance leaderboard."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT user_id, SUM(wallet + bank) as total FROM economy GROUP BY user_id ORDER BY total DESC LIMIT 10"
            ) as cursor:
                rows = await cursor.fetchall()

        medals = ["🥇", "🥈", "🥉"]
        text = ""
        for i, (user_id, total) in enumerate(rows):
            medal = medals[i] if i < 3 else f"`#{i+1}`"
            user = self.bot.get_user(user_id)
            name = user.name if user else f"User {user_id}"
            text += f"> {medal} **{name}** — `{total:,}` {CURRENCY}\n"

        await ctx.send(view=_cv2(
            f"### 🌐 Global Leaderboard\n"
            f"-# Top earners across all servers\n\n"
            f"{text}",
            footer=self._footer(ctx),
            thumbnail_url=self.bot.user.display_avatar.url
        ))

    @leaderboard.command(name="exp", aliases=["level", "levels"])
    async def balance_top_xp(self, ctx):
        """Show the top XP/level players in this server."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT user_id, level, xp FROM economy WHERE guild_id = ? ORDER BY level DESC, xp DESC LIMIT 10",
                (ctx.guild.id,)
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.send(view=_cv2("### 📊 No Data\n\n> No XP data found for this server."))

        medals = ["🥇", "🥈", "🥉"]
        text = ""
        for i, (user_id, level, xp) in enumerate(rows):
            medal = medals[i] if i < 3 else f"`#{i+1}`"
            member = ctx.guild.get_member(user_id)
            name = member.display_name if member else f"User {user_id}"
            xp_needed = level * 100
            text += f"> {medal} **{name}** — Lv.`{level}` • `{xp}/{xp_needed}` XP\n"

        await ctx.send(view=_cv2(
            f"### 🏆 XP Leaderboard\n"
            f"-# {ctx.guild.name}\n\n"
            f"{text}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.guild.icon.url if ctx.guild.icon else PLACEHOLDER
        ))

    # ─── INVEST ─────────────────────────────────────────────────────────── #

    STOCKS = {
        "ZNOX": {"name": "AxioN Corp", "volatility": 0.15, "base": 100},
        "DISC": {"name": "Discord Inc", "volatility": 0.10, "base": 250},
        "CRPT": {"name": "CryptoCoin", "volatility": 0.40, "base": 50},
        "GOLD": {"name": "Gold ETF", "volatility": 0.05, "base": 500},
        "TECH": {"name": "Tech Index", "volatility": 0.20, "base": 150},
    }

    @commands.group(name="invest", invoke_without_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def invest(self, ctx):
        """Investment system — grow your money in the stock market."""
        prices_text = ""
        for ticker, info in self.STOCKS.items():
            change = random.uniform(-info['volatility'], info['volatility'])
            price = int(info['base'] * (1 + change))
            trend = "📈" if change > 0 else "📉"
            prices_text += f"> {trend} **{ticker}** ({info['name']}) — `{price:,} {CURRENCY}/share`\n"

        await ctx.send(view=_cv2(
            f"### 📈 Stock Market\n"
            f"-# AxioN Economy\n\n"
            f"{prices_text}\n"
            f"> Use `invest buy <ticker> <shares>` to invest\n"
            f"> Use `invest sell <ticker> <shares>` to sell\n"
            f"> Use `invest portfolio` to view your investments",
            footer=self._footer(ctx)
        ))

    @invest.command(name="buy")
    async def invest_buy(self, ctx, ticker: str, shares: int):
        """Buy shares of a stock."""
        ticker = ticker.upper()
        if ticker not in self.STOCKS:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Unknown Stock\n\n> Valid tickers: {', '.join(self.STOCKS.keys())}"
            ))
        if shares <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Shares must be greater than 0."))

        stock = self.STOCKS[ticker]
        change = random.uniform(-stock['volatility'] / 2, stock['volatility'] / 2)
        price = int(stock['base'] * (1 + change))
        total_cost = price * shares

        data = await get_user(ctx.author.id, ctx.guild.id)
        if data['wallet'] < total_cost:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> Cost: `{total_cost:,}` {CURRENCY} | Wallet: `{data['wallet']:,}` {CURRENCY}"
            ))

        await update_wallet(ctx.author.id, ctx.guild.id, -total_cost)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                INSERT INTO investments (user_id, guild_id, stock, amount, invested_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, guild_id, stock) DO UPDATE SET amount = amount + ?
            """, (ctx.author.id, ctx.guild.id, ticker, shares, datetime.datetime.utcnow().isoformat(), shares))
            await db.commit()

        await ctx.send(view=_cv2(
            f"### 📈 Purchase Complete\n\n"
            f"> **Stock:** `{ticker}` ({stock['name']})\n"
            f"> **Shares:** `{shares}`\n"
            f"> **Price/Share:** `{price:,}` {CURRENCY}\n"
            f"> **Total Cost:** `{total_cost:,}` {CURRENCY}",
            footer=self._footer(ctx)
        ))

    @invest.command(name="sell")
    async def invest_sell(self, ctx, ticker: str, shares: int):
        """Sell shares of a stock."""
        ticker = ticker.upper()
        if ticker not in self.STOCKS:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Unknown Stock\n\n> Valid tickers: {', '.join(self.STOCKS.keys())}"
            ))

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT amount FROM investments WHERE user_id = ? AND guild_id = ? AND stock = ?",
                (ctx.author.id, ctx.guild.id, ticker)
            ) as cursor:
                row = await cursor.fetchone()

        if not row or row[0] < shares:
            owned = row[0] if row else 0
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Shares\n\n> You own `{owned}` shares of `{ticker}`."
            ))

        stock = self.STOCKS[ticker]
        change = random.uniform(-stock['volatility'], stock['volatility'])
        price = int(stock['base'] * (1 + change))
        total_earned = price * shares

        await update_wallet(ctx.author.id, ctx.guild.id, total_earned)

        async with aiosqlite.connect(DB_PATH) as db:
            if row[0] == shares:
                await db.execute(
                    "DELETE FROM investments WHERE user_id = ? AND guild_id = ? AND stock = ?",
                    (ctx.author.id, ctx.guild.id, ticker)
                )
            else:
                await db.execute(
                    "UPDATE investments SET amount = amount - ? WHERE user_id = ? AND guild_id = ? AND stock = ?",
                    (shares, ctx.author.id, ctx.guild.id, ticker)
                )
            await db.commit()

        await ctx.send(view=_cv2(
            f"### 💵 Sale Complete\n\n"
            f"> **Stock:** `{ticker}` ({stock['name']})\n"
            f"> **Shares Sold:** `{shares}`\n"
            f"> **Price/Share:** `{price:,}` {CURRENCY}\n"
            f"> **Total Earned:** `{total_earned:,}` {CURRENCY}",
            footer=self._footer(ctx)
        ))

    @invest.command(name="portfolio")
    async def invest_portfolio(self, ctx):
        """View your investment portfolio."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT stock, amount FROM investments WHERE user_id = ? AND guild_id = ?",
                (ctx.author.id, ctx.guild.id)
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.send(view=_cv2("### 📊 Empty Portfolio\n\n> You have no active investments."))

        text = ""
        total_value = 0
        for stock, amount in rows:
            info = self.STOCKS.get(stock, {"name": stock, "base": 100, "volatility": 0.1})
            price = int(info['base'] * (1 + random.uniform(-0.05, 0.05)))
            value = price * amount
            total_value += value
            text += f"> 📊 **{stock}** — `{amount}` shares @ `{price:,}` = `{value:,}` {CURRENCY}\n"

        await ctx.send(view=_cv2(
            f"### 💼 Investment Portfolio\n"
            f"-# {ctx.author.display_name}\n\n"
            f"{text}\n"
            f"> 💰 **Total Portfolio Value:** `{total_value:,}` {CURRENCY}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── LOTTERY ─────────────────────────────────────────────────────────── #

    @commands.group(name="lottery", aliases=["lotto"], invoke_without_command=True)
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def lottery(self, ctx):
        """Join the server lottery for a chance to win big!"""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT pot, ticket_price FROM lottery WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        pot = row[0] if row else 0
        ticket_price = row[1] if row else 100

        await ctx.send(view=_cv2(
            f"### 🎰 Server Lottery\n"
            f"-# {ctx.guild.name}\n\n"
            f"> 🏆 **Current Pot:** `{pot:,}` {CURRENCY}\n"
            f"> <:MekoTicket:1575933768991121468> **Ticket Price:** `{ticket_price:,}` {CURRENCY}\n\n"
            f"> Use `lottery buy` to buy a ticket\n"
            f"> Use `lottery draw` to draw a winner (Admin)",
            footer=self._footer(ctx),
            thumbnail_url=ctx.guild.icon.url if ctx.guild.icon else PLACEHOLDER
        ))

    @lottery.command(name="buy")
    async def lottery_buy(self, ctx):
        """Buy a lottery ticket."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT ticket_price FROM lottery WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        ticket_price = row[0] if row else 100
        data = await get_user(ctx.author.id, ctx.guild.id)

        if data['wallet'] < ticket_price:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> Ticket costs `{ticket_price:,}` {CURRENCY}."
            ))

        await update_wallet(ctx.author.id, ctx.guild.id, -ticket_price)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                INSERT INTO lottery (guild_id, pot, ticket_price)
                VALUES (?, ?, 100)
                ON CONFLICT(guild_id) DO UPDATE SET pot = pot + ?
            """, (ctx.guild.id, ticket_price, ticket_price))
            await db.commit()

        await ctx.send(view=_cv2(
            f"### <:MekoTicket:1575933768991121468> Ticket Purchased!\n\n"
            f"> You bought a lottery ticket for `{ticket_price:,}` {CURRENCY}.\n"
            f"> Good luck! 🍀",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @lottery.command(name="draw")
    async def lottery_draw(self, ctx):
        """Draw a lottery winner (Owner only)."""
        if ctx.author.id not in OWNERS:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> This command is only available to bot owners."))
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT pot FROM lottery WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()

        if not row or row[0] == 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> No Pot\n\n> No lottery pot to draw from."))

        pot = row[0]
        members = [m for m in ctx.guild.members if not m.bot]
        if not members:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> No Members\n\n> No eligible members."))

        winner = random.choice(members)
        await update_wallet(winner.id, ctx.guild.id, pot)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE lottery SET pot = 0 WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()

        await ctx.send(view=_cv2(
            f"### 🎰 Lottery Winner!\n"
            f"-# {ctx.guild.name}\n\n"
            f"> 🏆 **Winner:** {winner.mention}\n"
            f"> {CURRENCY_EMOJI} **Prize:** `{pot:,}` {CURRENCY}\n"
            f"> 🎉 Congratulations!",
            footer=self._footer(ctx),
            thumbnail_url=winner.display_avatar.url
        ))

    # ─── TRADE ─────────────────────────────────────────────────────────── #

    @commands.command(name="trade")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def trade(self, ctx, member: discord.Member, amount: int):
        """Propose a trade to another member."""
        if member.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't trade with yourself!"))
        if member.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't trade with a bot!"))
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))

        sender = await get_user(ctx.author.id, ctx.guild.id)
        if sender['wallet'] < amount:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Wallet: `{sender['wallet']:,}` {CURRENCY}"
            ))

        trade_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### 🤝 Trade Request\n"
                    f"-# AxioN Economy\n\n"
                    f"> 📤 **From:** {ctx.author.mention}\n"
                    f"> 📥 **To:** {member.mention}\n"
                    f"> {CURRENCY_EMOJI} **Amount:** `{amount:,}` {CURRENCY}\n\n"
                    f"> {member.mention}, do you accept this trade?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                    description="Trade Target"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id="trade_accept"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id="trade_decline"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        trade_view.add_item(container)
        msg = await ctx.send(view=trade_view)

        try:
            def check(interaction):
                return (
                    interaction.user.id == member.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in ["trade_accept", "trade_decline"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)

            if interaction.data["custom_id"] == "trade_accept":
                sender = await get_user(ctx.author.id, ctx.guild.id)
                if sender['wallet'] < amount:
                    await interaction.response.send_message(
                        view=_cv2("### <:crossout:1575858163004088370> Trade Failed\n\n> Sender no longer has enough funds."),
                        ephemeral=True
                    )
                    return

                await update_wallet(ctx.author.id, ctx.guild.id, -amount)
                await update_wallet(member.id, ctx.guild.id, amount)
                await interaction.response.edit_message(
                    view=_cv2(
                        f"### <:Lovebite_Tick:1575858735887159316> Trade Complete!\n\n"
                        f"> `{amount:,}` {CURRENCY} transferred from {ctx.author.mention} to {member.mention}.",
                        footer=self._footer(ctx)
                    )
                )
            else:
                await interaction.response.edit_message(
                    view=_cv2(
                        f"### <:crossout:1575858163004088370> Trade Declined\n\n"
                        f"> {member.display_name} declined the trade.",
                        footer=self._footer(ctx)
                    )
                )

        except asyncio.TimeoutError:
            await ctx.send(view=_cv2("### ⏰ Trade Expired\n\n> The trade request timed out."))

    # ─── BONUS COMMANDS ─────────────────────────────────────────────────── #

    @staticmethod
    def hand_to_images(hand: List[Card]) -> List[Image.Image]:
        """Convert card hand to images."""
        return [Image.open(os.path.join(CARDS_PATH, card.image)) for card in hand if os.path.exists(os.path.join(CARDS_PATH, card.image))]

    @staticmethod
    def center(*hands) -> Image.Image:
        """Center card hands on table background."""
        try:
            bg: Image.Image = Image.open(os.path.join(CARDS_PATH, 'table.png'))
        except:
            # Fallback if table image doesn't exist
            bg = Image.new('RGBA', (800, 600), color=(34, 139, 34))
        
        bg_center_x = bg.size[0] // 2
        bg_center_y = bg.size[1] // 2

        if not hands or not hands[0]:
            return bg

        img_w = hands[0][0].size[0]
        img_h = hands[0][0].size[1]

        start_y = bg_center_y - (((len(hands) * img_h) + ((len(hands) - 1) * 15)) // 2)

        for hand in hands:
            start_x = bg_center_x - (((len(hand) * img_w) + ((len(hand) - 1) * 10)) // 2)
            for card in hand:
                bg.alpha_composite(card, (start_x, start_y))
                start_x += img_w + 10
            start_y += img_h + 15

        return bg

    def output_bj(self, name, *hands) -> None:
        """Save blackjack table image."""
        try:
            self.center(*map(self.hand_to_images, hands)).save(f'data/{name}.png')
        except Exception as e:
            print(f"Error saving blackjack image: {e}")

    @staticmethod
    def calc_hand(hand: List[Card]) -> int:
        """Calculate blackjack hand value."""
        non_aces = [c for c in hand if c.symbol != 'A']
        aces = [c for c in hand if c.symbol == 'A']
        total_sum = 0
        for card in non_aces:
            if not card.down:
                if card.symbol in 'JQK':
                    total_sum += 10
                else:
                    total_sum += card.value
        for card in aces:
            if not card.down:
                if total_sum <= 10:
                    total_sum += 11
                else:
                    total_sum += 1
        return total_sum

    @commands.command(name="slots", aliases=['slot'])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def slots(self, ctx, bet: int):
        """Spin the slot machine! Match 3 to win big."""
        data = await get_user(ctx.author.id, ctx.guild.id)

        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Wallet: `{data['wallet']:,}` {CURRENCY}",
                footer=self._footer(ctx)
            ))

        # Symbol table: (emoji, weight, multiplier if 3-of-a-kind)
        SYMBOLS = [
            ("💎", 2,  20),
            ("👑", 3,  15),
            ("🌟", 5,  10),
            ("🔥", 7,   7),
            ("🍀", 10,  5),
            ("💰", 12,  4),
            ("🎯", 15,  3),
            ("🍋", 20,  2),
            ("🍒", 26,  1.5),
        ]
        sym_emojis, sym_weights, sym_mults = zip(*SYMBOLS)

        # Pre-determine outcome (25% win rate)
        if random.random() < 0.25:
            # Winning spin — pick a symbol weighted by rarity
            win_sym = random.choices(sym_emojis, weights=sym_weights, k=1)[0]
            final = [win_sym, win_sym, win_sym]
        else:
            # Losing spin — guarantee no 3-of-a-kind
            while True:
                final = random.choices(sym_emojis, weights=sym_weights, k=3)
                if not (final[0] == final[1] == final[2]):
                    break

        def slot_display(r1, r2, r3, spinning=False):
            if spinning:
                spin_sym = random.choices(sym_emojis, weights=sym_weights, k=3)
                return f"╔══════════════╗\n║  {spin_sym[0]}  {spin_sym[1]}  {spin_sym[2]}  ║\n╚══════════════╝"
            return f"╔══════════════╗\n║  {r1}  {r2}  {r3}  ║\n╚══════════════╝"

        # ── Initial spin message ────────────────────────────────────────
        msg = await ctx.send(view=_cv2(
            f"### 🎰 Slot Machine\n\n"
            f"```\n{slot_display(0,0,0,spinning=True)}\n```\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> 🎲 Spinning...",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

        # ── Animate 3 spin frames ───────────────────────────────────────
        for _ in range(3):
            await asyncio.sleep(0.7)
            await msg.edit(view=_cv2(
                f"### 🎰 Slot Machine\n\n"
                f"```\n{slot_display(0,0,0,spinning=True)}\n```\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                f"> 🎲 Spinning...",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

        # ── Reveal result ───────────────────────────────────────────────
        await asyncio.sleep(0.7)
        r1, r2, r3 = final

        if r1 == r2 == r3:
            mult = sym_mults[sym_emojis.index(r1)]
            winnings = int(bet * mult)
            profit   = winnings - bet
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result_text = (
                f"### 🎰 JACKPOT! 🎉\n\n"
                f"```\n{slot_display(r1,r2,r3)}\n```\n"
                f"> ✨ **3x {r1}** — `{mult}x` multiplier!\n"
                f"> {CURRENCY_EMOJI} **Won:** `{winnings:,}` {CURRENCY}\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}"
            )
        elif r1 == r2 or r2 == r3 or r1 == r3:
            # Two matching — consolation 0.5x back
            partial = int(bet * 0.5)
            await update_wallet(ctx.author.id, ctx.guild.id, -(bet - partial))
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -(bet - partial), False)
            result_text = (
                f"### 🎰 Close! Almost...\n\n"
                f"```\n{slot_display(r1,r2,r3)}\n```\n"
                f"> 😅 Two matching! Consolation: `{partial:,}` {CURRENCY} back\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}"
            )
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result_text = (
                f"### 🎰 No Match!\n\n"
                f"```\n{slot_display(r1,r2,r3)}\n```\n"
                f"> 😢 Better luck next time!\n"
                f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
            )

        await msg.edit(view=_cv2(result_text, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    @commands.command(name="blackjack", aliases=["bj", "blackjacks"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def blackjack_game(self, ctx, bet: int):
        """Play blackjack against the dealer with card images."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Wallet: `{data['wallet']:,}` {CURRENCY}"
            ))

        try:
            deck = [Card(suit, num) for num in range(2, 15) for suit in Card.suits]
            random.shuffle(deck)

            player_hand: List[Card] = []
            dealer_hand: List[Card] = []

            player_hand.append(deck.pop())
            dealer_hand.append(deck.pop())
            player_hand.append(deck.pop())
            dealer_hand.append(deck.pop())

            dealer_hand[1] = dealer_hand[1].flip()

            player_score = self.calc_hand(player_hand)
            dealer_score = self.calc_hand(dealer_hand)

            async def out_table(**kwargs) -> discord.Message:
                try:
                    self.output_bj(ctx.author.id, dealer_hand, player_hand)
                    embed = discord.Embed(**kwargs)
                    file = discord.File(f"data/{ctx.author.id}.png", filename=f"{ctx.author.id}.png")
                    embed.set_image(url=f"attachment://{ctx.author.id}.png")
                    embed.set_author(name=ctx.author.display_name, icon_url=ctx.author.display_avatar.url)
                    embed.set_footer(text=f"Bet: {bet:,} {CURRENCY}  •  Requested by {ctx.author.display_name}")
                    msg: discord.Message = await ctx.send(file=file, embed=embed)
                    return msg
                except Exception as e:
                    print(f"Error creating blackjack table: {e}")
                    return None

            def check(reaction: discord.Reaction, user) -> bool:
                return all((
                    str(reaction.emoji) in ("🇸", "🇭"),
                    user == ctx.author,
                    user != self.bot.user,
                    reaction.message == msg
                ))

            standing = False

            while True:
                player_score = self.calc_hand(player_hand)
                dealer_score = self.calc_hand(dealer_hand)

                if player_score == 21:
                    result = ("Blackjack!", 'won')
                    break

                elif player_score > 21:
                    result = ("Player busts", 'lost')
                    break

                msg = await out_table(
                    title=f"🃏 {ctx.author.display_name}'s Turn",
                    description=f"Your hand: {player_score}\nDealer's hand: {dealer_score}\n\n🇭 = Hit | 🇸 = Stand"
                )

                if msg:
                    await msg.add_reaction("🇭")
                    await msg.add_reaction("🇸")

                    try:
                        reaction, _ = await self.bot.wait_for('reaction_add', timeout=60, check=check)
                    except asyncio.TimeoutError:
                        if msg:
                            await msg.delete()
                        return

                    if str(reaction.emoji) == "🇭":
                        player_hand.append(deck.pop())
                        if msg:
                            await msg.delete()
                        continue

                    elif str(reaction.emoji) == "🇸":
                        standing = True
                        if msg:
                            await msg.delete()
                        break
                else:
                    break

            if standing:
                dealer_hand[1] = dealer_hand[1].flip()
                player_score = self.calc_hand(player_hand)
                dealer_score = self.calc_hand(dealer_hand)

                while dealer_score < 17:
                    dealer_hand.append(deck.pop())
                    dealer_score = self.calc_hand(dealer_hand)

                if dealer_score == 21:
                    result = ('Dealer blackjack', 'lost')
                elif dealer_score > 21:
                    result = ("Dealer busts", 'won')
                elif dealer_score == player_score:
                    result = ("Tie!", 'kept')
                elif dealer_score > player_score:
                    result = ("You lose!", 'lost')
                elif dealer_score < player_score:
                    result = ("You win!", 'won')

            color = (
                discord.Color.red() if result[1] == 'lost'
                else discord.Color.green() if result[1] == 'won'
                else discord.Color.blue()
            )

            # Process winnings
            if result[1] == 'won':
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
            elif result[1] == 'lost':
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)

            msg = await out_table(
                title=f"🃏 {ctx.author.display_name} — {result[0]}",
                color=color,
                description=(
                    f"**You {result[1]}**\nYour hand: {player_score}\n" +
                    f"Dealer's hand: {dealer_score}"
                )
            )

            if os.path.exists(f'data/{ctx.author.id}.png'):
                os.remove(f'data/{ctx.author.id}.png')

        except Exception as e:
            print(f"Blackjack error: {e}")
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to start blackjack game."))

    # ─── CRIME & EXTRA COMMANDS ──────────────────────────────────────── #
    @commands.cooldown(1, 3600, commands.BucketType.user)
    async def crime(self, ctx):
        """Attempt a crime for big rewards (but risk getting caught)."""
        crimes = [
            ("🏦 Bank Heist", 1000, 5000, 0.3),
            ("🚗 Car Theft", 300, 1000, 0.5),
            ("💻 Cybercrime", 500, 2000, 0.4),
            ("🏪 Store Robbery", 200, 800, 0.6),
            ("🎭 Scam Operation", 400, 1500, 0.45),
        ]
        crime_name, min_reward, max_reward, fail_chance = random.choice(crimes)
        data = await get_user(ctx.author.id, ctx.guild.id)

        if random.random() < fail_chance:
            fine = random.randint(200, min(1000, max(100, data['wallet'])))
            if data['wallet'] >= fine:
                await update_wallet(ctx.author.id, ctx.guild.id, -fine)
            await ctx.send(view=_cv2(
                f"### 🚔 Caught!\n"
                f"-# {crime_name}\n\n"
                f"> You were caught and fined `{fine:,}` {CURRENCY}!",
                footer=self._footer(ctx)
            ))
        else:
            reward = random.randint(min_reward, max_reward)
            await update_wallet(ctx.author.id, ctx.guild.id, reward)
            await ctx.send(view=_cv2(
                f"### 💰 Crime Successful!\n"
                f"-# {crime_name}\n\n"
                f"> You got away with `{reward:,}` {CURRENCY}!",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

    @commands.command(name="zprofile")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def profile(self, ctx, member: discord.Member = None):
        """View your full economy profile."""
        target = member or ctx.author
        data = await get_user(target.id, ctx.guild.id)
        xp_needed = data['level'] * 100
        progress = int((data['xp'] / xp_needed) * 10)
        bar = "█" * progress + "░" * (10 - progress)
        net_worth = data['wallet'] + data['bank']

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT COUNT(*) FROM economy WHERE guild_id = ? AND wallet + bank > ?",
                (ctx.guild.id, net_worth)
            ) as cursor:
                rank_row = await cursor.fetchone()
        rank = (rank_row[0] if rank_row else 0) + 1

        await ctx.send(view=_cv2(
            f"### 👤 Profile — {target.display_name}\n"
            f"-# AxioN Economy\n\n"
            f"> 🏆 **Level:** `{data['level']}` • `[{bar}]` `{data['xp']}/{xp_needed} XP`\n"
            f"> 🥇 **Server Rank:** `#{rank}`\n"
            f"> 👛 **Wallet:** `{data['wallet']:,}` {CURRENCY}\n"
            f"> 🏦 **Bank:** `{data['bank']:,}` {CURRENCY}\n"
            f"> 💎 **Net Worth:** `{net_worth:,}` {CURRENCY}\n"
            f"> 💰 **Total Earned:** `{data['total_earned']:,}` {CURRENCY}",
            footer=self._footer(ctx),
            thumbnail_url=target.display_avatar.url
        ))

    # ─── BEG COMMAND ─────────────────────────────────────────────────── #

    @commands.command(name="beg")
    @commands.cooldown(1, 300, commands.BucketType.user)
    async def beg(self, ctx):
        """Beg for some ZDollars (5 minute cooldown)."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        # Success rate 60%
        if random.random() < 0.6:
            amount = random.randint(50, 200)
            await update_wallet(ctx.author.id, ctx.guild.id, amount)
            await ctx.send(view=_cv2(
                f"### 🙏 Someone Gave You Money!\n"
                f"-# AxioN Economy\n\n"
                f"> 💵 **Received:** `{amount:,}` {CURRENCY}\n"
                f"> A kind stranger gave you some money!",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))
        else:
            await ctx.send(view=_cv2(
                f"### 😢 No One Helped\n"
                f"-# AxioN Economy\n\n"
                f"> Nobody wanted to give you money. Try again later!",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

    # ─── FISH ───────────────────────────────────────────────────────────── #

    @commands.command(name="fish", aliases=["fishing"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def fish(self, ctx):
        """Go fishing! Cast your line and see what you catch. (1-hour cooldown)"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        now  = datetime.datetime.utcnow()

        if data.get("last_fish"):
            last = datetime.datetime.fromisoformat(data["last_fish"])
            diff = now - last
            if diff.total_seconds() < 3600:
                remaining = 3600 - diff.total_seconds()
                mins = int(remaining // 60)
                secs = int(remaining % 60)
                return await ctx.send(view=_cv2(
                    f"### 🎣 Rod Still Drying!\n\n> Cast again in **{mins}m {secs}s**.",
                    footer=self._footer(ctx)
                ))

        catches = [
            ("🦈 Shark",       1200, 2500, 2),
            ("🐟 Tuna",        600,  1200, 5),
            ("🐠 Clownfish",   300,  700,  8),
            ("🦞 Lobster",     400,  900,  6),
            ("🐡 Pufferfish",  200,  500,  10),
            ("🐟 Bass",        100,  300,  15),
            ("🦐 Shrimp",      50,   150,  20),
            ("🐚 Shell",       10,   60,   20),
            ("👟 Old Boot",    0,    0,    8),
            ("🎣 Nothing...",  0,    0,    6),
        ]
        names, min_vals, max_vals, weights = zip(*catches)
        idx   = random.choices(range(len(catches)), weights=list(weights), k=1)[0]
        name, min_v, max_v, _ = catches[idx]
        earned = random.randint(min_v, max_v) if max_v > 0 else 0

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET last_fish = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        if earned > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, earned)
            await add_xp(ctx.author.id, ctx.guild.id, 20)
            result = (
                f"### 🎣 You Caught Something!\n\n"
                f"> **{name}**\n"
                f"> {CURRENCY_EMOJI} **Sold for:** `{earned:,}` {CURRENCY}\n"
                f"> ⭐ **+20 XP**"
            )
        else:
            result = f"### 🎣 Tough Luck...\n\n> You reeled in a **{name}**\n> Better luck next cast!"

        await ctx.send(view=_cv2(result, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    # ─── HUNT ────────────────────────────────────────────────────────────── #

    @commands.command(name="hunt", aliases=["hunting"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def hunt(self, ctx):
        """Go hunting in the wild for animals and rewards. (1-hour cooldown)"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        now  = datetime.datetime.utcnow()

        if data.get("last_hunt"):
            last = datetime.datetime.fromisoformat(data["last_hunt"])
            diff = now - last
            if diff.total_seconds() < 3600:
                remaining = 3600 - diff.total_seconds()
                mins = int(remaining // 60)
                secs = int(remaining % 60)
                return await ctx.send(view=_cv2(
                    f"### 🏹 Ammo Reloading!\n\n> Hunt again in **{mins}m {secs}s**.",
                    footer=self._footer(ctx)
                ))

        hunts = [
            ("🐉 Dragon",     3000, 6000, 1),
            ("🦁 Lion",       1000, 2500, 4),
            ("🐺 Wolf",       500,  1200, 8),
            ("🦌 Deer",       300,  700,  14),
            ("🐗 Boar",       200,  500,  16),
            ("🐇 Rabbit",     80,   200,  22),
            ("🐦 Bird",       30,   100,  25),
            ("🌿 Nothing",    0,    0,    10),
        ]
        names, min_vals, max_vals, weights = zip(*hunts)
        idx = random.choices(range(len(hunts)), weights=list(weights), k=1)[0]
        name, min_v, max_v, _ = hunts[idx]
        earned = random.randint(min_v, max_v) if max_v > 0 else 0

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET last_hunt = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        if earned > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, earned)
            await add_xp(ctx.author.id, ctx.guild.id, 25)
            result = (
                f"### 🏹 Successful Hunt!\n\n"
                f"> **{name}**\n"
                f"> {CURRENCY_EMOJI} **Earned:** `{earned:,}` {CURRENCY}\n"
                f"> ⭐ **+25 XP**"
            )
        else:
            result = f"### 🏹 Nothing Today\n\n> You searched the forest but found **nothing**.\n> Try again later!"

        await ctx.send(view=_cv2(result, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    # ─── DIG ─────────────────────────────────────────────────────────────── #

    @commands.command(name="dig", aliases=["excavate"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def dig(self, ctx):
        """Dig for buried treasure! Random loot every 45 minutes."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        now  = datetime.datetime.utcnow()

        if data.get("last_dig"):
            last = datetime.datetime.fromisoformat(data["last_dig"])
            diff = now - last
            if diff.total_seconds() < 2700:   # 45 min
                remaining = 2700 - diff.total_seconds()
                mins = int(remaining // 60)
                secs = int(remaining % 60)
                return await ctx.send(view=_cv2(
                    f"### ⛏️ Shovel Worn Out!\n\n> Dig again in **{mins}m {secs}s**.",
                    footer=self._footer(ctx)
                ))

        digs = [
            ("💎 Diamond",     2000, 5000, 2),
            ("🏺 Ancient Relic", 800, 2000, 5),
            ("🥇 Gold Nugget",  500,  1200, 8),
            ("🪙 Coin Stash",   200,  600,  15),
            ("🦴 Old Bones",    50,   150,  20),
            ("🪱 Worms",        10,   40,   25),
            ("🪨 Just Rocks",   0,    0,    25),
        ]
        names, min_vals, max_vals, weights = zip(*digs)
        idx = random.choices(range(len(digs)), weights=list(weights), k=1)[0]
        name, min_v, max_v, _ = digs[idx]
        earned = random.randint(min_v, max_v) if max_v > 0 else 0

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET last_dig = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        if earned > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, earned)
            await add_xp(ctx.author.id, ctx.guild.id, 15)
            result = (
                f"### ⛏️ You Found Something!\n\n"
                f"> **{name}**\n"
                f"> {CURRENCY_EMOJI} **Worth:** `{earned:,}` {CURRENCY}\n"
                f"> ⭐ **+15 XP**"
            )
        else:
            result = f"### ⛏️ Dug Up Nothing\n\n> You found **{name}** — try a different spot!"

        await ctx.send(view=_cv2(result, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    # ─── NUMBER GUESS ─────────────────────────────────────────────────────── #

    @commands.command(name="numberguess", aliases=["ng", "guess"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def numberguess(self, ctx, bet: int, guess: int):
        """Guess a number 1–10. Correct = 9x payout!
        Usage: guess <bet> <1-10>"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data["wallet"] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))
        if not 1 <= guess <= 10:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Guess must be between **1 and 10**.", footer=self._footer(ctx)))

        answer = random.randint(1, 10)
        if guess == answer:
            payout = bet * 9
            profit = payout - bet
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result = (
                f"### 🎯 CORRECT! You guessed it!\n\n"
                f"> 🔢 **Your guess:** `{guess}` <:Lovebite_Tick:1575858735887159316>\n"
                f"> 🎲 **Answer:** `{answer}`\n"
                f"> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY} (9x)"
            )
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result = (
                f"### <:crossout:1575858163004088370> Wrong!\n\n"
                f"> 🔢 **Your guess:** `{guess}`\n"
                f"> 🎲 **Answer was:** `{answer}`\n"
                f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
            )

        await ctx.send(view=_cv2(result, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    # ─── DOUBLE DOWN ──────────────────────────────────────────────────────── #

    @commands.command(name="doubledown", aliases=["dd", "double"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def doubledown(self, ctx, bet: int):
        """Double or nothing — instant 50/50. Win = 2x, Lose = 0."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data["wallet"] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        game_id = str(uuid.uuid4())[:8]
        dd_view = discord.ui.LayoutView(timeout=15)
        container = discord.ui.Container(accent_color=0xe74c3c)
        container.add_item(discord.ui.TextDisplay(
            f"### ⚡ Double Down!\n\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> 🎯 **Win:** `{bet * 2:,}` {CURRENCY}\n"
            f"> <:crossout:1575858163004088370> **Lose:** `-{bet:,}` {CURRENCY}\n\n"
            f"> Pure 50/50 — no skill, no tricks. You in?"
        ))
        container.add_item(discord.ui.ActionRow(
            discord.ui.Button(label="⚡ DOUBLE DOWN", style=discord.ButtonStyle.danger, custom_id=f"dd_{game_id}_go"),
            discord.ui.Button(label="🏃 Run Away",   style=discord.ButtonStyle.secondary, custom_id=f"dd_{game_id}_flee"),
        ))
        container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
        dd_view.add_item(container)
        msg = await ctx.send(view=dd_view)

        try:
            def check(i):
                return (
                    i.user.id == ctx.author.id and i.message.id == msg.id
                    and i.data.get("custom_id") in [f"dd_{game_id}_go", f"dd_{game_id}_flee"]
                )
            interaction = await self.bot.wait_for("interaction", timeout=15, check=check)
            await interaction.response.defer()

            if interaction.data["custom_id"] == f"dd_{game_id}_flee":
                return await msg.edit(view=_cv2("### 🏃 Fled!\n\n> Smart move. No money lost.", footer=self._footer(ctx)))

            won = random.random() < 0.5
            if won:
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                await msg.edit(view=_cv2(
                    f"### ⚡ DOUBLED!\n\n"
                    f"> <:Lovebite_Tick:1575858735887159316> You won the gamble!\n"
                    f"> {CURRENCY_EMOJI} **Won:** `{bet * 2:,}` {CURRENCY}",
                    footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
                ))
            else:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                await msg.edit(view=_cv2(
                    f"### ⚡ BUSTED!\n\n"
                    f"> <:crossout:1575858163004088370> You lost it all.\n"
                    f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}",
                    footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
                ))

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Too Slow!\n\n> You hesitated and the moment passed. No money taken.", footer=self._footer(ctx)))

    # ─── GAMBLE (QUICK BET) ───────────────────────────────────────────────── #

    @commands.command(name="gamble", aliases=["bet"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def gamble(self, ctx, bet: int):
        """Gamble your bet on a random multiplier — could go 0x to 4x!"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data["wallet"] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        outcomes = [
            ("💀 Bankrupt!",  0.0,  8),
            ("<:crossout:1575858163004088370> Lost",        0.5, 20),
            ("🔄 Push",        1.0, 22),
            ("<:Lovebite_Tick:1575858735887159316> Won",         1.5, 22),
            ("💰 Big Win!",    2.0, 18),
            ("🔥 Huge Win!",   3.0, 7),
            ("👑 JACKPOT!",    4.0, 3),
        ]
        labels, mults, weights = zip(*outcomes)
        idx  = random.choices(range(len(outcomes)), weights=list(weights), k=1)[0]
        label, mult, _ = outcomes[idx]
        payout = int(bet * mult)
        profit = payout - bet

        if profit > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result = f"### {label}\n\n> 📈 **Multiplier:** `{mult}x`\n> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
        elif profit < 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, False)
            result = f"### {label}\n\n> 📉 **Multiplier:** `{mult}x`\n> {CURRENCY_EMOJI} **Lost:** `{abs(profit):,}` {CURRENCY}"
        else:
            result = f"### {label}\n\n> 🔄 **Multiplier:** `{mult}x`\n> Bet returned — `{payout:,}` {CURRENCY}"

        await ctx.send(view=_cv2(
            result + f"\n\n> 💰 **Bet:** `{bet:,}` {CURRENCY}",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

        # ─── WEEKLY ──────────────────────────────────────────────────────────── #

    @commands.command(name="weekly")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def weekly(self, ctx):
        """Claim your weekly reward — 7-day cooldown, bigger than daily!"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        now  = datetime.datetime.utcnow()

        if data.get('last_weekly'):
            last = datetime.datetime.fromisoformat(data['last_weekly'])
            diff = now - last
            if diff.total_seconds() < 604800:
                remaining = 604800 - diff.total_seconds()
                days    = int(remaining // 86400)
                hours   = int((remaining % 86400) // 3600)
                minutes = int((remaining % 3600) // 60)
                return await ctx.send(view=_cv2(
                    f"### ⏰ Weekly Already Claimed\n\n"
                    f"> Come back in **{days}d {hours}h {minutes}m** to claim again.",
                    footer=self._footer(ctx)
                ))

        base   = random.randint(3000, 8000)
        bonus  = data['level'] * 100
        reward = base + bonus

        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute("ALTER TABLE economy ADD COLUMN last_weekly TEXT DEFAULT NULL")
            except: pass
            await db.execute(
                "UPDATE economy SET last_weekly = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        await update_wallet(ctx.author.id, ctx.guild.id, reward)
        await add_xp(ctx.author.id, ctx.guild.id, 200)

        await ctx.send(view=_cv2(
            f"### 🎁 Weekly Reward Claimed!\n\n"
            f"> {CURRENCY_EMOJI} **Base Reward:** `{base:,}` {CURRENCY}\n"
            f"> ⭐ **Level Bonus** (Lv.{data['level']}): `+{bonus:,}` {CURRENCY}\n"
            f"> 💎 **Total:** `{reward:,}` {CURRENCY}\n"
            f"> ✨ **XP Gained:** `+200`\n\n"
            f"> 📅 **Next Claim:** In 7 days",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── BANK INTEREST ────────────────────────────────────────────────────── #

    @commands.command(name="bankinterest", aliases=["interest", "collectinterest"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def bankinterest(self, ctx):
        """Collect your 2% daily bank interest."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        now  = datetime.datetime.utcnow()

        if data['bank'] <= 0:
            return await ctx.send(view=_cv2(
                "### 🏦 No Savings\n\n"
                "> You need money in your bank to earn interest.\n"
                "> Use `bank deposit <amount>` to start saving!",
                footer=self._footer(ctx)
            ))

        if data.get('last_bank_interest'):
            last = datetime.datetime.fromisoformat(data['last_bank_interest'])
            diff = now - last
            if diff.total_seconds() < 86400:
                remaining = 86400 - diff.total_seconds()
                hours   = int(remaining // 3600)
                minutes = int((remaining % 3600) // 60)
                return await ctx.send(view=_cv2(
                    f"### ⏰ Interest Already Collected\n\n"
                    f"> Come back in **{hours}h {minutes}m** to collect again.",
                    footer=self._footer(ctx)
                ))

        interest = max(1, int(data['bank'] * 0.02))

        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute("ALTER TABLE economy ADD COLUMN last_bank_interest TEXT DEFAULT NULL")
            except: pass
            await db.execute(
                "UPDATE economy SET last_bank_interest = ? WHERE user_id = ? AND guild_id = ?",
                (now.isoformat(), ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        await update_wallet(ctx.author.id, ctx.guild.id, interest)

        await ctx.send(view=_cv2(
            f"### 🏦 Interest Collected!\n\n"
            f"> 💰 **Bank Balance:** `{data['bank']:,}` {CURRENCY}\n"
            f"> 📈 **Rate:** `2% daily`\n"
            f"> {CURRENCY_EMOJI} **Earned:** `{interest:,}` {CURRENCY} → wallet\n\n"
            f"> 📅 **Next Collection:** In 24 hours\n"
            f"> *Keep money in bank to earn more!*",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── SELL ANIMAL ─────────────────────────────────────────────────────── #

    @commands.command(name="sell")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def sell_animal(self, ctx, animal_index: int):
        """Sell an animal from your inventory. Use inventory to see your list."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT animal_id, animal_name, emoji, rarity FROM animals WHERE user_id = ? AND guild_id = ?",
                (ctx.author.id, ctx.guild.id)
            ) as cursor:
                animals = await cursor.fetchall()

        if not animals:
            return await ctx.send(view=_cv2(
                "### 📦 Empty Inventory\n\n> You have no animals to sell. Use `shop` to buy some!",
                footer=self._footer(ctx)
            ))
        if animal_index < 1 or animal_index > len(animals):
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Invalid Index\n\n"
                f"> You have **{len(animals)}** animal(s). Use 1–{len(animals)}.\n"
                f"> Check your inventory with `inventory`.",
                footer=self._footer(ctx)
            ))

        animal_id, name, emoji, rarity = animals[animal_index - 1]
        sell_prices = {
            "legendary": random.randint(3000, 5000),
            "rare":      random.randint(700,  1400),
            "uncommon":  random.randint(150,  400),
            "common":    random.randint(40,   120),
        }
        price = sell_prices.get(rarity, 50)
        rarity_emoji = {"legendary": "🟣", "rare": "🔵", "uncommon": "🟢", "common": "⚪"}

        game_id = str(uuid.uuid4())[:8]
        confirm_view = discord.ui.LayoutView(timeout=20)
        container = discord.ui.Container(
            discord.ui.TextDisplay(
                f"### 🛍️ Sell Animal?\n\n"
                f"> {emoji} **{name}** ({rarity_emoji.get(rarity,'⚪')} {rarity.title()})\n"
                f"> 💵 **Sell Price:** `{price:,}` {CURRENCY}\n\n"
                f"> Confirm to sell this animal?"
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="<:Lovebite_Tick:1575858735887159316> Sell", style=discord.ButtonStyle.success, custom_id=f"sell_yes_{game_id}"),
                discord.ui.Button(label="<:crossout:1575858163004088370> Keep", style=discord.ButtonStyle.danger,   custom_id=f"sell_no_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        confirm_view.add_item(container)
        msg = await ctx.send(view=confirm_view)

        try:
            def check(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"sell_yes_{game_id}", f"sell_no_{game_id}"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=20, check=check)

            if interaction.data["custom_id"] == f"sell_no_{game_id}":
                return await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Sale Cancelled\n\n> Kept {emoji} **{name}**.",
                    footer=self._footer(ctx)
                ))

            await interaction.response.defer()
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("DELETE FROM animals WHERE animal_id = ?", (animal_id,))
                await db.commit()
            await update_wallet(ctx.author.id, ctx.guild.id, price)

            await msg.edit(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Animal Sold!\n\n"
                f"> {emoji} **{name}** ({rarity.title()}) sold!\n"
                f"> {CURRENCY_EMOJI} **Received:** `{price:,}` {CURRENCY}",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Timed Out\n\n> Sale cancelled.", footer=self._footer(ctx)))

        # ─── ANIMAL SHOP & INVENTORY ─────────────────────────────────────── #

    @commands.command(name="shop")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def shop(self, ctx):
        """View daily animal shop and buy animals."""
        now = datetime.datetime.utcnow()
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT animals, last_reset FROM animal_shop WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()
        
        # Reset shop daily
        if row is None or datetime.datetime.fromisoformat(row[1]).date() != now.date():
            rarity_weights = {"common": 50, "uncommon": 30, "rare": 15, "legendary": 5}
            selected = []
            for _ in range(5):
                rarity = random.choices(list(rarity_weights.keys()), weights=list(rarity_weights.values()))[0]
                animal = random.choice(ANIMALS[rarity])
                selected.append({"name": animal["name"], "emoji": animal["emoji"], "price": animal["price"], "rarity": rarity})
            
            import json
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute("""
                    INSERT INTO animal_shop (guild_id, animals, last_reset)
                    VALUES (?, ?, ?)
                    ON CONFLICT(guild_id) DO UPDATE SET animals = ?, last_reset = ?
                """, (ctx.guild.id, json.dumps(selected), now.isoformat(), json.dumps(selected), now.isoformat()))
                await db.commit()
            shop_animals = selected
        else:
            import json
            shop_animals = json.loads(row[0])
        
        shop_text = ""
        for i, animal in enumerate(shop_animals, 1):
            rarity_emoji = {"common": "⚪", "uncommon": "🟢", "rare": "🔵", "legendary": "🟣"}
            shop_text += f"> {i}. {animal['emoji']} **{animal['name']}** ({rarity_emoji[animal['rarity']]}) — `{animal['price']:,}` {CURRENCY}\n"
        
        await ctx.send(view=_cv2(
            f"### 🛍️ Animal Shop\n"
            f"-# Daily Rotation\n\n"
            f"{shop_text}\n"
            f"> Use `buy <number>` to purchase an animal!",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @commands.command(name="buy")
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def buy(self, ctx, animal_num: int):
        """Buy an animal from the shop."""
        import json
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT animals FROM animal_shop WHERE guild_id = ?",
                (ctx.guild.id,)
            ) as cursor:
                row = await cursor.fetchone()
        
        if not row or animal_num < 1 or animal_num > 5:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Invalid animal number (1-5)."))
        
        shop_animals = json.loads(row[0])
        animal = shop_animals[animal_num - 1]
        data = await get_user(ctx.author.id, ctx.guild.id)
        
        if data['wallet'] < animal['price']:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> **Price:** `{animal['price']:,}` {CURRENCY}\n"
                f"> **Wallet:** `{data['wallet']:,}` {CURRENCY}"
            ))
        
        await update_wallet(ctx.author.id, ctx.guild.id, -animal['price'])
        
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                INSERT INTO animals (user_id, guild_id, animal_name, rarity, emoji, caught_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (ctx.author.id, ctx.guild.id, animal['name'], animal['rarity'], animal['emoji'], datetime.datetime.utcnow().isoformat()))
            await db.commit()
        
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Animal Purchased!\n"
            f"-# AxioN Economy\n\n"
            f"> {animal['emoji']} **{animal['name']}** ({animal['rarity']})\n"
            f"> 💰 **Cost:** `{animal['price']:,}` {CURRENCY}\n\n"
            f"> Added to your inventory!",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @commands.command(name="inventory", aliases=["inv", "animals"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def inventory(self, ctx, member: discord.Member = None):
        """View your animal inventory."""
        target = member or ctx.author
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT animal_name, emoji, rarity FROM animals WHERE user_id = ? AND guild_id = ?",
                (target.id, ctx.guild.id)
            ) as cursor:
                animals = await cursor.fetchall()
        
        if not animals:
            return await ctx.send(view=_cv2(
                f"### 📦 Empty Inventory\n\n> {target.display_name} has no animals yet."
            ))
        
        # Group by rarity
        by_rarity = {"legendary": [], "rare": [], "uncommon": [], "common": []}
        for name, emoji, rarity in animals:
            by_rarity[rarity].append(f"{emoji} {name}")
        
        inv_text = ""
        rarity_order = ["legendary", "rare", "uncommon", "common"]
        rarity_emoji = {"legendary": "🟣", "rare": "🔵", "uncommon": "🟢", "common": "⚪"}
        
        for rarity in rarity_order:
            if by_rarity[rarity]:
                inv_text += f"> **{rarity_emoji[rarity]} {rarity.title()}:** " + ", ".join(by_rarity[rarity]) + "\n"
        
        await ctx.send(view=_cv2(
            f"### 📦 Inventory — {target.display_name}\n"
            f"-# {len(animals)} animals\n\n"
            f"{inv_text}",
            footer=self._footer(ctx),
            thumbnail_url=target.display_avatar.url
        ))

    @commands.command(name="animaltrade")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def animaltrade(self, ctx, member: discord.Member, animal_index: int, payment: int):
        """Trade an animal with another user for money."""
        if member.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't trade with yourself!"))
        if member.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't trade with a bot!"))
        
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT animal_id, animal_name, emoji FROM animals WHERE user_id = ? AND guild_id = ?",
                (ctx.author.id, ctx.guild.id)
            ) as cursor:
                sender_animals = await cursor.fetchall()
        
        if animal_index < 1 or animal_index > len(sender_animals):
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Invalid animal index."))
        
        animal_id, animal_name, emoji = sender_animals[animal_index - 1]
        receiver = await get_user(member.id, ctx.guild.id)
        
        if receiver['wallet'] < payment:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> {member.display_name} only has `{receiver['wallet']:,}` {CURRENCY}."
            ))
        
        trade_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### 🤝 Animal Trade\n"
                    f"-# AxioN Economy\n\n"
                    f"> 📤 **From:** {ctx.author.mention}\n"
                    f"> 📥 **To:** {member.mention}\n"
                    f"> {emoji} **Animal:** {animal_name}\n"
                    f"> {CURRENCY_EMOJI} **Payment:** `{payment:,}` {CURRENCY}\n\n"
                    f"> {member.mention}, do you accept this trade?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=member.display_avatar.url),
                    description="Trade Target"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id="trade_accept"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id="trade_decline"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        trade_view.add_item(container)
        msg = await ctx.send(view=trade_view)
        
        try:
            def check(interaction):
                return (
                    interaction.user.id == member.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in ["trade_accept", "trade_decline"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
            
            if interaction.data["custom_id"] == "trade_accept":
                receiver = await get_user(member.id, ctx.guild.id)
                if receiver['wallet'] < payment:
                    await interaction.response.send_message(
                        view=_cv2("### <:crossout:1575858163004088370> Trade Failed\n\n> Insufficient funds."),
                        ephemeral=True
                    )
                    return
                
                await update_wallet(member.id, ctx.guild.id, payment)
                await update_wallet(ctx.author.id, ctx.guild.id, -payment)
                
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE animals SET user_id = ? WHERE animal_id = ?",
                        (member.id, animal_id)
                    )
                    await db.commit()
                
                await interaction.response.edit_message(
                    view=_cv2(
                        f"### <:Lovebite_Tick:1575858735887159316> Trade Complete!\n\n"
                        f"> {emoji} **{animal_name}** traded to {member.mention}\n"
                        f"> {CURRENCY_EMOJI} `{payment:,}` {CURRENCY} paid to {ctx.author.mention}",
                        footer=self._footer(ctx)
                    )
                )
            else:
                await interaction.response.edit_message(
                    view=_cv2(
                        f"### <:crossout:1575858163004088370> Trade Declined\n\n"
                        f"> {member.display_name} declined the trade.",
                        footer=self._footer(ctx)
                    )
                )
        
        except asyncio.TimeoutError:
            await ctx.send(view=_cv2("### ⏰ Trade Expired\n\n> The trade request timed out."))

    # ─── TICKERS COMMAND ─────────────────────────────────────────────── #

    @commands.command(name="tickers", aliases=["stocks"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def tickers(self, ctx):
        """View current stock market tickers."""
        prices_text = ""
        for ticker, info in self.STOCKS.items():
            change = random.uniform(-info['volatility'], info['volatility'])
            price = int(info['base'] * (1 + change))
            percent_change = round(change * 100, 2)
            trend = "📈" if change > 0 else "📉"
            prices_text += f"> {trend} **{ticker}** — `{price:,}` {CURRENCY} ({percent_change:+.2f}%)\n"
        
        await ctx.send(view=_cv2(
            f"### 📊 Stock Market Tickers\n"
            f"-# Real-time prices\n\n"
            f"{prices_text}",
            footer=self._footer(ctx)
        ))

    # ─── JOBS SYSTEM ─────────────────────────────────────────────────── #
    # Jobs system with hourly rotating jobs is defined earlier in the file (line ~440)
    # with proper error handling and database integration



    # ─── BLACKJACK COMMAND ─────────────────────────────────────────────── #
    # See blackjack_game command above for image-based implementation

    # ─── OWNER COMMANDS ─────────────────────────────────────────────────── #

    @commands.command(name="ecogive")
    async def ecogive(self, ctx, member: discord.Member, amount: int):
        """Give ZDollars to a user (Owner only)."""
        if ctx.author.id not in OWNERS:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> This command is only available to bot owners."))
        
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))

        await get_user(member.id, ctx.guild.id)
        await update_wallet(member.id, ctx.guild.id, amount)

        await ctx.send(view=_cv2(
            f"### {CURRENCY_EMOJI} ZDollars Given\n"
            f"-# Owner Command\n\n"
            f"> 📥 **To:** {member.mention}\n"
            f"> 💵 **Amount:** `{amount:,}` {CURRENCY}\n\n"
            f"> Successfully added `{amount:,}` {CURRENCY} to {member.display_name}'s wallet.",
            footer=self._footer(ctx),
            thumbnail_url=member.display_avatar.url
        ))

    @commands.command(name="ecorevoke")
    async def ecorevoke(self, ctx, member: discord.Member, amount: int):
        """Revoke ZDollars from a user (Owner only)."""
        if ctx.author.id not in OWNERS:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> This command is only available to bot owners."))
        
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0."))

        data = await get_user(member.id, ctx.guild.id)
        if data['wallet'] < amount:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> {member.display_name} only has `{data['wallet']:,}` {CURRENCY} in their wallet."
            ))

        await update_wallet(member.id, ctx.guild.id, -amount)

        await ctx.send(view=_cv2(
            f"### {CURRENCY_EMOJI} ZDollars Revoked\n"
            f"-# Owner Command\n\n"
            f"> 📤 **From:** {member.mention}\n"
            f"> 💵 **Amount:** `{amount:,}` {CURRENCY}\n\n"
            f"> Successfully removed `{amount:,}` {CURRENCY} from {member.display_name}'s wallet.",
            footer=self._footer(ctx),
            thumbnail_url=member.display_avatar.url
        ))

    # ─── V2 COMPONENTS MINIGAMES (Crash, Highlow, Roulette, Moles, Towers, Pump) ─── #

    @commands.command(name="highlow", aliases=["hl"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def highlow(self, ctx, bet: int):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            if bet <= 0 or data['wallet'] < bet:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Insufficient funds or invalid bet."))

            base_num = random.randint(1, 100)
            game_over = [False]

            def build_view():
                view = discord.ui.LayoutView(timeout=60)
                container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"### 📉 HIGH / LOW\n\n"
                        f"> 🎯 **Current Number:** `{base_num}`\n"
                        f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                        f"> **Potential:** `{int(bet * 1.5):,}` {CURRENCY}\n\n"
                        f"> Will the next number be **Higher** or **Lower**?"
                    ),
                    discord.ui.Separator(),
                )
                
                if not game_over[0]:
                    row = discord.ui.ActionRow(
                        discord.ui.Button(label="📈 Higher", custom_id="high", style=discord.ButtonStyle.success),
                        discord.ui.Button(label="📉 Lower", custom_id="low", style=discord.ButtonStyle.danger)
                    )
                    container.add_item(row)
                
                container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
                view.add_item(container)
                return view

            msg = await ctx.send(view=build_view())

            def check(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in ["high", "low"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            
            try:
                await interaction.response.defer()
            except:
                pass
            
            game_over[0] = True
            next_num = random.randint(1, 100)
            while next_num == base_num: next_num = random.randint(1, 100)

            won = False
            if interaction.data["custom_id"] == "high" and next_num > base_num: won = True
            elif interaction.data["custom_id"] == "low" and next_num < base_num: won = True

            try:
                if won:
                    profit = int(bet * 1.5)
                    await update_wallet(ctx.author.id, ctx.guild.id, profit)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                    result_text = f"### 🎉 CORRECT!\n\n> `{base_num}` → `{next_num}`\n> **Won:** `{profit:,}` {CURRENCY}"
                else:
                    await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                    result_text = f"### 😞 WRONG!\n\n> `{base_num}` → `{next_num}`\n> **Lost:** `{bet:,}` {CURRENCY}"
                
                await msg.edit(view=build_view())
                await ctx.send(view=_cv2(result_text, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
            except Exception as e:
                await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Database Error\n\n> {str(e)[:100]}"))
                
        except asyncio.TimeoutError:
            game_over[0] = True
            try:
                await msg.edit(view=build_view())
            except:
                pass
            await ctx.send(view=_cv2("### ⏰ Timeout\n\n> You didn't choose in time.", footer=self._footer(ctx)))
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    @commands.command(name="crash")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def crash(self, ctx, bet: int):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            if bet <= 0 or data['wallet'] < bet:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Insufficient funds or invalid bet."))

            multiplier = [1.00]
            crash_point = round(random.uniform(1.0, 3.0) if random.random() < 0.8 else random.uniform(3.0, 12.0), 2)
            cashed = [False]
            game_over = [False]

            def build_crash():
                view = discord.ui.LayoutView(timeout=60)
                container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"### 🚀 CRASH GAME\n\n"
                        f"> 📈 **Multiplier:** `{multiplier[0]:.2f}x`\n"
                        f"> 💰 **Potential Win:** `{int(bet * multiplier[0]):,}` {CURRENCY}\n"
                        f"> 🎯 **Bet:** `{bet:,}` {CURRENCY}"
                    ),
                    discord.ui.Separator(),
                )
                
                if not game_over[0]:
                    row = discord.ui.ActionRow(
                        discord.ui.Button(label=f"💰 Cash Out ({multiplier[0]:.2f}x)", custom_id="cashout", style=discord.ButtonStyle.success)
                    )
                    container.add_item(row)
                
                container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
                view.add_item(container)
                return view

            msg = await ctx.send(view=build_crash())

            async def crash_loop():
                while not cashed[0] and not game_over[0]:
                    await asyncio.sleep(0.6)
                    multiplier[0] = round(multiplier[0] + random.uniform(0.08, 0.25), 2)
                    
                    if multiplier[0] >= crash_point:
                        game_over[0] = True
                        try:
                            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                        except Exception as e:
                            print(f"Crash DB Error: {e}")
                        try:
                            await msg.edit(view=build_crash())
                        except:
                            pass
                        await ctx.send(view=_cv2(f"### 💥 CRASHED AT {crash_point}x\n\n> You didn't cash out in time!\n> **Lost:** `{bet:,}` {CURRENCY}", footer=self._footer(ctx)))
                        return
                    
                    try:
                        await msg.edit(view=build_crash())
                    except:
                        pass

            async def wait_cashout():
                try:
                    def check(interaction):
                        return (
                            interaction.user.id == ctx.author.id
                            and interaction.message.id == msg.id
                            and interaction.data.get("custom_id") == "cashout"
                        )
                    
                    interaction = await self.bot.wait_for("interaction", timeout=300, check=check)
                    try:
                        await interaction.response.defer()
                    except:
                        pass
                        
                    if not game_over[0]:
                        cashed[0] = True
                        try:
                            profit = int(bet * multiplier[0]) - bet
                            await update_wallet(ctx.author.id, ctx.guild.id, profit)
                            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                        except Exception as e:
                            print(f"Crash Cashout DB Error: {e}")
                            return
                        try:
                            await msg.edit(view=build_crash())
                        except:
                            pass
                        await ctx.send(view=_cv2(f"### 💰 CASHED OUT\n\n> **Multiplier:** `{multiplier[0]:.2f}x`\n> **Won:** `{int(bet * multiplier[0]):,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                except asyncio.TimeoutError:
                    pass
                except Exception as e:
                    print(f"Crash Wait Error: {e}")

            await asyncio.gather(crash_loop(), wait_cashout())
            if not game_over[0] and not cashed[0]:
                game_over[0] = True
                try:
                    await msg.edit(view=build_crash())
                except:
                    pass
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    @commands.command(name="roulette", aliases=["rl"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def roulette(self, ctx, bet: int, choice: str = None):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            if bet <= 0 or data['wallet'] < bet:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Invalid bet or insufficient funds."))

            choice_map = {"r": "red", "b": "black", "g": "green"}
            choice = choice_map.get(choice.lower() if choice else "", choice.lower() if choice else "")
            
            selected = [choice]
            game_over = [False]

            def build_view():
                view = discord.ui.LayoutView(timeout=30)
                container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"### 🎰 ROULETTE\n\n"
                        f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                        f"> 📈 **Payouts:** Red/Black: 2x | Green: 14x\n\n"
                        f"> Select a color or spin!"
                    ),
                    discord.ui.Separator(),
                )
                
                if not game_over[0]:
                    row = discord.ui.ActionRow(
                        discord.ui.Button(label="🟥 Red (2x)", custom_id="red", style=discord.ButtonStyle.danger),
                        discord.ui.Button(label="⬛ Black (2x)", custom_id="black", style=discord.ButtonStyle.secondary),
                        discord.ui.Button(label="🟩 Green (14x)", custom_id="green", style=discord.ButtonStyle.success),
                    )
                    container.add_item(row)
                
                container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
                view.add_item(container)
                return view

            msg = await ctx.send(view=build_view())

            def check(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in ["red", "black", "green"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            
            try:
                await interaction.response.defer()
            except:
                pass
            
            selected[0] = interaction.data["custom_id"]
            game_over[0] = True
            
            result_num = random.randint(0, 14)
            winner = "green" if result_num == 0 else ("red" if 1 <= result_num <= 7 else "black")
            emoji = {"green": "🟩", "red": "🟥", "black": "⬛"}[winner]

            try:
                if selected[0] == winner:
                    mult = 14 if winner == "green" else 2
                    profit = (bet * mult) - bet
                    await update_wallet(ctx.author.id, ctx.guild.id, profit)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                    result_text = f"### 🎉 WINNER!\n\n> {emoji} **{winner.upper()}**\n> **Won:** `{bet * mult:,}` {CURRENCY}"
                else:
                    await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                    result_text = f"### 😞 LOST\n\n> {emoji} **{winner.upper()}**\n> **Lost:** `{bet:,}` {CURRENCY}"
            except Exception as e:
                print(f"Roulette DB Error: {e}")
                result_text = f"### <:crossout:1575858163004088370> Database Error\n\n> {str(e)[:80]}"
            
            try:
                await msg.edit(view=build_view())
            except:
                pass
            await ctx.send(view=_cv2(result_text, footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
        except asyncio.TimeoutError:
            game_over[0] = True
            try:
                await msg.edit(view=build_view())
            except:
                pass
            await ctx.send(view=_cv2("### ⏰ Timeout\n\n> You didn't choose in time.", footer=self._footer(ctx)))
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    @commands.command(name="towers", aliases=["tower"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def towers(self, ctx, bet: int):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            if bet <= 0 or data['wallet'] < bet:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Invalid bet or funds."))

            level = [0]
            multipliers = [1.2, 1.9, 3.2, 5.5, 9.0]
            game_over = [False]

            def build_tower():
                view = discord.ui.LayoutView(timeout=60)
                container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"### 🏰 TOWERS\n\n"
                        f"> 📍 **Level:** `{level[0] + 1}/5`\n"
                        f"> 📈 **Multiplier:** `{multipliers[level[0]]}x`\n"
                        f"> 💰 **Potential:** `{int(bet * multipliers[level[0]]):,}` {CURRENCY}\n\n"
                        f"> Choose a door (0, 1, or 2 has bomb)"
                    ),
                    discord.ui.Separator(),
                )
                
                if not game_over[0]:
                    row = discord.ui.ActionRow(
                        discord.ui.Button(label="Door 0", custom_id="t_0", style=discord.ButtonStyle.secondary),
                        discord.ui.Button(label="Door 1", custom_id="t_1", style=discord.ButtonStyle.secondary),
                        discord.ui.Button(label="Door 2", custom_id="t_2", style=discord.ButtonStyle.secondary),
                    )
                    container.add_item(row)
                    
                    if level[0] > 0:
                        cashout_row = discord.ui.ActionRow(
                            discord.ui.Button(label=f"💰 Cash Out ({multipliers[level[0]-1]}x)", custom_id="cashout", style=discord.ButtonStyle.success)
                        )
                        container.add_item(cashout_row)
                
                container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
                view.add_item(container)
                return view

            msg = await ctx.send(view=build_tower())

            while level[0] < len(multipliers):
                try:
                    def check(interaction):
                        return (
                            interaction.user.id == ctx.author.id
                            and interaction.message.id == msg.id
                            and interaction.data.get("custom_id", "").startswith(("t_", "cashout"))
                        )

                    interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
                    
                    try:
                        await interaction.response.defer()
                    except:
                        pass
                    
                    cid = interaction.data["custom_id"]

                    if cid == "cashout":
                        game_over[0] = True
                        m = multipliers[level[0]-1] if level[0] > 0 else 1.0
                        try:
                            profit = int(bet * m) - bet
                            await update_wallet(ctx.author.id, ctx.guild.id, profit)
                            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                        except Exception as e:
                            print(f"Towers Cashout DB Error: {e}")
                        try:
                            await msg.edit(view=build_tower())
                        except:
                            pass
                        await ctx.send(view=_cv2(f"### 💰 Cashed Out!\n\n> **Level:** `{level[0]}`\n> **Won:** `{int(bet * m):,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                        break
                    else:
                        choice = int(cid.split("_")[1])
                        bomb_pos = random.randint(0, 2)
                        
                        if choice == bomb_pos:
                            game_over[0] = True
                            try:
                                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                            except Exception as e:
                                print(f"Towers Bomb DB Error: {e}")
                            try:
                                await msg.edit(view=build_tower())
                            except:
                                pass
                            await ctx.send(view=_cv2(f"### 💥 BOMB!\n\n> Hit bomb at level `{level[0] + 1}`!\n> **Lost:** `{bet:,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                            break
                        else:
                            level[0] += 1
                            if level[0] == 5:
                                game_over[0] = True
                                try:
                                    profit = int(bet * multipliers[-1]) - bet
                                    await update_wallet(ctx.author.id, ctx.guild.id, profit)
                                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                                except Exception as e:
                                    print(f"Towers Win DB Error: {e}")
                                try:
                                    await msg.edit(view=build_tower())
                                except:
                                    pass
                                await ctx.send(view=_cv2(f"### 🏆 Tower Cleared!\n\n> Reached the top!\n> **Won:** `{int(bet * multipliers[-1]):,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                                break
                            else:
                                try:
                                    await msg.edit(view=build_tower())
                                except:
                                    pass

                except asyncio.TimeoutError:
                    game_over[0] = True
                    try:
                        await msg.edit(view=build_tower())
                    except:
                        pass
                    await ctx.send(view=_cv2("### ⏰ Game Timed Out\n\n> You lost due to inactivity.", footer=self._footer(ctx)))
                    break
                except Exception as e:
                    print(f"Towers Loop Error: {e}")
                    break
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    @commands.command(name="pump")
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def pump(self, ctx, bet: int):
        try:
            data = await get_user(ctx.author.id, ctx.guild.id)
            if bet <= 0 or data['wallet'] < bet:
                return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Invalid bet or funds."))

            mult = [1.0]
            pop_chance = [5]
            game_over = [False]

            def build_pump():
                view = discord.ui.LayoutView(timeout=60)
                container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"### 🎈 PUMP IT!\n\n"
                        f"> 📈 **Multiplier:** `{mult[0]:.2f}x`\n"
                        f"> <a:Warning3:1531646980735107122> **Risk:** `{pop_chance[0]}%`\n"
                        f"> 💰 **Potential:** `{int(bet * mult[0]):,}` {CURRENCY}\n\n"
                        f"> Keep pumping for higher multiplier!"
                    ),
                    discord.ui.Separator(),
                )
                
                if not game_over[0]:
                    row = discord.ui.ActionRow(
                        discord.ui.Button(label="🎈 Pump", custom_id="pump", style=discord.ButtonStyle.primary),
                        discord.ui.Button(label=f"💰 Cash Out ({mult[0]:.2f}x)", custom_id="cashout", style=discord.ButtonStyle.success)
                    )
                    container.add_item(row)
                
                container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
                view.add_item(container)
                return view

            msg = await ctx.send(view=build_pump())

            while not game_over[0]:
                try:
                    def check(interaction):
                        return (
                            interaction.user.id == ctx.author.id
                            and interaction.message.id == msg.id
                            and interaction.data.get("custom_id") in ["pump", "cashout"]
                        )

                    interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
                    
                    try:
                        await interaction.response.defer()
                    except:
                        pass
                    
                    cid = interaction.data["custom_id"]
                    
                    if cid == "cashout":
                        game_over[0] = True
                        try:
                            profit = int(bet * mult[0]) - bet
                            await update_wallet(ctx.author.id, ctx.guild.id, profit)
                            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
                        except Exception as e:
                            print(f"Pump Cashout DB Error: {e}")
                        try:
                            await msg.edit(view=build_pump())
                        except:
                            pass
                        await ctx.send(view=_cv2(f"### 💰 Cashed Out!\n\n> **Multiplier:** `{mult[0]:.2f}x`\n> **Won:** `{int(bet * mult[0]):,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                        break
                    
                    if random.randint(1, 100) <= pop_chance[0]:
                        game_over[0] = True
                        try:
                            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                        except Exception as e:
                            print(f"Pump Pop DB Error: {e}")
                        try:
                            await msg.edit(view=build_pump())
                        except:
                            pass
                        await ctx.send(view=_cv2(f"### 💥 POP!\n\n> Balloon popped at `{mult[0]:.2f}x`!\n> **Lost:** `{bet:,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))
                        break
                    
                    mult[0] = round(mult[0] + random.uniform(0.1, 0.5), 2)
                    pop_chance[0] += 6
                    try:
                        await msg.edit(view=build_pump())
                    except:
                        pass
                    
                except asyncio.TimeoutError:
                    game_over[0] = True
                    try:
                        await msg.edit(view=build_pump())
                    except:
                        pass
                    await ctx.send(view=_cv2("### ⏰ Game Timed Out\n\n> Game ended due to inactivity. Your bet has been returned.", footer=self._footer(ctx)))
                    break
                except Exception as e:
                    print(f"Pump Loop Error: {e}")
                    break
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> {str(e)[:100]}"))

    # ─── CASINO & GAMES INFO ───────────────────────────────────────────── #

    @commands.command(name="casino", aliases=["games"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def casino(self, ctx):
        """View all available casino games."""
        games_list = """
> 🪙 **coinflip** `<bet>` — Classic coin flip, win 2x your bet
> 🎲 **dice** `<bet> [1-6]` — Roll dice, win 5x if correct
> ✊ **rps** `<bet>` — Rock paper scissors (pick via buttons)
> 🎰 **slots** `<bet>` — Spin the slot machine
> 💥 **crash** `<bet>` — Catch before it crashes
> 🎯 **highlow** `<bet>` — Guess higher or lower
> 🎡 **roulette** `<bet>` — Spin the wheel
> 🏰 **towers** `<bet>` — Climb the tower
> 🎈 **pump** `<bet>` — Pump the balloon
> 💣 **mines** `<bet>` — Find the gems
> ⚫ **blackjack** `<bet>` — Play against dealer
> 🎭 **crime** — Attempt risky crimes
> 🎯 **plinko** `<bet> [low/medium/high]` — Drop the ball down the board
> 🎡 **wheel** `<bet>` — Spin the wheel of fortune
> 🃏 **scratch** `<bet>` — Scratch card — match 3 to win big
> 🐍 **snakeeyes** `<bet>` — Roll two dice, snake eyes pays 20x
> 🎱 **keno** `<bet> <n1> ... <n10>` — Pick numbers, match to win
> ⚔️ **war** `<bet>` — Draw vs dealer, ties go to War!
"""
        await ctx.send(view=_cv2(
            f"### 🎰 AxioN Casino\n"
            f"-# All Available Games\n\n"
            f"{games_list}\n"
            f"> Use `gamestats` to check your record\n"
            f"> Use `level` to check your experience",
            footer=self._footer(ctx)
        ))

    @commands.command(name="spin", aliases=["random_game", "randomgame"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def spin(self, ctx, bet: int):
        """Spin a random game - get a random multiplier bonus!"""
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        
        data = await get_user(ctx.author.id, ctx.guild.id)
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}."))
        
        games = [
            ("🪙 Heads", lambda: "heads"),
            ("🪙 Tails", lambda: "tails"),
            ("🎲 Roll 6", lambda: random.randint(1, 6)),
            ("🎲 Roll Odd", lambda: random.randint(1, 6)),
        ]
        
        game_name, game_func = random.choice(games)
        multiplier = round(random.uniform(1.5, 3.5), 2)
        
        # 50/50 chance to win
        won = random.random() > 0.5
        
        if won:
            profit = int(bet * multiplier)
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            await ctx.send(view=_cv2(
                f"### 🎉 Lucky Spin Won!\n\n"
                f"> 🎮 **Game:** {game_name}\n"
                f"> 📈 **Multiplier:** `{multiplier}x`\n"
                f"> {CURRENCY_EMOJI} **Won:** `{profit:,}` {CURRENCY}",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            await ctx.send(view=_cv2(
                f"### 😢 Lucky Spin Lost!\n\n"
                f"> 🎮 **Game:** {game_name}\n"
                f"> 📈 **Multiplier:** `{multiplier}x`\n"
                f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}",
                footer=self._footer(ctx),
                thumbnail_url=ctx.author.display_avatar.url
            ))

    @commands.command(name="daily_quest", aliases=["quest", "dq"])
    @commands.cooldown(1, 86400, commands.BucketType.user)
    async def daily_quest(self, ctx):
        """Complete a daily quest for bonus XP and money!"""
        quests = [
            ("🎮 Play 3 games", 50, 500),
            ("💰 Earn 1000 ZDollars", 50, 500),
            ("🏆 Reach new level", 100, 1000),
            ("🎲 Win a game", 30, 300),
            ("💎 Bank 500 ZDollars", 40, 400),
        ]
        
        quest_name, xp_reward, money_reward = random.choice(quests)
        
        try:
            await add_xp(ctx.author.id, ctx.guild.id, xp_reward)
            await update_wallet(ctx.author.id, ctx.guild.id, money_reward)
        except Exception as e:
            print(f"Daily Quest Error: {e}")
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> Failed to complete quest: {str(e)[:80]}"))
        
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Daily Quest Complete!\n"
            f"-# Objective: {quest_name}\n\n"
            f"> ⭐ **XP Reward:** `+{xp_reward}` XP\n"
            f"> {CURRENCY_EMOJI} **Money Reward:** `+{money_reward:,}` {CURRENCY}\n\n"
            f"> Come back tomorrow for another quest!",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @commands.command(name="rich", aliases=["richest", "top_earners"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def rich(self, ctx):
        """Show the richest players."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT user_id, wallet + bank as total FROM economy WHERE guild_id = ? ORDER BY total DESC LIMIT 10",
                (ctx.guild.id,)
            ) as cursor:
                rows = await cursor.fetchall()
        
        if not rows:
            return await ctx.send(view=_cv2("### 💰 No Data\n\n> No economy data found for this server."))
        
        medals = ["🥇", "🥈", "🥉"]
        text = ""
        for i, (user_id, total) in enumerate(rows):
            medal = medals[i] if i < 3 else f"`#{i+1}`"
            member = ctx.guild.get_member(user_id)
            name = member.display_name if member else f"User {user_id}"
            text += f"> {medal} **{name}** — `{total:,}` {CURRENCY}\n"
        
        await ctx.send(view=_cv2(
            f"### 💎 Richest in {ctx.guild.name}\n"
            f"-# Top 10 Players\n\n"
            f"{text}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.guild.icon.url if ctx.guild.icon else PLACEHOLDER
        ))

    # ─── PVP CHALLENGE COMMANDS ────────────────────────────────────────────── #

    @commands.command(name="challenge_rps", aliases=["crps"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_rps(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Rock Paper Scissors for money."""
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))

        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender = await get_user(opponent.id, ctx.guild.id)

        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))

        game_id = str(uuid.uuid4())[:8]

        # ── Step 1: Send challenge accept/decline ──────────────────────────
        def build_challenge_view():
            view = discord.ui.LayoutView(timeout=60)
            container = discord.ui.Container(
                discord.ui.Section(
                    discord.ui.TextDisplay(
                        f"### ✊✋✌️ RPS Challenge\n"
                        f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                        f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                        f"> {opponent.mention}, do you accept this challenge?"
                    ),
                    accessory=discord.ui.Thumbnail(
                        media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                        description="Challenger"
                    )
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(
                    discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"crps_{game_id}_accept"),
                    discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id=f"crps_{game_id}_decline"),
                ),
                discord.ui.TextDisplay(self._footer(ctx))
            )
            view.add_item(container)
            return view

        def build_pick_view(player: discord.Member, waiting_for: str):
            view = discord.ui.LayoutView(timeout=30)
            container = discord.ui.Container(accent_color=0x5865F2)
            container.add_item(discord.ui.TextDisplay(
                f"### ✊✋✌️ RPS Challenge\n"
                f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                f"> {player.mention}, pick your move!"
            ))
            container.add_item(discord.ui.ActionRow(
                discord.ui.Button(label="✊ Rock", style=discord.ButtonStyle.primary, custom_id=f"crps_{game_id}_{waiting_for}_rock"),
                discord.ui.Button(label="✋ Paper", style=discord.ButtonStyle.primary, custom_id=f"crps_{game_id}_{waiting_for}_paper"),
                discord.ui.Button(label="✌️ Scissors", style=discord.ButtonStyle.primary, custom_id=f"crps_{game_id}_{waiting_for}_scissors"),
            ))
            container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            view.add_item(container)
            return view

        msg = await ctx.send(view=build_challenge_view())

        try:
            # ── Step 2: Wait for opponent to accept/decline ─────────────────
            def check_accept(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"crps_{game_id}_accept", f"crps_{game_id}_decline"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=60, check=check_accept)

            if interaction.data["custom_id"] == f"crps_{game_id}_decline":
                await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the challenge.",
                    footer=self._footer(ctx)
                ))
                return

            await interaction.response.defer()

            # ── Step 3: Ask challenger (p1) to pick ─────────────────────────
            await msg.edit(view=build_pick_view(ctx.author, "p1"))

            def check_p1(interaction):
                return (
                    interaction.user.id == ctx.author.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id", "").startswith(f"crps_{game_id}_p1_")
                )

            p1_interaction = await self.bot.wait_for("interaction", timeout=30, check=check_p1)
            p1_choice = p1_interaction.data["custom_id"].split("_")[-1]
            await p1_interaction.response.defer()

            # ── Step 4: Ask opponent (p2) to pick ──────────────────────────
            await msg.edit(view=build_pick_view(opponent, "p2"))

            def check_p2(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id", "").startswith(f"crps_{game_id}_p2_")
                )

            p2_interaction = await self.bot.wait_for("interaction", timeout=30, check=check_p2)
            p2_choice = p2_interaction.data["custom_id"].split("_")[-1]
            await p2_interaction.response.defer()

            # ── Step 5: Determine result ────────────────────────────────────
            emojis = {"rock": "✊", "paper": "✋", "scissors": "✌️"}

            if p1_choice == p2_choice:
                result_text = (
                    f"### 🤝 Tie!\n\n"
                    f"> **{ctx.author.display_name}:** {emojis[p1_choice]} `{p1_choice.title()}`\n"
                    f"> **{opponent.display_name}:** {emojis[p2_choice]} `{p2_choice.title()}`\n"
                    f"> Both players keep their bets!"
                )
            elif (p1_choice == "rock" and p2_choice == "scissors") or \
                 (p1_choice == "paper" and p2_choice == "rock") or \
                 (p1_choice == "scissors" and p2_choice == "paper"):
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_wallet(opponent.id, ctx.guild.id, -bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                await update_gambling_stats(opponent.id, ctx.guild.id, bet, -bet, False)
                result_text = (
                    f"### 🎉 {ctx.author.display_name} Won!\n\n"
                    f"> **{ctx.author.display_name}:** {emojis[p1_choice]} `{p1_choice.title()}`\n"
                    f"> **{opponent.display_name}:** {emojis[p2_choice]} `{p2_choice.title()}`\n"
                    f"> {CURRENCY_EMOJI} **{ctx.author.display_name}** won `{bet:,}` {CURRENCY}!"
                )
            else:
                await update_wallet(opponent.id, ctx.guild.id, bet)
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_gambling_stats(opponent.id, ctx.guild.id, bet, bet, True)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                result_text = (
                    f"### 🎉 {opponent.display_name} Won!\n\n"
                    f"> **{ctx.author.display_name}:** {emojis[p1_choice]} `{p1_choice.title()}`\n"
                    f"> **{opponent.display_name}:** {emojis[p2_choice]} `{p2_choice.title()}`\n"
                    f"> {CURRENCY_EMOJI} **{opponent.display_name}** won `{bet:,}` {CURRENCY}!"
                )

            await msg.edit(view=_cv2(result_text, footer=self._footer(ctx)))

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge timed out.", footer=self._footer(ctx)))

    @commands.command(name="challenge_cf", aliases=["ccf", "coinflip_challenge"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_cf(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Coinflip. Challenger picks a side — opponent gets the other!"""
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))

        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender   = await get_user(opponent.id, ctx.guild.id)

        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))

        game_id = str(uuid.uuid4())[:8]
        emoji_map = {"heads": "🦅", "tails": "🪙"}

        # ── Step 1: Accept / Decline ─────────────────────────────────────
        accept_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### 🪙 Coinflip Challenge\n"
                    f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                    f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                    f"> {opponent.mention}, do you accept this challenge?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                    description="Challenger"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"ccf_{game_id}_accept"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger,  custom_id=f"ccf_{game_id}_decline"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        accept_view.add_item(container)
        msg = await ctx.send(view=accept_view)

        try:
            def check_accept(i):
                return (
                    i.user.id == opponent.id and i.message.id == msg.id
                    and i.custom_id in [f"ccf_{game_id}_accept", f"ccf_{game_id}_decline"]
                )

            interaction = await self.bot.wait_for("interaction", timeout=60, check=check_accept)

            if interaction.custom_id == f"ccf_{game_id}_decline":
                return await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the coinflip.",
                    footer=self._footer(ctx)
                ))
            await interaction.response.defer()

            # ── Step 2: Challenger picks a side ─────────────────────────
            pick_view = discord.ui.LayoutView(timeout=30)
            pc = discord.ui.Container(accent_color=0xf1c40f)
            pc.add_item(discord.ui.TextDisplay(
                f"### 🪙 Coinflip Challenge\n"
                f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                f"> {ctx.author.mention}, **pick your side!**\n"
                f"> The other side will automatically go to {opponent.mention}."
            ))
            pc.add_item(discord.ui.ActionRow(
                discord.ui.Button(label="🦅 Heads", style=discord.ButtonStyle.primary,   custom_id=f"ccf_{game_id}_pick_heads"),
                discord.ui.Button(label="🪙 Tails", style=discord.ButtonStyle.secondary, custom_id=f"ccf_{game_id}_pick_tails"),
            ))
            pc.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            pick_view.add_item(pc)
            await msg.edit(view=pick_view)

            def check_pick(i):
                return (
                    i.user.id == ctx.author.id and i.message.id == msg.id
                    and i.custom_id in [f"ccf_{game_id}_pick_heads", f"ccf_{game_id}_pick_tails"]
                )

            pick_interaction = await self.bot.wait_for("interaction", timeout=30, check=check_pick)
            p1_side = pick_interaction.custom_id.split("_")[-1]   # "heads" or "tails"
            p2_side = "tails" if p1_side == "heads" else "heads"
            await pick_interaction.response.defer()

            # ── Step 3: Show locked sides, confirm ready ─────────────────
            locked_view = discord.ui.LayoutView(timeout=30)
            lc = discord.ui.Container(accent_color=0x2ecc71)
            lc.add_item(discord.ui.TextDisplay(
                f"### 🪙 Sides Locked!\n\n"
                f"> {emoji_map[p1_side]} **{ctx.author.display_name}:** `{p1_side.title()}`\n"
                f"> {emoji_map[p2_side]} **{opponent.display_name}:** `{p2_side.title()}` *(auto-assigned)*\n\n"
                f"> {opponent.mention}, press **Ready** to flip the coin!"
            ))
            lc.add_item(discord.ui.ActionRow(
                discord.ui.Button(label="🪙 Ready — Flip!", style=discord.ButtonStyle.success, custom_id=f"ccf_{game_id}_ready"),
            ))
            lc.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            locked_view.add_item(lc)
            await msg.edit(view=locked_view)

            def check_ready(i):
                return (
                    i.user.id == opponent.id and i.message.id == msg.id
                    and i.custom_id == f"ccf_{game_id}_ready"
                )

            ready_interaction = await self.bot.wait_for("interaction", timeout=30, check=check_ready)
            await ready_interaction.response.defer()

            # ── Step 4: Flip & resolve ───────────────────────────────────
            await asyncio.sleep(0.6)
            result = random.choice(["heads", "tails"])

            if result == p1_side:
                winner, loser = ctx.author, opponent
            else:
                winner, loser = opponent, ctx.author

            await update_wallet(winner.id, ctx.guild.id, bet)
            await update_wallet(loser.id,  ctx.guild.id, -bet)
            await update_gambling_stats(winner.id, ctx.guild.id, bet,  bet, True)
            await update_gambling_stats(loser.id,  ctx.guild.id, bet, -bet, False)

            await msg.edit(view=_cv2(
                f"### 🪙 Coinflip Result!\n\n"
                f"> {emoji_map[result]} **Flipped:** `{result.title()}`\n\n"
                f"> 🦅 **{ctx.author.display_name}:** `{p1_side.title()}`\n"
                f"> 🪙 **{opponent.display_name}:** `{p2_side.title()}`\n\n"
                f"> 🏆 **Winner:** {winner.mention} won `{bet:,}` {CURRENCY}!",
                footer=self._footer(ctx),
                thumbnail_url=winner.display_avatar.url
            ))

        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge timed out.", footer=self._footer(ctx)))

    @commands.command(name="challenge_dice", aliases=["cdice"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_dice(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Dice for money. Highest roll wins."""
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        
        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender = await get_user(opponent.id, ctx.guild.id)
        
        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))

        game_id = str(uuid.uuid4())[:8]
        challenge_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### 🎲 Dice Challenge\n"
                    f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                    f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                    f"> Highest roll wins!\n"
                    f"> {opponent.mention}, do you accept this challenge?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                    description="Challenger"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"accept_dice_{game_id}"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id=f"decline_dice_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        challenge_view.add_item(container)
        msg = await ctx.send(view=challenge_view)
        
        try:
            def check(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"accept_dice_{game_id}", f"decline_dice_{game_id}"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
            
            if interaction.data["custom_id"] == f"decline_dice_{game_id}":
                await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the challenge.",
                    footer=self._footer(ctx)
                ))
                return
            
            await interaction.response.defer()
            
            p1_roll = random.randint(1, 6)
            p2_roll = random.randint(1, 6)
            
            if p1_roll > p2_roll:
                winner = ctx.author
            elif p2_roll > p1_roll:
                winner = opponent
            else:
                # Tie - retry
                await msg.edit(view=_cv2(
                    f"### 🎲 Tie!\n\n> **{ctx.author.display_name}:** `{p1_roll}`\n> **{opponent.display_name}:** `{p2_roll}`\n> Retrying...",
                    footer=self._footer(ctx)
                ))
                await asyncio.sleep(1)
                p1_roll = random.randint(1, 6)
                p2_roll = random.randint(1, 6)
                winner = ctx.author if p1_roll > p2_roll else opponent
            
            loser = opponent if winner.id == ctx.author.id else ctx.author
            
            await update_wallet(winner.id, ctx.guild.id, bet)
            await update_wallet(loser.id, ctx.guild.id, -bet)
            await update_gambling_stats(winner.id, ctx.guild.id, bet, bet, True)
            await update_gambling_stats(loser.id, ctx.guild.id, bet, -bet, False)
            
            result_text = f"### 🎲 {winner.display_name} Won!\n\n> **{ctx.author.display_name}:** `{p1_roll}`\n> **{opponent.display_name}:** `{p2_roll}`\n> {CURRENCY_EMOJI} **{winner.display_name}** won `{bet:,}` {CURRENCY}!"
            await msg.edit(view=_cv2(result_text, footer=self._footer(ctx)))
        
        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge request timed out.", footer=self._footer(ctx)))

    # ─── BOARD GAME CHALLENGES ────────────────────────────────────────────── #

    @commands.command(name="challenge_chess", aliases=["cchess"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_chess(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Chess for money. White goes first."""
        if btn is None:
            return await ctx.send("Chess challenges are unavailable: the `games.button_games` module is missing.")
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        
        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender = await get_user(opponent.id, ctx.guild.id)
        
        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))
        
        # Send invitation
        game_id = str(uuid.uuid4())[:8]
        challenge_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### ♟️ Chess Challenge\n"
                    f"-# {ctx.author.mention} (White) vs {opponent.mention} (Black)\n\n"
                    f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                    f"> {opponent.mention}, do you accept this challenge?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                    description="Challenger"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"accept_chess_{game_id}"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id=f"decline_chess_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        challenge_view.add_item(container)
        msg = await ctx.send(view=challenge_view)
        
        try:
            def check(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"accept_chess_{game_id}", f"decline_chess_{game_id}"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
            
            if interaction.data["custom_id"] == f"decline_chess_{game_id}":
                await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the challenge.",
                    footer=self._footer(ctx)
                ))
                return
            
            await interaction.response.defer()
            
            # Deduct bets from both players
            try:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_wallet(opponent.id, ctx.guild.id, -bet)
            except Exception as e:
                print(f"[Chess Challenge] Bet deduction error: {e}")
                await ctx.send(view=_cv2(f"### Error: Could not deduct bets. {str(e)[:80]}", footer=self._footer(ctx)))
                return
            
            # Store bet info for later (when game ends)
            class ChessContext:
                def __init__(self):
                    self.author = ctx.author
                    self.guild = ctx.guild
                    self.send = ctx.send
                    self.bet_info = {"bet": bet, "challenger": ctx.author, "opponent": opponent}
            
            chess_ctx = ChessContext()
            game = btn.BetaChess(white=ctx.author, black=opponent)
            
            # Run the game
            try:
                result = await game.start(chess_ctx)  # Returns winner or None for draw
                
                # Determine winner and award money
                if result == ctx.author:
                    # Challenger won
                    await update_wallet(ctx.author.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, -bet, False)
                    await msg.edit(view=_cv2(
                        f"### ♟️ {ctx.author.display_name} Won!\n\n> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!",
                        footer=self._footer(ctx)
                    ))
                elif result == opponent:
                    # Opponent won
                    await update_wallet(opponent.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                    await msg.edit(view=_cv2(
                        f"### ♟️ {opponent.display_name} Won!\n\n> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!",
                        footer=self._footer(ctx)
                    ))
                else:
                    # Draw
                    await update_wallet(ctx.author.id, ctx.guild.id, bet)
                    await update_wallet(opponent.id, ctx.guild.id, bet)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, 0, False)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, 0, False)
                    await msg.edit(view=_cv2(
                        f"### 🤝 Draw!\n\n> Bets returned to both players.",
                        footer=self._footer(ctx)
                    ))
            except Exception as e:
                print(f"[Chess Challenge] Game error: {e}")
                # Return bets if game crashed
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_wallet(opponent.id, ctx.guild.id, bet)
                await ctx.send(view=_cv2(f"### Error during game: {str(e)[:80]}\n\n> Bets returned.", footer=self._footer(ctx)))
        
        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge request timed out.", footer=self._footer(ctx)))

    @commands.command(name="challenge_ttt", aliases=["cttt", "challenge_tic"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_ttt(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Tic-Tac-Toe for money. X goes first."""
        if btn is None:
            return await ctx.send("Tic-Tac-Toe challenges are unavailable: the `games.button_games` module is missing.")
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        
        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender = await get_user(opponent.id, ctx.guild.id)
        
        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))
        
        game_id = str(uuid.uuid4())[:8]
        challenge_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### <:crossout:1575858163004088370>⭕ Tic-Tac-Toe Challenge\n"
                    f"-# {ctx.author.mention} (X) vs {opponent.mention} (O)\n\n"
                    f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                    f"> {opponent.mention}, do you accept this challenge?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                    description="Challenger"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"accept_ttt_{game_id}"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id=f"decline_ttt_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        challenge_view.add_item(container)
        msg = await ctx.send(view=challenge_view)
        
        try:
            def check(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"accept_ttt_{game_id}", f"decline_ttt_{game_id}"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
            
            if interaction.data["custom_id"] == f"decline_ttt_{game_id}":
                await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the challenge.",
                    footer=self._footer(ctx)
                ))
                return
            
            await interaction.response.defer()
            
            # Deduct bets
            try:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_wallet(opponent.id, ctx.guild.id, -bet)
            except Exception as e:
                print(f"[TTT Challenge] Bet deduction error: {e}")
                await ctx.send(view=_cv2(f"### Error: Could not deduct bets. {str(e)[:80]}", footer=self._footer(ctx)))
                return
            
            class TicContext:
                def __init__(self):
                    self.author = ctx.author
                    self.guild = ctx.guild
                    self.send = ctx.send
            
            tic_ctx = TicContext()
            game = btn.BetaTictactoe(cross=ctx.author, circle=opponent)

            try:
                await game.start(tic_ctx, timeout=300)
                winner = game.winner

                if winner is ctx.author:
                    await update_wallet(ctx.author.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, -bet, False)
                    await ctx.send(view=_cv2(
                        f"### <:crossout:1575858163004088370>⭕ {ctx.author.display_name} Won!\n\n"
                        f"> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!\n"
                        f"> vs {opponent.mention}",
                        footer=self._footer(ctx),
                        thumbnail_url=ctx.author.display_avatar.url
                    ))
                elif winner is opponent:
                    await update_wallet(opponent.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                    await ctx.send(view=_cv2(
                        f"### <:crossout:1575858163004088370>⭕ {opponent.display_name} Won!\n\n"
                        f"> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!\n"
                        f"> vs {ctx.author.mention}",
                        footer=self._footer(ctx),
                        thumbnail_url=opponent.display_avatar.url
                    ))
                else:
                    await update_wallet(ctx.author.id, ctx.guild.id, bet)
                    await update_wallet(opponent.id, ctx.guild.id, bet)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, 0, False)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, 0, False)
                    await ctx.send(view=_cv2(
                        f"### 🤝 Draw!\n\n"
                        f"> {ctx.author.mention} vs {opponent.mention}\n"
                        f"> Bets returned to both players.",
                        footer=self._footer(ctx)
                    ))
            except Exception as e:
                print(f"[TTT Challenge] Game error: {e}")
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_wallet(opponent.id, ctx.guild.id, bet)
                await ctx.send(view=_cv2(
                    f"### <:crossout:1575858163004088370> Game Error\n\n> {str(e)[:80]}\n> Bets returned to both players.",
                    footer=self._footer(ctx)
                ))
        
        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge request timed out.", footer=self._footer(ctx)))

    @commands.command(name="challenge_battleship", aliases=["cbattleship", "cbattle"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def challenge_battleship(self, ctx, opponent: discord.Member, bet: int):
        """Challenge a user to Battleship for money."""
        if btn is None:
            return await ctx.send("Battleship challenges are unavailable: the `games.button_games` module is missing.")
        if opponent.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge yourself!"))
        if opponent.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't challenge bots!"))
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0."))
        
        challenger = await get_user(ctx.author.id, ctx.guild.id)
        defender = await get_user(opponent.id, ctx.guild.id)
        
        if challenger['wallet'] < bet or defender['wallet'] < bet:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Insufficient Funds\n\n> Both players need enough funds."))
        
        game_id = str(uuid.uuid4())[:8]
        challenge_view = discord.ui.LayoutView(timeout=60)
        container = discord.ui.Container(
            discord.ui.Section(
                discord.ui.TextDisplay(
                    f"### 🚢 Battleship Challenge\n"
                    f"-# {ctx.author.mention} vs {opponent.mention}\n\n"
                    f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
                    f"> {opponent.mention}, do you accept this challenge?"
                ),
                accessory=discord.ui.Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.author.display_avatar.url),
                    description="Challenger"
                )
            ),
            discord.ui.Separator(),
            discord.ui.ActionRow(
                discord.ui.Button(label="Accept", style=discord.ButtonStyle.success, custom_id=f"accept_battle_{game_id}"),
                discord.ui.Button(label="Decline", style=discord.ButtonStyle.danger, custom_id=f"decline_battle_{game_id}"),
            ),
            discord.ui.TextDisplay(self._footer(ctx))
        )
        challenge_view.add_item(container)
        msg = await ctx.send(view=challenge_view)
        
        try:
            def check(interaction):
                return (
                    interaction.user.id == opponent.id
                    and interaction.message.id == msg.id
                    and interaction.data.get("custom_id") in [f"accept_battle_{game_id}", f"decline_battle_{game_id}"]
                )
            
            interaction = await self.bot.wait_for("interaction", timeout=60, check=check)
            
            if interaction.data["custom_id"] == f"decline_battle_{game_id}":
                await interaction.response.edit_message(view=_cv2(
                    f"### <:crossout:1575858163004088370> Challenge Declined\n\n> {opponent.display_name} declined the challenge.",
                    footer=self._footer(ctx)
                ))
                return
            
            await interaction.response.defer()
            
            # Deduct bets
            try:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_wallet(opponent.id, ctx.guild.id, -bet)
            except Exception as e:
                print(f"[Battleship Challenge] Bet deduction error: {e}")
                await ctx.send(view=_cv2(f"### Error: Could not deduct bets. {str(e)[:80]}", footer=self._footer(ctx)))
                return
            
            class BattleContext:
                def __init__(self):
                    self.author = ctx.author
                    self.guild = ctx.guild
                    self.send = ctx.send
            
            battle_ctx = BattleContext()
            game = btn.BetaBattleShip(player1=ctx.author, player2=opponent)
            
            try:
                result = await game.start(battle_ctx, timeout=600)
                
                if result == ctx.author:
                    await update_wallet(ctx.author.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, -bet, False)
                    await msg.edit(view=_cv2(
                        f"### 🚢 {ctx.author.display_name} Won!\n\n> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!",
                        footer=self._footer(ctx)
                    ))
                elif result == opponent:
                    await update_wallet(opponent.id, ctx.guild.id, bet * 2)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, bet, True)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                    await msg.edit(view=_cv2(
                        f"### 🚢 {opponent.display_name} Won!\n\n> {CURRENCY_EMOJI} **Winnings:** `{bet * 2:,}` {CURRENCY}!",
                        footer=self._footer(ctx)
                    ))
                else:
                    await update_wallet(ctx.author.id, ctx.guild.id, bet)
                    await update_wallet(opponent.id, ctx.guild.id, bet)
                    await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, 0, False)
                    await update_gambling_stats(opponent.id, ctx.guild.id, bet, 0, False)
                    await msg.edit(view=_cv2(
                        f"### 🤝 Draw!\n\n> Bets returned to both players.",
                        footer=self._footer(ctx)
                    ))
            except Exception as e:
                print(f"[Battleship Challenge] Game error: {e}")
                await update_wallet(ctx.author.id, ctx.guild.id, bet)
                await update_wallet(opponent.id, ctx.guild.id, bet)
                await ctx.send(view=_cv2(f"### Error during game: {str(e)[:80]}\n\n> Bets returned.", footer=self._footer(ctx)))
        
        except asyncio.TimeoutError:
            await msg.edit(view=_cv2("### ⏰ Challenge Expired\n\n> The challenge request timed out.", footer=self._footer(ctx)))


    # ─────────────────────────────────────────────────────────────────────── #
    #  NEW GAMBLING GAMES                                                      #
    # ─────────────────────────────────────────────────────────────────────── #

    # ─── PLINKO ──────────────────────────────────────────────────────────── #

    @commands.command(name="plinko")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def plinko(self, ctx, bet: int, risk: str = "medium"):
        """Drop a ball down the plinko board. Risk: low / medium / high."""
        risk = risk.lower()
        if risk not in ("low", "medium", "high"):
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Error\n\n> Risk must be `low`, `medium`, or `high`.",
                footer=self._footer(ctx)
            ))
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        # Multiplier buckets per risk (outer slots = big wins/losses, centre = near 1x)
        buckets = {
            "low":    [0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.2, 1.0, 0.8, 0.6, 0.4],
            "medium": [0.2, 0.4, 0.8, 1.2, 1.8, 2.5, 1.8, 1.2, 0.8, 0.4, 0.2],
            "high":   [0.0, 0.1, 0.3, 0.8, 2.0, 5.0, 2.0, 0.8, 0.3, 0.1, 0.0],
        }
        weights = {
            "low":    [5, 9, 14, 18, 20, 22, 20, 18, 14, 9, 5],
            "medium": [4, 7, 11, 16, 20, 24, 20, 16, 11, 7, 4],
            "high":   [3, 5, 8,  13, 18, 30, 18, 13, 8,  5, 3],
        }
        mult_list = buckets[risk]
        wt = weights[risk]
        slot = random.choices(range(len(mult_list)), weights=wt, k=1)[0]
        multiplier = mult_list[slot]

        # Build visual board row
        board_row = ""
        for i, m in enumerate(mult_list):
            if i == slot:
                board_row += f"**[`{m}x`]** "
            else:
                board_row += f"`{m}x` "

        payout = int(bet * multiplier)
        profit = payout - bet
        if profit >= 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, profit > 0)
            result_line = f"<:Lovebite_Tick:1575858735887159316> **Won** `{payout:,}` {CURRENCY} (`{multiplier}x`)"
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, False)
            result_line = f"<:crossout:1575858163004088370> **Lost** `{abs(profit):,}` {CURRENCY} (`{multiplier}x`)"

        await ctx.send(view=_cv2(
            f"### 🎯 Plinko — {risk.title()} Risk\n\n"
            f"> {board_row}\n\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> {result_line}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── WHEEL OF FORTUNE ────────────────────────────────────────────────── #

    @commands.command(name="wheel", aliases=["wof", "wheeloffortune"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def wheel(self, ctx, bet: int):
        """Spin the wheel of fortune for a random multiplier."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        segments = [
            ("💀 BANKRUPT", 0.0,  3,  discord.ButtonStyle.danger),
            ("<:crossout:1575858163004088370> 0.2x",     0.2,  7,  discord.ButtonStyle.danger),
            ("📉 0.5x",     0.5,  12, discord.ButtonStyle.secondary),
            ("🔄 1x",       1.0,  20, discord.ButtonStyle.secondary),
            ("<:Lovebite_Tick:1575858735887159316> 1.5x",     1.5,  25, discord.ButtonStyle.success),
            ("💰 2x",       2.0,  18, discord.ButtonStyle.success),
            ("🔥 3x",       3.0,  10, discord.ButtonStyle.success),
            ("💎 5x",       5.0,  4,  discord.ButtonStyle.primary),
            ("👑 10x",      10.0, 1,  discord.ButtonStyle.primary),
        ]
        labels, mults, wts, _ = zip(*segments)
        idx = random.choices(range(len(segments)), weights=list(wts), k=1)[0]
        label, mult, *_ = segments[idx]

        # Show spinning view first
        game_id = str(uuid.uuid4())[:8]
        spin_view = discord.ui.LayoutView(timeout=30)
        container = discord.ui.Container(accent_color=0x9b59b6)
        container.add_item(discord.ui.TextDisplay(
            f"### 🎡 Wheel of Fortune\n\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> Press **Spin** to spin the wheel!"
        ))
        container.add_item(discord.ui.ActionRow(
            discord.ui.Button(label="🎡 Spin!", style=discord.ButtonStyle.success, custom_id=f"wheel_spin_{game_id}")
        ))
        container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
        spin_view.add_item(container)
        msg = await ctx.send(view=spin_view)

        try:
            def check(i):
                return i.user.id == ctx.author.id and i.message.id == msg.id and i.data.get("custom_id") == f"wheel_spin_{game_id}"
            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            await interaction.response.defer()
        except asyncio.TimeoutError:
            return await msg.edit(view=_cv2("### ⏰ Timed Out\n\n> You didn't spin in time.", footer=self._footer(ctx)))

        payout = int(bet * mult)
        profit = payout - bet
        if profit > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result = f"<:Lovebite_Tick:1575858735887159316> **Won** `{payout:,}` {CURRENCY}!"
        elif profit < 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, False)
            result = f"<:crossout:1575858163004088370> **Lost** `{abs(profit):,}` {CURRENCY}!"
        else:
            result = f"🔄 Bet returned — `{payout:,}` {CURRENCY}"

        # Build visual wheel strip
        wheel_display = " → ".join(f"**[{l}]**" if i == idx else l for i, (l, *_) in enumerate(segments))

        await msg.edit(view=_cv2(
            f"### 🎡 Wheel of Fortune\n\n"
            f"> 🎯 **Landed on:** {label}\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> {result}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── SCRATCH CARD ────────────────────────────────────────────────────── #

    @commands.command(name="scratch", aliases=["scratchcard", "sc"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def scratch(self, ctx, bet: int):
        """Buy a scratch card — reveal 3 panels. Match 3 to win big!"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        symbols = [
            ("💎", 10), ("🌟", 7), ("🍀", 5), ("🔥", 4),
            ("💰", 3),  ("🎯", 2), ("🍋", 1), ("<:crossout:1575858163004088370>", 0),
        ]
        sym_list, weights = zip(*symbols)
        panels = random.choices(sym_list, weights=list(weights), k=3)

        if panels[0] == panels[1] == panels[2]:
            sym = panels[0]
            mult_map = {"💎": 15, "🌟": 10, "🍀": 7, "🔥": 5, "💰": 4, "🎯": 3, "🍋": 2, "<:crossout:1575858163004088370>": 0}
            multiplier = mult_map[sym]
            payout = bet * multiplier
            profit = payout - bet
            if profit > 0:
                await update_wallet(ctx.author.id, ctx.guild.id, profit)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result_text = f"### 🎉 JACKPOT! {sym}{sym}{sym}\n\n> **{multiplier}x** multiplier!\n> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
        elif len(set(panels)) == 2:
            # Two matching — small consolation
            payout = int(bet * 0.5)
            await update_wallet(ctx.author.id, ctx.guild.id, -(bet - payout))
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -(bet - payout), False)
            result_text = (
                f"### 😐 Close! {''.join(panels)}\n\n"
                f"> Two matching — consolation prize!\n"
                f"> {CURRENCY_EMOJI} **Returned:** `{payout:,}` {CURRENCY}"
            )
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result_text = (
                f"### <:crossout:1575858163004088370> No Match — {''.join(panels)}\n\n"
                f"> Better luck next time!\n"
                f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
            )

        await ctx.send(view=_cv2(
            f"{result_text}\n\n"
            f"> 🃏 **Panels:** `{panels[0]}` `{panels[1]}` `{panels[2]}`\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── SNAKE EYES (DICE DUEL) ───────────────────────────────────────────── #

    @commands.command(name="snakeeyes", aliases=["snake", "se"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def snakeeyes(self, ctx, bet: int):
        """Roll two dice. Snake eyes (1-1) pays 20x. Two-of-a-kind pays 3x. Higher roll vs dealer wins 2x."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        dice_faces = ["⚀", "⚁", "⚂", "⚃", "⚄", "⚅"]
        p1, p2 = random.randint(1, 6), random.randint(1, 6)
        d1, d2 = random.randint(1, 6), random.randint(1, 6)
        player_total = p1 + p2
        dealer_total = d1 + d2

        pf1, pf2 = dice_faces[p1-1], dice_faces[p2-1]
        df1, df2 = dice_faces[d1-1], dice_faces[d2-1]

        if p1 == 1 and p2 == 1:
            mult = 20
            payout = bet * mult
            await update_wallet(ctx.author.id, ctx.guild.id, payout - bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, payout - bet, True)
            result = f"### 🐍 SNAKE EYES! {pf1}{pf2}\n\n> **20x** payout!\n> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
        elif p1 == p2:
            mult = 3
            payout = bet * mult
            await update_wallet(ctx.author.id, ctx.guild.id, payout - bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, payout - bet, True)
            result = f"### 🎲 Doubles! {pf1}{pf2}\n\n> **3x** payout!\n> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
        elif player_total > dealer_total:
            payout = bet * 2
            await update_wallet(ctx.author.id, ctx.guild.id, bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
            result = f"### <:Lovebite_Tick:1575858735887159316> You Win! {pf1}{pf2} vs {df1}{df2}\n\n> `{player_total}` beat dealer's `{dealer_total}`\n> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
        elif player_total == dealer_total:
            result = f"### 🤝 Tie! {pf1}{pf2} vs {df1}{df2}\n\n> Both rolled `{player_total}` — bet returned!"
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result = f"### <:crossout:1575858163004088370> Dealer Wins! {pf1}{pf2} vs {df1}{df2}\n\n> `{player_total}` lost to dealer's `{dealer_total}`\n> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"

        await ctx.send(view=_cv2(
            f"{result}\n\n"
            f"> 🎲 **You:** {pf1}{pf2} (`{player_total}`)\n"
            f"> 🤖 **Dealer:** {df1}{df2} (`{dealer_total}`)\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── KENO ─────────────────────────────────────────────────────────────── #

    @commands.command(name="keno")
    @commands.cooldown(1, 8, commands.BucketType.user)
    async def keno(self, ctx, bet: int, *picks: int):
        """Pick 2–10 numbers (1–40). The more you match, the more you win!
        Usage: keno <bet> <n1> <n2> ... <n10>"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))
        if len(picks) < 2 or len(picks) > 10:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Pick between **2 and 10** numbers.", footer=self._footer(ctx)))
        if any(p < 1 or p > 40 for p in picks):
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> All numbers must be between **1 and 40**.", footer=self._footer(ctx)))
        if len(set(picks)) != len(picks):
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> No duplicate numbers!", footer=self._footer(ctx)))

        drawn = random.sample(range(1, 41), 20)
        player_picks = list(picks)
        matches = [p for p in player_picks if p in drawn]
        num_picks = len(player_picks)
        num_matches = len(matches)

        # Multiplier table [picks][matches]
        mult_table = {
            2:  {0: 0, 1: 0, 2: 3},
            3:  {0: 0, 1: 0, 2: 1, 3: 5},
            4:  {0: 0, 1: 0, 2: 1, 3: 3, 4: 10},
            5:  {0: 0, 1: 0, 2: 0, 3: 2, 4: 6,  5: 20},
            6:  {0: 0, 1: 0, 2: 0, 3: 1, 4: 4,  5: 12, 6: 50},
            7:  {0: 0, 1: 0, 2: 0, 3: 1, 4: 3,  5: 8,  6: 25, 7: 100},
            8:  {0: 0, 1: 0, 2: 0, 3: 0, 4: 2,  5: 5,  6: 15, 7: 50,  8: 200},
            9:  {0: 0, 1: 0, 2: 0, 3: 0, 4: 1,  5: 3,  6: 10, 7: 30,  8: 100, 9: 500},
            10: {0: 0, 1: 0, 2: 0, 3: 0, 4: 0,  5: 2,  6: 6,  7: 20,  8: 60,  9: 200, 10: 1000},
        }
        multiplier = mult_table.get(num_picks, {}).get(num_matches, 0)
        payout = int(bet * multiplier)
        profit = payout - bet

        drawn_display = " ".join(f"**`{n}`**" if n in player_picks else f"`{n}`" for n in sorted(drawn))
        picks_display = " ".join(f"**`{p}`**" if p in matches else f"`{p}`" for p in sorted(player_picks))

        if profit > 0:
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            result_line = f"<:Lovebite_Tick:1575858735887159316> **Won** `{payout:,}` {CURRENCY} (`{multiplier}x`)"
        elif profit == 0 and multiplier == 1:
            result_line = f"🔄 **Broke even** — bet returned"
        else:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result_line = f"<:crossout:1575858163004088370> **Lost** `{bet:,}` {CURRENCY}"

        await ctx.send(view=_cv2(
            f"### 🎱 Keno\n\n"
            f"> 🎯 **Your picks ({num_picks}):** {picks_display}\n"
            f"> 🎰 **Drawn (20):** {drawn_display}\n"
            f"> ✨ **Matched:** `{num_matches}/{num_picks}` — `{multiplier}x`\n"
            f"> 💰 **Bet:** `{bet:,}` {CURRENCY}\n"
            f"> {result_line}",
            footer=self._footer(ctx),
            thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── WAR (CARD WAR) ───────────────────────────────────────────────────── #

    @commands.command(name="war")
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def war(self, ctx, bet: int):
        """Draw a card vs the dealer. Higher card wins 2x. Tie goes to War — double or nothing!"""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        deck = [Card(suit, num) for num in range(2, 15) for suit in Card.suits]
        random.shuffle(deck)
        player_card = deck.pop()
        dealer_card = deck.pop()

        suit_emoji = {"clubs": "♣️", "diamonds": "♦️", "hearts": "♥️", "spades": "♠️"}
        pc_str = f"{player_card.name.title()} {suit_emoji[player_card.suit]}"
        dc_str = f"{dealer_card.name.title()} {suit_emoji[dealer_card.suit]}"

        if player_card.value > dealer_card.value:
            await update_wallet(ctx.author.id, ctx.guild.id, bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, bet, True)
            result = f"### ⚔️ You Win!\n\n> 🃏 **You:** `{pc_str}` vs 🤖 **Dealer:** `{dc_str}`\n> {CURRENCY_EMOJI} **Won:** `{bet * 2:,}` {CURRENCY}!"
        elif player_card.value < dealer_card.value:
            await update_wallet(ctx.author.id, ctx.guild.id, -bet)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
            result = f"### <:crossout:1575858163004088370> Dealer Wins!\n\n> 🃏 **You:** `{pc_str}` vs 🤖 **Dealer:** `{dc_str}`\n> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
        else:
            # WAR — draw one more card each, double stakes
            p2 = deck.pop()
            d2 = deck.pop()
            p2_str = f"{p2.name.title()} {suit_emoji[p2.suit]}"
            d2_str = f"{d2.name.title()} {suit_emoji[d2.suit]}"
            if p2.value >= d2.value:
                payout = bet * 2
                await update_wallet(ctx.author.id, ctx.guild.id, payout)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, payout, True)
                result = (
                    f"### ⚔️ WAR — You Win!\n\n"
                    f"> 🃏 Tie! `{pc_str}` vs `{dc_str}` → WAR!\n"
                    f"> 🔥 War card: `{p2_str}` vs `{d2_str}`\n"
                    f"> {CURRENCY_EMOJI} **Won:** `{payout:,}` {CURRENCY}!"
                )
            else:
                await update_wallet(ctx.author.id, ctx.guild.id, -bet)
                await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -bet, False)
                result = (
                    f"### ⚔️ WAR — Dealer Wins!\n\n"
                    f"> 🃏 Tie! `{pc_str}` vs `{dc_str}` → WAR!\n"
                    f"> 🔥 War card: `{p2_str}` vs `{d2_str}`\n"
                    f"> {CURRENCY_EMOJI} **Lost:** `{bet:,}` {CURRENCY}"
                )

        await ctx.send(view=_cv2(result + f"\n\n> 💰 **Bet:** `{bet:,}` {CURRENCY}", footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url))

    # ─────────────────────────────────────────────────────────────────────── #
    #  NEW ECONOMY MANAGEMENT                                                  #
    # ─────────────────────────────────────────────────────────────────────── #

    # ─── LOAN ─────────────────────────────────────────────────────────────── #

    @commands.command(name="loan", aliases=["borrow"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def loan(self, ctx, amount: int = None):
        """Take out a loan (max 50,000/day). 24h to repay; unpaid loans are auto-deducted."""
        LOAN_MAX_DAILY = 50_000
        INTEREST = 0.15

        # Fetch current loan state
        async with aiosqlite.connect(DB_PATH) as db:
            # Ensure new columns exist (safe migration)
            for col, definition in [
                ("loan_amount",       "INTEGER DEFAULT 0"),
                ("loan_due",          "TEXT DEFAULT NULL"),
                ("loan_daily_borrowed","INTEGER DEFAULT 0"),
                ("loan_daily_date",   "TEXT DEFAULT NULL"),
            ]:
                try:
                    await db.execute(f"ALTER TABLE economy ADD COLUMN {col} {definition}")
                    await db.commit()
                except: pass

            async with db.execute(
                "SELECT loan_amount, loan_due, loan_daily_borrowed, loan_daily_date "
                "FROM economy WHERE user_id = ? AND guild_id = ?",
                (ctx.author.id, ctx.guild.id)
            ) as cur:
                row = await cur.fetchone()

        current_loan        = row[0] if row and row[0] else 0
        loan_due_str        = row[1] if row and row[1] else None
        daily_borrowed      = row[2] if row and row[2] else 0
        daily_date_str      = row[3] if row and row[3] else None

        now       = datetime.datetime.utcnow()
        today_str = now.strftime("%Y-%m-%d")

        # Reset daily counter if it's a new day
        if daily_date_str != today_str:
            daily_borrowed = 0

        # Show loan status when no amount given
        if amount is None:
            remaining_today = LOAN_MAX_DAILY - daily_borrowed
            if current_loan > 0:
                repay_amt = int(current_loan * (1 + INTEREST))
                due_dt    = datetime.datetime.fromisoformat(loan_due_str)
                time_left = due_dt - now
                hours     = max(0, int(time_left.total_seconds() // 3600))
                mins      = max(0, int((time_left.total_seconds() % 3600) // 60))
                return await ctx.send(view=_cv2(
                    f"### 🏦 Your Active Loan\n\n"
                    f"> 💸 **Outstanding:** `{current_loan:,}` {CURRENCY}\n"
                    f"> 💰 **Repay Amount:** `{repay_amt:,}` {CURRENCY} (+15% interest)\n"
                    f"> ⏰ **Due In:** `{hours}h {mins}m`\n\n"
                    f"> Use `repay` to pay it off before the deadline!",
                    footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
                ))
            else:
                return await ctx.send(view=_cv2(
                    f"### 🏦 Loans\n\n"
                    f"> You have no outstanding loan.\n"
                    f"> 💳 **Daily limit:** `{LOAN_MAX_DAILY:,}` {CURRENCY}\n"
                    f"> <:Commands:1462107056290140286> **Borrowed today:** `{daily_borrowed:,}` {CURRENCY}\n"
                    f"> <:Lovebite_Tick:1575858735887159316> **Available today:** `{remaining_today:,}` {CURRENCY}\n\n"
                    f"> Use `loan <amount>` to borrow. Loans must be repaid within **24 hours**.\n"
                    f"> Unpaid loans are auto-deducted (wallet can go negative).",
                    footer=self._footer(ctx)
                ))

        # Validate
        if current_loan > 0:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Loan Outstanding\n\n"
                f"> You already have a loan of `{current_loan:,}` {CURRENCY}.\n"
                f"> Repay it first with `repay`.",
                footer=self._footer(ctx)
            ))
        if amount <= 0:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Invalid Amount\n\n> Amount must be greater than 0.",
                footer=self._footer(ctx)
            ))

        remaining_today = LOAN_MAX_DAILY - daily_borrowed
        if amount > remaining_today:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Daily Limit Reached\n\n"
                f"> You can only borrow **`{LOAN_MAX_DAILY:,}`** {CURRENCY} per day.\n"
                f"> Already borrowed today: `{daily_borrowed:,}` {CURRENCY}\n"
                f"> Remaining today: `{remaining_today:,}` {CURRENCY}",
                footer=self._footer(ctx)
            ))

        due_dt    = now + datetime.timedelta(hours=24)
        repay_amt = int(amount * (1 + INTEREST))

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET wallet = wallet + ?, loan_amount = ?, loan_due = ?, "
                "loan_daily_borrowed = ?, loan_daily_date = ? "
                "WHERE user_id = ? AND guild_id = ?",
                (amount, amount, due_dt.isoformat(), daily_borrowed + amount, today_str,
                 ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        await ctx.send(view=_cv2(
            f"### 🏦 Loan Approved!\n\n"
            f"> 💸 **Borrowed:** `{amount:,}` {CURRENCY} added to your wallet\n"
            f"> 💰 **Repay Amount:** `{repay_amt:,}` {CURRENCY} (+15% interest)\n"
            f"> ⏰ **Due:** in 24 hours ({due_dt.strftime('%Y-%m-%d %H:%M UTC')})\n\n"
            f"> <a:Warning3:1531646980735107122> If not repaid in time, the amount is **auto-deducted** from your wallet (can go negative).",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── REPAY ────────────────────────────────────────────────────────────── #

    @commands.command(name="repay", aliases=["payloan"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def repay(self, ctx):
        """Repay your outstanding loan (15% interest). Will go negative if wallet is short."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT loan_amount, loan_due FROM economy WHERE user_id = ? AND guild_id = ?",
                (ctx.author.id, ctx.guild.id)
            ) as cur:
                row = await cur.fetchone()
                current_loan = row[0] if row and row[0] else 0
                loan_due_str = row[1] if row and row[1] else None

        if current_loan <= 0:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> No Loan\n\n> You don't have an outstanding loan.",
                footer=self._footer(ctx)
            ))

        repay_amt = int(current_loan * 1.15)
        data = await get_user(ctx.author.id, ctx.guild.id)
        wallet = data['wallet']

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE economy SET wallet = wallet - ?, loan_amount = 0, loan_due = NULL "
                "WHERE user_id = ? AND guild_id = ?",
                (repay_amt, ctx.author.id, ctx.guild.id)
            )
            await db.commit()

        new_balance = wallet - repay_amt
        balance_str = f"`{new_balance:,}` {CURRENCY}"
        if new_balance < 0:
            balance_str += " <a:Warning3:1531646980735107122> *(wallet is negative — earn to recover!)*"

        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Loan Repaid!\n\n"
            f"> 💸 **Paid:** `{repay_amt:,}` {CURRENCY} (including `{repay_amt - current_loan:,}` interest)\n"
            f"> 👛 **New Wallet Balance:** {balance_str}\n"
            f"> 🏦 Your loan has been cleared.",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── HEIST ────────────────────────────────────────────────────────────── #

    @commands.command(name="heist")
    @commands.cooldown(1, 3600, commands.BucketType.user)
    async def heist(self, ctx, bet: int):
        """Plan and execute a heist! Higher risk = higher reward. 1-hour cooldown."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if bet <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Bet must be greater than 0.", footer=self._footer(ctx)))
        if data['wallet'] < bet:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        targets = [
            ("🏪 Convenience Store",  0.60, 1.5,  "Small but easy."),
            ("🏦 Local Bank",         0.45, 2.5,  "Medium risk, decent vault."),
            ("💎 Jewelry Store",      0.35, 4.0,  "High security, big gems."),
            ("🏛️ Federal Reserve",    0.20, 8.0,  "Extremely dangerous — massive payout."),
            ("🚀 Crypto Exchange",    0.30, 6.0,  "Digital heist — untraceable."),
        ]
        game_id = str(uuid.uuid4())[:8]

        def build_target_view():
            view = discord.ui.LayoutView(timeout=30)
            container = discord.ui.Container(accent_color=0xe74c3c)
            container.add_item(discord.ui.TextDisplay(
                f"### 🕵️ Plan Your Heist\n\n"
                f"> 💰 **Crew budget:** `{bet:,}` {CURRENCY}\n"
                f"> Choose your target:\n\n"
                + "".join(f"> {t[0]} — `{int(t[1]*100)}%` success, `{t[2]}x` payout\n" for t in targets)
            ))
            row = discord.ui.ActionRow(*[
                discord.ui.Button(label=t[0], style=discord.ButtonStyle.primary, custom_id=f"heist_{game_id}_{i}")
                for i, t in enumerate(targets)
            ])
            container.add_item(row)
            container.add_item(discord.ui.TextDisplay(self._footer(ctx)))
            view.add_item(container)
            return view

        msg = await ctx.send(view=build_target_view())

        try:
            def check(i):
                return (
                    i.user.id == ctx.author.id
                    and i.message.id == msg.id
                    and i.data.get("custom_id", "").startswith(f"heist_{game_id}_")
                )
            interaction = await self.bot.wait_for("interaction", timeout=30, check=check)
            idx = int(interaction.data["custom_id"].split("_")[-1])
            await interaction.response.defer()
        except asyncio.TimeoutError:
            return await msg.edit(view=_cv2("### ⏰ Timed Out\n\n> Heist aborted.", footer=self._footer(ctx)))

        name, success_rate, multiplier, flavour = targets[idx]
        success = random.random() < success_rate

        # Dramatic suspense steps
        steps = [
            "🔍 Scoping out the target...",
            "🚗 Driving to the location...",
            "🔓 Cracking the security...",
            "💼 Grabbing the loot...",
        ]
        step_view = _cv2(f"### 🕵️ Heist in Progress — {name}\n\n> {steps[0]}", footer=self._footer(ctx))
        await msg.edit(view=step_view)
        for step in steps[1:]:
            await asyncio.sleep(1.2)
            await msg.edit(view=_cv2(f"### 🕵️ Heist in Progress — {name}\n\n> {step}", footer=self._footer(ctx)))

        await asyncio.sleep(1.2)

        if success:
            payout = int(bet * multiplier)
            profit = payout - bet
            await update_wallet(ctx.author.id, ctx.guild.id, profit)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, profit, True)
            await msg.edit(view=_cv2(
                f"### 💰 Heist Successful! — {name}\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> You got away clean!\n"
                f"> 📈 **Multiplier:** `{multiplier}x`\n"
                f"> {CURRENCY_EMOJI} **Payout:** `{payout:,}` {CURRENCY}",
                footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
            ))
        else:
            fine = int(bet * random.uniform(0.3, 0.8))
            fine = min(fine, data['wallet'])
            await update_wallet(ctx.author.id, ctx.guild.id, -fine)
            await update_gambling_stats(ctx.author.id, ctx.guild.id, bet, -fine, False)
            await msg.edit(view=_cv2(
                f"### 🚔 Busted! — {name}\n\n"
                f"> <:crossout:1575858163004088370> The cops caught you!\n"
                f"> 💸 **Fine:** `{fine:,}` {CURRENCY}\n"
                f"> Better luck next time.",
                footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
            ))

    # ─── TAX ─────────────────────────────────────────────────────────────── #

    @commands.command(name="tax", aliases=["taxes"])
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def tax(self, ctx, member: discord.Member = None):
        """Check how much tax you'd owe on a withdrawal or view your tax bracket."""
        target = member or ctx.author
        data = await get_user(target.id, ctx.guild.id)
        net = data['wallet'] + data['bank']

        brackets = [
            (500,    0,     "😊 Tax-Free"),
            (2000,   5,     "<:Commands:1462107056290140286> Basic"),
            (5000,   10,    "💼 Standard"),
            (15000,  18,    "🏢 Upper"),
            (50000,  25,    "💎 Wealthy"),
            (float('inf'), 35, "👑 Elite"),
        ]
        for threshold, rate, label in brackets:
            if net <= threshold:
                bracket_label = label
                tax_rate = rate
                break

        bank = data['bank']
        tax_on_bank = int(bank * tax_rate / 100)

        await ctx.send(view=_cv2(
            f"### 📊 Tax Report — {target.display_name}\n\n"
            f"> 💰 **Net Worth:** `{net:,}` {CURRENCY}\n"
            f"> <:Commands:1462107056290140286> **Tax Bracket:** {bracket_label} (`{tax_rate}%`)\n"
            f"> 🏦 **Bank Balance:** `{bank:,}` {CURRENCY}\n"
            f"> 💸 **Tax on full withdrawal:** `{tax_on_bank:,}` {CURRENCY}\n\n"
            f"-# Tax is calculated at withdrawal time based on net worth.",
            footer=self._footer(ctx), thumbnail_url=target.display_avatar.url
        ))

    # ─── TAXED WITHDRAW ───────────────────────────────────────────────────── #

    @commands.command(name="taxwithdraw", aliases=["twith", "taxwith"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def taxwithdraw(self, ctx, amount: int):
        """Withdraw from bank with tax applied based on your net-worth bracket."""
        data = await get_user(ctx.author.id, ctx.guild.id)
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0.", footer=self._footer(ctx)))
        if data['bank'] < amount:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> Bank: `{data['bank']:,}` {CURRENCY}", footer=self._footer(ctx)))

        net = data['wallet'] + data['bank']
        brackets = [
            (500, 0), (2000, 5), (5000, 10), (15000, 18), (50000, 25), (float('inf'), 35)
        ]
        rate = next(r for threshold, r in brackets if net <= threshold)
        tax = int(amount * rate / 100)
        received = amount - tax

        await update_bank(ctx.author.id, ctx.guild.id, -amount)
        await update_wallet(ctx.author.id, ctx.guild.id, received)

        await ctx.send(view=_cv2(
            f"### 🏦 Taxed Withdrawal\n\n"
            f"> 💸 **Withdrawn:** `{amount:,}` {CURRENCY}\n"
            f"> <:Commands:1462107056290140286> **Tax Rate:** `{rate}%`\n"
            f"> 🧾 **Tax Paid:** `{tax:,}` {CURRENCY}\n"
            f"> <:Lovebite_Tick:1575858735887159316> **Received:** `{received:,}` {CURRENCY}",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── BOUNTY ───────────────────────────────────────────────────────────── #

    @commands.command(name="bounty", aliases=["setbounty"])
    @commands.cooldown(1, 30, commands.BucketType.user)
    async def bounty(self, ctx, target: discord.Member, amount: int):
        """Place a bounty on someone. The next person to rob them collects it."""
        if target.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't bounty yourself!", footer=self._footer(ctx)))
        if target.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Can't bounty bots!", footer=self._footer(ctx)))
        if amount < 100:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Minimum bounty is `100` {CURRENCY}.", footer=self._footer(ctx)))

        data = await get_user(ctx.author.id, ctx.guild.id)
        if data['wallet'] < amount:
            return await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Insufficient Funds\n\n> You only have `{data['wallet']:,}` {CURRENCY}.", footer=self._footer(ctx)))

        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute("ALTER TABLE economy ADD COLUMN bounty INTEGER DEFAULT 0")
            except: pass
            # Deduct from placer's wallet
            await db.execute(
                "UPDATE economy SET wallet = wallet - ? WHERE user_id = ? AND guild_id = ?",
                (amount, ctx.author.id, ctx.guild.id)
            )
            # Add to target's bounty
            await db.execute(
                "UPDATE economy SET bounty = COALESCE(bounty, 0) + ? WHERE user_id = ? AND guild_id = ?",
                (amount, target.id, ctx.guild.id)
            )
            await db.commit()

        await ctx.send(view=_cv2(
            f"### 🎯 Bounty Placed!\n\n"
            f"> 💸 **Amount:** `{amount:,}` {CURRENCY}\n"
            f"> 🎯 **Target:** {target.mention}\n"
            f"> 🔫 The next person to successfully rob them collects the bounty!",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── TRANSFER (DIRECT PAYMENT) ────────────────────────────────────────── #

    @commands.command(name="pay", aliases=["transfer", "send"])
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def pay(self, ctx, recipient: discord.Member, amount: int):
        """Send ZDollars directly to another user (5% fee)."""
        if recipient.id == ctx.author.id:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> You can't pay yourself!", footer=self._footer(ctx)))
        if recipient.bot:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Can't pay bots!", footer=self._footer(ctx)))
        if amount <= 0:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Error\n\n> Amount must be greater than 0.", footer=self._footer(ctx)))

        data = await get_user(ctx.author.id, ctx.guild.id)
        fee = max(1, int(amount * 0.05))
        total = amount + fee

        loan_amt  = data.get('loan_amount') or 0
        spendable = data['wallet'] - loan_amt  # money owned before the loan

        if loan_amt > 0 and total > spendable:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Loan Restriction\n\n"
                f"> You have an active loan of `{loan_amt:,}` {CURRENCY}.\n"
                f"> You can only spend money you had **before** the loan.\n"
                f"> 💸 **Spendable (incl. 5% fee):** `{max(0, spendable):,}` {CURRENCY}",
                footer=self._footer(ctx)
            ))
        if data['wallet'] < total:
            return await ctx.send(view=_cv2(
                f"### <:crossout:1575858163004088370> Insufficient Funds\n\n"
                f"> You need `{total:,}` {CURRENCY} (amount + 5% fee).\n"
                f"> Wallet: `{data['wallet']:,}` {CURRENCY}",
                footer=self._footer(ctx)
            ))

        await update_wallet(ctx.author.id, ctx.guild.id, -total)
        await update_wallet(recipient.id, ctx.guild.id, amount)

        await ctx.send(view=_cv2(
            f"### 💸 Payment Sent!\n\n"
            f"> ➡️ **To:** {recipient.mention}\n"
            f"> 💰 **Amount:** `{amount:,}` {CURRENCY}\n"
            f"> 🧾 **Fee (5%):** `{fee:,}` {CURRENCY}\n"
            f"> 💳 **Total deducted:** `{total:,}` {CURRENCY}",
            footer=self._footer(ctx), thumbnail_url=ctx.author.display_avatar.url
        ))

    # ─── ECONOMY COMMANDS LIST ────────────────────────────────────────────── #

    @commands.command(name="economy", aliases=["econ", "econhelp"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def economy_help(self, ctx):
        """View all economy management commands."""
        await ctx.send(view=_cv2(
            f"### 💼 AxioN Economy Commands\n"
            f"-# All Economy Management\n\n"
            f"> 💸 **pay** `<@user> <amount>` — Send money (5% fee)\n"
            f"> 🎁 **agive** `<@user> <amount>` — Give money (confirmation + DM)\n"
            f"> 🏦 **loan** `[amount]` — Borrow up to 50,000 {CURRENCY}/day (24h to repay)\n"
            f"> 💳 **repay** — Repay your loan (15% interest)\n"
            f"> 📅 **weekly** — Claim weekly reward (7-day cooldown)\n"
            f"> 📈 **bankinterest** — Collect 2% daily bank interest\n"
            f"> 🛍️ **sell** `<#>` — Sell an animal from inventory\n"
            f"> 📊 **tax** `[@user]` — Check your tax bracket\n"
            f"> 🏧 **taxwithdraw** `<amount>` — Withdraw with tax applied\n"
            f"> 🎯 **bounty** `<@user> <amount>` — Place a bounty on someone\n"
            f"> 🏆 **top** — Richest members (also: `top xp` for XP board)\n"
            f"> 🕵️ **heist** `<bet>` — Plan and execute a heist (1h cooldown)\n\n"
            f"> Use `casino` for gambling games\n"
            f"> Use `jobs` to get a job and earn salary",
            footer=self._footer(ctx)
        ))


async def setup(bot):
    await bot.add_cog(Economy(bot))