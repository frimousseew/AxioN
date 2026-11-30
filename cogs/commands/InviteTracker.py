import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
import aiosqlite

INVITE_DB = "db/invite.db"


class Tracking(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.invites = {}

    # ─────────────────────────── HELPERS ─────────────────────────── #

    def _container(self, section: Section, footer: str = "-#  AxioN Development ") -> Container:
        return Container(
            section,
            Separator(),
            TextDisplay(footer)
        )

    def _send_view(self, container: Container) -> LayoutView:
        view = LayoutView(timeout=None)
        view.add_item(container)
        return view

    async def ensure_tables(self, guild_id):
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f'''
                CREATE TABLE IF NOT EXISTS invites_{guild_id} (
                    user_id INTEGER PRIMARY KEY,
                    total INTEGER DEFAULT 0,
                    fake INTEGER DEFAULT 0,
                    left INTEGER DEFAULT 0,
                    rejoin INTEGER DEFAULT 0
                )
            ''')
            await db.execute('''
                CREATE TABLE IF NOT EXISTS logging (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER
                )
            ''')
            await db.commit()

    # ─────────────────────────── EVENTS ─────────────────────────── #

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            try:
                self.invites[guild.id] = await guild.invites()
            except discord.Forbidden:
                print(f"Missing Permissions in {guild.name}")

    @commands.Cog.listener()
    async def on_invite_create(self, invite):
        self.invites[invite.guild.id] = await invite.guild.invites()

    @commands.Cog.listener()
    async def on_invite_delete(self, invite):
        self.invites[invite.guild.id] = await invite.guild.invites()

    @commands.Cog.listener()
    async def on_member_join(self, member):
        guild = member.guild
        await self.ensure_tables(guild.id)

        invites_before = self.invites.get(guild.id, [])
        invites_after = await guild.invites()

        inviter = None
        for invite in invites_after:
            for old_invite in invites_before:
                if invite.code == old_invite.code and invite.uses > old_invite.uses:
                    inviter = invite.inviter
                    break
            if inviter:
                break

        self.invites[guild.id] = invites_after

        async with aiosqlite.connect(INVITE_DB) as db:
            if inviter:
                async with db.execute(f"SELECT user_id FROM invites_{guild.id} WHERE user_id = ?", (member.id,)) as cursor:
                    user_row = await cursor.fetchone()
                if user_row:
                    await db.execute(f"UPDATE invites_{guild.id} SET rejoin = rejoin + 1 WHERE user_id = ?", (inviter.id,))
                else:
                    await db.execute(f"INSERT OR IGNORE INTO invites_{guild.id} (user_id) VALUES (?)", (inviter.id,))
                    await db.execute(f"UPDATE invites_{guild.id} SET total = total + 1 WHERE user_id = ?", (inviter.id,))
            await db.commit()

            async with db.execute("SELECT channel_id FROM logging WHERE guild_id = ?", (guild.id,)) as cursor:
                log_row = await cursor.fetchone()

        log_channel = guild.get_channel(log_row[0]) if log_row else None
        if log_channel:
            total = await self.get_total_invites(guild.id, inviter.id) if inviter else 0
            msg = (
                f"{member.mention} joined **{guild.name}**, invited by "
                f"**{inviter.name if inviter else 'Unknown'}** — they now have **{total}** invites."
            )
            await log_channel.send(msg)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        guild = member.guild
        await self.ensure_tables(guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"UPDATE invites_{guild.id} SET left = left + 1 WHERE user_id = ?", (member.id,))
            await db.commit()

    async def get_total_invites(self, guild_id, user_id):
        async with aiosqlite.connect(INVITE_DB) as db:
            async with db.execute(f"SELECT total FROM invites_{guild_id} WHERE user_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0

    # ─────────────────────────── COMMANDS ─────────────────────────── #

    @commands.command(aliases=["i"])
    async def invites(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        await self.ensure_tables(ctx.guild.id)

        async with aiosqlite.connect(INVITE_DB) as db:
            async with db.execute(
                f"SELECT total, fake, left, rejoin FROM invites_{ctx.guild.id} WHERE user_id = ?",
                (member.id,)
            ) as cursor:
                row = await cursor.fetchone()

        if row:
            total, fake, left, rejoin = row
            real = total - fake - left - rejoin
        else:
            total = fake = left = rejoin = real = 0

        section = Section(
            TextDisplay(
                f"###  Invite Stats — {member.display_name}\n"
                f"-# Invite breakdown for this server\n\n"
                f"> <:flame_invite:1575875386393497610> **Total Invites:** `{total}`\n"
                f"> <:Lovebite_Tick:1575858735887159316> **Real:** `{real}`\n"
                f"> <:crossout:1575858163004088370> **Fake:** `{fake}`\n"
                f"> <:welc:1188198497120423957> **Left:** `{left}`\n"
                f"> <:welcome:1575875741751578696> **Rejoins:** `{rejoin}`"
            ),
            accessory=Thumbnail(
                media=discord.UnfurledMediaItem(
                    url=member.avatar.url if member.avatar else member.default_avatar.url
                ),
                description="Member Avatar"
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["rmi"])
    async def resetmyinvites(self, ctx):
        """Reset the caller's invite record in this server."""
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"DELETE FROM invites_{ctx.guild.id} WHERE user_id = ?", (ctx.author.id,))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invites Reset\n"
                f"-# Personal action\n\n"
                f"> <:crossout:1575858163004088370> {ctx.author.mention}, your invite data has been reset."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["addinvs"])
    @commands.has_permissions(administrator=True)
    async def addinvites(self, ctx, member: discord.Member, amount: int):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"INSERT OR IGNORE INTO invites_{ctx.guild.id} (user_id) VALUES (?)", (member.id,))
            await db.execute(f"UPDATE invites_{ctx.guild.id} SET total = total + ? WHERE user_id = ?", (amount, member.id))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invites Updated\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Added **{amount}** invites to {member.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["removeinvites","delinvites", "rinvites"])
    @commands.has_permissions(administrator=True)
    async def deductinvites(self, ctx, member: discord.Member, amount: str):
        await self.ensure_tables(ctx.guild.id)

        if amount.lower() == "all":
            async with aiosqlite.connect(INVITE_DB) as db:
                await db.execute(f"INSERT OR IGNORE INTO invites_{ctx.guild.id} (user_id) VALUES (?)", (member.id,))
                await db.execute(f"UPDATE invites_{ctx.guild.id} SET total = 0 WHERE user_id = ?", (member.id,))
                await db.commit()

            section = Section(
                TextDisplay(
                    f"###  Invites Reset\n"
                    f"-# Administrator action\n\n"
                    f"> <:crossout:1575858163004088370> Reset all invites for {member.mention}."
                ),
                id=1
            )
            return await ctx.send(view=self._send_view(self._container(section)))

        try:
            amount_value = int(amount)
        except ValueError:
            return await ctx.send("<:crossout:1575858163004088370> Amount must be a number or `all`.")

        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"INSERT OR IGNORE INTO invites_{ctx.guild.id} (user_id) VALUES (?)", (member.id,))
            await db.execute(f"UPDATE invites_{ctx.guild.id} SET total = MAX(total - ?, 0) WHERE user_id = ?", (amount_value, member.id))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invites Deducted\n"
                f"-# Administrator action\n\n"
                f"> <:crossout:1575858163004088370> Removed **{amount_value}** invites from {member.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["setinvs"])
    @commands.has_permissions(administrator=True)
    async def setinvites(self, ctx, member: discord.Member, amount: int):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(
                f"INSERT OR REPLACE INTO invites_{ctx.guild.id} (user_id, total) VALUES (?, ?)",
                (member.id, amount)
            )
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invites Set\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Set invites of {member.mention} to **{amount}**."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["addfake"])
    @commands.has_permissions(administrator=True)
    async def fakeinvites(self, ctx, member: discord.Member, amount: int):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"INSERT OR IGNORE INTO invites_{ctx.guild.id} (user_id) VALUES (?)", (member.id,))
            await db.execute(f"UPDATE invites_{ctx.guild.id} SET fake = fake + ? WHERE user_id = ?", (amount, member.id))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Fake Invites Updated\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Added **{amount}** fake invites to {member.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["setfake"])
    @commands.has_permissions(administrator=True)
    async def setfakeinvites(self, ctx, member: discord.Member, amount: int):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"INSERT OR IGNORE INTO invites_{ctx.guild.id} (user_id) VALUES (?)", (member.id,))
            await db.execute(f"UPDATE invites_{ctx.guild.id} SET fake = ? WHERE user_id = ?", (amount, member.id))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Fake Invites Set\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Set fake invites of {member.mention} to **{amount}**."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["resetfake"])
    @commands.has_permissions(administrator=True)
    async def resetfakeinvites(self, ctx, member: discord.Member):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"UPDATE invites_{ctx.guild.id} SET fake = 0 WHERE user_id = ?", (member.id,))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Fake Invites Reset\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Reset fake invites for {member.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["resetinvs"])
    @commands.has_permissions(administrator=True)
    async def resetinvites(self, ctx, member: discord.Member):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(f"DELETE FROM invites_{ctx.guild.id} WHERE user_id = ?", (member.id,))
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invites Reset\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Reset all invites for {member.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["invlb"])
    async def invitesleaderboard(self, ctx):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            async with db.execute(
                f"SELECT user_id, total FROM invites_{ctx.guild.id} ORDER BY total DESC LIMIT 10"
            ) as cursor:
                data = await cursor.fetchall()

        if not data:
            section = Section(
                TextDisplay(
                    f"###  Invite Leaderboard\n"
                    f"-# No invite data found for this server.\n\n"
                    f"> <:crossout:1575858163004088370> No invites have been tracked yet."
                ),
                id=1
            )
        else:
            rows = ""
            for idx, (user_id, total) in enumerate(data, start=1):
                user = ctx.guild.get_member(user_id)
                name = user.name if user else f"Left User ({user_id})"
                medal = ["🥇", "🥈", "🥉"][idx - 1] if idx <= 3 else f"`#{idx}`"
                rows += f"> {medal} **{name}** — `{total}` invites\n"

            section = Section(
                TextDisplay(
                    f"###  Invite Leaderboard\n"
                    f"-# Top inviters in **{ctx.guild.name}**\n\n"
                    f"{rows}"
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=ctx.guild.icon.url if ctx.guild.icon else self.bot.user.display_avatar.url),
                    description="Server Icon"
                ),
                id=1
            )

        await ctx.send(view=self._send_view(self._container(section)))

    @commands.command(aliases=["invlog"])
    @commands.has_permissions(administrator=True)
    async def invitelogging(self, ctx, channel: discord.TextChannel):
        await self.ensure_tables(ctx.guild.id)
        async with aiosqlite.connect(INVITE_DB) as db:
            await db.execute(
                "INSERT OR REPLACE INTO logging (guild_id, channel_id) VALUES (?, ?)",
                (ctx.guild.id, channel.id)
            )
            await db.commit()

        section = Section(
            TextDisplay(
                f"###  Invite Logging Enabled\n"
                f"-# Administrator action\n\n"
                f"> <:Lovebite_Tick:1575858735887159316> Invite logs will now be sent to {channel.mention}."
            ),
            id=1
        )
        await ctx.send(view=self._send_view(self._container(section)))


async def setup(bot):
    await bot.add_cog(Tracking(bot))