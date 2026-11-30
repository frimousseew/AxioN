from __future__ import annotations
from discord.ext import commands
from discord import *
from discord import ui
import discord
import json
import datetime
import asyncio
import aiosqlite
from typing import Optional
from utils import Paginator, DescriptionEmbedPaginator, FieldPagePaginator, TextPaginator
from utils.Tools import *
from utils.config import OWNER_IDS
from core import Cog, axion, Context
import os
from collections import Counter
from discord.errors import Forbidden

BADGE_URLS = {
    "owner": "https://cdn.discordapp.com/emojis/1471904111510425701.png",
    "staff": "https://cdn.discordapp.com/emojis/1507676135817871390.png",
    "partner": "https://cdn.discordapp.com/emojis/1507676264926937121.png",
    "sponsor": "https://cdn.discordapp.com/emojis/1507680357024006275>.png",
    "friend": "https://cdn.discordapp.com/emojis/1474403811543220426.png",
    "early": "https://cdn.discordapp.com/emojis/1446480218876285019.png",
    "vip": "https://cdn.discordapp.com/emojis/1467067335046336584.png",
    "bug": "https://cdn.discordapp.com/emojis/1462106977197883513.png",
    "manager": "https://cdn.discordapp.com/emojis/1507676917308981309.png",
    "member": "https://cdn.discordapp.com/emojis/1479698872090755174.png"
}

BADGE_NAMES = {
    "owner": "Owner",
    "staff": "Staff",
    "partner": "Partner",
    "sponsor": "Sponsor",
    "friend": "Owner's Friend",
    "early": "Early Supporter",
    "vip": "VIP",
    "bug": "Bug Hunter",
    "manager": "Manager",
    "member": "Member",
    "np": "No Prefix"
}

BADGE_EMOJIS = {
    'owner': '<:MekoOwner:1575881536572629092>',
    'staff': '<a:Discord_Staff_Gift:1575881545791836300>',
    'partner': '<:PartnerServer:1575881552414380142>',
    'sponsor': '<:MekoBoost:1575868512097018000>',
    'friend': '<:Humanity_Friends:1575881568667439164>',
    'early': '<:earlysupporter:1575881576452071525>',
    'vip': '<:vip:1575881582722552011>',
    'bug': '<:OxyTech_bug:1575881590217908287>',
    'manager': '<:management:1575881596614090752>',
    'member': '<:k_memb:1575881603186426157>',
    'np': '<:mpremium:1575882827256561674>'
}

BADGES_DB_PATH = os.path.join('db', 'badges.db')
NP_DB_PATH = os.path.join('db', 'np.db')


async def ensure_badges_db():
    os.makedirs('db', exist_ok=True)
    async with aiosqlite.connect(BADGES_DB_PATH) as db:
        await db.execute('''CREATE TABLE IF NOT EXISTS badges (
            user_id INTEGER PRIMARY KEY,
            owner INTEGER DEFAULT 0,
            staff INTEGER DEFAULT 0,
            partner INTEGER DEFAULT 0,
            sponsor INTEGER DEFAULT 0,
            friend INTEGER DEFAULT 0,
            early INTEGER DEFAULT 0,
            vip INTEGER DEFAULT 0,
            bug INTEGER DEFAULT 0,
            manager INTEGER DEFAULT 0,
            member INTEGER DEFAULT 0
        )''')
        await db.commit()

        # Ensure migration: add manager column if missing (for older DBs)
        async with db.execute("PRAGMA table_info(badges)") as cursor:
            cols = [row[1] for row in await cursor.fetchall()]
        if 'manager' not in cols:
            await db.execute('ALTER TABLE badges ADD COLUMN manager INTEGER DEFAULT 0')
            await db.commit()
        # Ensure migration: add member column if missing (for older DBs)
        if 'member' not in cols:
            await db.execute('ALTER TABLE badges ADD COLUMN member INTEGER DEFAULT 0')
            await db.commit()


async def add_badge_async(user_id: int, badge: str) -> bool:
    async with aiosqlite.connect(BADGES_DB_PATH) as db:
        async with db.execute(f"SELECT {badge} FROM badges WHERE user_id = ?", (user_id,)) as cursor:
            result = await cursor.fetchone()
        if result is None:
            await db.execute(f"INSERT INTO badges (user_id, {badge}) VALUES (?, 1)", (user_id,))
        elif result[0] == 0:
            await db.execute(f"UPDATE badges SET {badge} = 1 WHERE user_id = ?", (user_id,))
        else:
            return False
        await db.commit()
    return True


async def remove_badge_async(user_id: int, badge: str) -> bool:
    async with aiosqlite.connect(BADGES_DB_PATH) as db:
        async with db.execute(f"SELECT {badge} FROM badges WHERE user_id = ?", (user_id,)) as cursor:
            result = await cursor.fetchone()
        if result and result[0] == 1:
            await db.execute(f"UPDATE badges SET {badge} = 0 WHERE user_id = ?", (user_id,))
            await db.commit()
            return True
    return False


async def send_cv2_msg(ctx, title, desc=None, emoji=""):
    v = ui.LayoutView()
    c = ui.Container()
    content = f"### {emoji} {title}".strip()
    if desc:
        content += f"\n{desc}"
    c.add_item(ui.TextDisplay(content))
    v.add_item(c)
    return await ctx.send(view=v)


async def do_removal(ctx, limit, predicate, *, before=None, after=None):
    if limit > 2000:
        return await send_cv2_msg(ctx, "Error", f"Too many messages to search given ({limit}/2000)", emoji="<a:WARN:1575859117623353424>")

    if before is None:
        before = ctx.message
    else:
        before = discord.Object(id=before)

    if after is not None:
        after = discord.Object(id=after)

    try:
        deleted = await ctx.channel.purge(limit=limit, before=before, after=after, check=predicate)
    except discord.Forbidden:
        return await send_cv2_msg(ctx, "Error", "I do not have permissions to delete messages.", emoji="<a:WARN:1575859117623353424>")
    except discord.HTTPException as e:
        return await send_cv2_msg(ctx, "Error", f"{e} (try a smaller search?)", emoji="<a:WARN:1575859117623353424>")

    spammers = Counter(m.author.display_name for m in deleted)
    deleted_count = len(deleted)
    messages = [f'<:Lovebite_Tick:1575858735887159316> | {deleted_count} message{" was" if deleted_count == 1 else "s were"} removed.']
    if deleted_count:
        messages.append("")
        spammers = sorted(spammers.items(), key=lambda t: t[1], reverse=True)
        messages.extend(f"**{name}**: {count}" for name, count in spammers)

    to_send = "\n".join(messages)
    if len(to_send) > 2000:
        await ctx.send(f"<:Lovebite_Tick:1575858735887159316> | Successfully removed {deleted_count} messages.", delete_after=3)
    else:
        await ctx.send(to_send, delete_after=3)


def load_owner_ids():
    return OWNER_IDS


async def is_staff(user, staff_ids):
    return user.id in staff_ids


async def is_owner_or_staff(ctx):
    return await is_staff(ctx.author, ctx.cog.staff) or ctx.author.id in OWNER_IDS


class OwnersPaginator(ui.LayoutView):
    def __init__(self, entries: list[str], author: discord.User):
        super().__init__(timeout=120)
        self.entries = entries
        self.author = author
        self.per_page = 10
        self.current_page = 1
        self.max_pages = max(1, (len(entries) + self.per_page - 1) // self.per_page)

        self.container = ui.Container(accent_color=discord.Color(0x1A1818))
        self.text_display = ui.TextDisplay(self.get_page_content())
        self.container.add_item(self.text_display)

        if self.max_pages > 1:
            self.container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
            self.prev_button = ui.Button(
                label="Previous", style=discord.ButtonStyle.secondary, disabled=True
            )
            self.next_button = ui.Button(
                label="Next", style=discord.ButtonStyle.secondary
            )
            self.prev_button.callback = self.go_prev
            self.next_button.callback = self.go_next
            self.container.add_item(ui.ActionRow(self.prev_button, self.next_button))

        self.add_item(self.container)

    def get_page_content(self) -> str:
        start = (self.current_page - 1) * self.per_page
        page_entries = self.entries[start:start + self.per_page]
        content = "\n".join(page_entries) if page_entries else "No owners are configured."
        return (
            f"## AxioN Owners [{len(self.entries)}]\n\n{content}\n\n"
            f"-# Page {self.current_page}/{self.max_pages} | Requested by {self.author.display_name}"
        )

    async def change_page(self, interaction: discord.Interaction, step: int):
        if interaction.user.id != self.author.id:
            return await interaction.response.send_message(
                "This menu is not for you.", ephemeral=True
            )

        self.current_page = min(max(self.current_page + step, 1), self.max_pages)
        self.text_display.content = self.get_page_content()
        self.prev_button.disabled = self.current_page == 1
        self.next_button.disabled = self.current_page == self.max_pages
        await interaction.response.edit_message(view=self)

    async def go_prev(self, interaction: discord.Interaction):
        await self.change_page(interaction, -1)

    async def go_next(self, interaction: discord.Interaction):
        await self.change_page(interaction, 1)


# ─────────────────────────────────────────────────────────────────────────────
# Owner Cog
# ─────────────────────────────────────────────────────────────────────────────

class Owner(commands.Cog):

    def __init__(self, client):
        self.client = client
        self.staff = set()
        self.np_cache = []
        self.db_path = NP_DB_PATH
        self.stop_tour = False
        self.bot_owner_ids = [1465650123320066182]
        self.client.loop.create_task(self.setup_database())
        self.client.loop.create_task(self.load_staff())

    async def setup_database(self):
        os.makedirs('db', exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS staff (
                    id INTEGER PRIMARY KEY
                )
            ''')
            await db.commit()

    async def load_staff(self):
        await self.client.wait_until_ready()
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute('SELECT id FROM staff') as cursor:
                self.staff = {row[0] for row in await cursor.fetchall()}

    @commands.command(name="staff_add", aliases=["staffadd", "addstaff"])
    @commands.is_owner()
    async def staff_add(self, ctx, user: discord.User):
        if user.id in self.staff:
            await send_cv2_msg(ctx, "Access Denied", f"{user} is already in the staff list.", emoji="<a:WARN:1575859117623353424>")
        else:
            self.staff.add(user.id)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute('INSERT OR IGNORE INTO staff (id) VALUES (?)', (user.id,))
                await db.commit()
            await send_cv2_msg(ctx, "Success", f"Added {user} to the staff list.", emoji="<:Lovebite_Tick:1575858735887159316>")

    @commands.command(name="staff_remove", aliases=["staffremove", "removestaff"])
    @commands.is_owner()
    async def staff_remove(self, ctx, user: discord.User):
        if user.id not in self.staff:
            await send_cv2_msg(ctx, "Access Denied", f"{user} is not in the staff list.", emoji="<a:WARN:1575859117623353424>")
        else:
            self.staff.remove(user.id)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute('DELETE FROM staff WHERE id = ?', (user.id,))
                await db.commit()
            await send_cv2_msg(ctx, "Success", f"Removed {user} from the staff list.", emoji="<:Lovebite_Tick:1575858735887159316>")

    @commands.command(name="staff_list", aliases=["stafflist", "liststaff", "staffs"])
    @commands.is_owner()
    async def staff_list(self, ctx):
        if not self.staff:
            await send_cv2_msg(ctx, "Staff List", "The staff list is currently empty.")
        else:
            member_list = []
            for staff_id in self.staff:
                try:
                    member = await self.client.fetch_user(staff_id)
                    member_list.append(f"{member.name}#{member.discriminator} (ID: {staff_id})")
                except discord.NotFound:
                    member_list.append(f"Unknown User (ID: {staff_id})")
            await send_cv2_msg(ctx, "AxioN Staffs", "\n".join(member_list), emoji="<:Lovebite_Tick:1575858735887159316>")

    @commands.command(name="slist")
    @commands.check(is_owner_or_staff)
    async def _slist(self, ctx):
        servers = sorted(self.client.guilds, key=lambda g: g.member_count, reverse=True)

        PER_PAGE = 10
        total    = len(servers)
        pages    = max(1, (total + PER_PAGE - 1) // PER_PAGE)

        def build_view(page: int) -> discord.ui.LayoutView:
            start  = page * PER_PAGE
            chunk  = servers[start : start + PER_PAGE]

            lv   = discord.ui.LayoutView(timeout=120)
            cont = discord.ui.Container(accent_color=0x1A1818)

            # ── Header ──────────────────────────────────────────────────
            cont.add_item(discord.ui.TextDisplay(
                f"### Guild List of AxioN  [{total}]\n"
                f"-# Page {page + 1} / {pages}"
            ))
            cont.add_item(discord.ui.Separator())

            # ── Entries ──────────────────────────────────────────────────
            lines = []
            for i, g in enumerate(chunk, start=start + 1):
                lines.append(
                    f"`#{i:>3}` **{g.name}**\n"
                    f"-# ID: `{g.id}`  ·  Members: **{g.member_count:,}**"
                )

            cont.add_item(discord.ui.TextDisplay("\n\n".join(lines)))
            cont.add_item(discord.ui.Separator())

            # ── Pagination buttons ────────────────────────────────────────
            prev_btn = discord.ui.Button(
                label="← Prev",
                style=discord.ButtonStyle.secondary,
                custom_id=f"slist_prev_{page}",
                disabled=(page == 0),
            )
            next_btn = discord.ui.Button(
                label="Next →",
                style=discord.ButtonStyle.secondary,
                custom_id=f"slist_next_{page}",
                disabled=(page >= pages - 1),
            )
            cont.add_item(discord.ui.ActionRow(prev_btn, next_btn))

            lv.add_item(cont)
            return lv

        msg = await ctx.send(view=build_view(0))

        # ── Interaction listener ──────────────────────────────────────────
        def check(interaction: discord.Interaction) -> bool:
            return (
                interaction.message
                and interaction.message.id == msg.id
                and interaction.user.id == ctx.author.id
            )

        current_page = 0
        while True:
            try:
                interaction = await self.client.wait_for(
                    "interaction", check=check, timeout=120
                )
            except asyncio.TimeoutError:
                # Disable buttons on timeout
                try:
                    final = build_view(current_page)
                    # Disable all buttons
                    for item in final.children:
                        if isinstance(item, discord.ui.Container):
                            for child in item.children:
                                if isinstance(child, discord.ui.ActionRow):
                                    for btn in child.children:
                                        btn.disabled = True
                    await msg.edit(view=final)
                except Exception:
                    pass
                break

            cid = interaction.data.get("custom_id", "")

            if cid == f"slist_prev_{current_page}" and current_page > 0:
                current_page -= 1
            elif cid == f"slist_next_{current_page}" and current_page < pages - 1:
                current_page += 1
            else:
                await interaction.response.defer()
                continue

            await interaction.response.edit_message(view=build_view(current_page))

    @commands.command(name="mutuals", aliases=["mutual"])
    @commands.is_owner()
    async def mutuals(self, ctx, user: discord.User):
        guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        entries = [
            f"`#{no}` | [{guild.name}](https://discord.com/channels/{guild.id}) - {guild.member_count}"
            for no, guild in enumerate(guilds, start=1)
        ]
        paginator = Paginator(source=DescriptionEmbedPaginator(
            entries=entries, description="",
            title=f"Mutual Guilds of {user.name} [{len(guilds)}]",
            color=0x1A1818, per_page=10), ctx=ctx)
        await paginator.paginate()

    @commands.command(name="getinvite", aliases=["gi", "guildinvite"])
    @commands.is_owner()
    async def getinvite(self, ctx: Context, guild: discord.Guild):
        if not guild:
            return await send_cv2_msg(ctx, "Error", "Invalid server.")
        invite_krskta = guild.me.guild_permissions.create_instant_invite
        try:
            invites = await guild.invites()
            if invites:
                entries = [f"{invite.url} - {invite.uses} uses" for invite in invites]
                paginator = Paginator(source=DescriptionEmbedPaginator(
                    entries=entries, title=f"Active Invites for {guild.name}",
                    description="", per_page=10, color=0xEDE4DF), ctx=ctx)
                await paginator.paginate()
            elif invite_krskta:
                channel = guild.system_channel or next(
                    (ch for ch in guild.text_channels if ch.permissions_for(guild.me).create_instant_invite), None)
                if channel:
                    invite = await channel.create_invite(max_age=86400, max_uses=1)
                    await send_cv2_msg(ctx, "Invite Created", f"Created new invite: {invite.url}")
                else:
                    await send_cv2_msg(ctx, "Error", "No suitable channel found to create an invite.")
            else:
                await send_cv2_msg(ctx, "Error", "Can't create invites. Missing permissions.")
        except discord.Forbidden:
            await send_cv2_msg(ctx, "Error", "Forbidden. Missing permissions to fetch or create invites.")

    @commands.command(name="a.reload")
    @commands.is_owner()
    async def _restart(self, ctx: Context):
        await send_cv2_msg(ctx, "System", "Restarting AxioN...")
        restart_program()

    @commands.command(name="sync")
    @commands.is_owner()
    async def _sync(self, ctx):
        await send_cv2_msg(ctx, "Database", "Syncing configuration files...")
        with open('events.json', 'r') as f:
            data = json.load(f)
        for guild in self.client.guilds:
            if str(guild.id) not in data['guilds']:
                data['guilds'][str(guild.id)] = 'on'
                with open('events.json', 'w') as f:
                    json.dump(data, f, indent=4)
        with open('config.json', 'r') as f:
            data = json.load(f)
        keys_to_remove = [op for op in data["guilds"] if not self.client.get_guild(int(op))]
        for k in keys_to_remove:
            data["guilds"].pop(k)
        with open('config.json', 'w') as f:
            json.dump(data, f, indent=4)

    @commands.command(name="owners")
    @commands.is_owner()
    async def own_list(self, ctx):
        nplist = OWNER_IDS
        npl = [await self.client.fetch_user(nplu) for nplu in nplist]
        npl = sorted(npl, key=lambda nop: nop.created_at)
        entries = [
            f"`#{no}` | [{mem}](https://discord.com/users/{mem.id}) (ID: {mem.id})"
            for no, mem in enumerate(npl, start=1)
        ]
        await ctx.send(view=OwnersPaginator(entries, ctx.author))

    @commands.command()
    @commands.is_owner()
    async def dm(self, ctx, user: discord.User, *, message: str):
        try:
            await user.send(message)
            await send_cv2_msg(ctx, "Success", f"Successfully Sent a DM to **{user}**", emoji="<:Lovebite_Tick:1575858735887159316>")
        except discord.Forbidden:
            await send_cv2_msg(ctx, "Failed", "This user might have DMs blocked or it's a bot account.", emoji="<a:WARN:1575859117623353424>")

    @commands.group()
    @commands.is_owner()
    async def change(self, ctx):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(str(ctx.command))

    @change.command(name="nickname")
    @commands.is_owner()
    async def change_nickname(self, ctx, *, name: str = None):
        try:
            await ctx.guild.me.edit(nick=name)
            if name:
                await send_cv2_msg(ctx, "Success", f"Successfully changed nickname to **{name}**", emoji="<:Lovebite_Tick:1575858735887159316>")
            else:
                await send_cv2_msg(ctx, "Success", "Successfully removed nickname", emoji="<:Lovebite_Tick:1575858735887159316>")
        except Exception as err:
            await send_cv2_msg(ctx, "Error", str(err), emoji="<a:WARN:1575859117623353424>")

    @commands.command(name="ownerban", aliases=["forceban", "dna"])
    @commands.is_owner()
    async def _ownerban(self, ctx: Context, user_id: int, *, reason: str = "No reason provided"):
        member = ctx.guild.get_member(user_id)
        if member:
            try:
                await member.ban(reason=reason)
                await send_cv2_msg(ctx, "Successfully Banned", f"**{member.name}** has been banned.", emoji="<:Lovebite_Tick:1575858735887159316>")
                await ctx.message.delete()
            except discord.Forbidden:
                await send_cv2_msg(ctx, "Error!", f"I do not have permission to ban **{member.name}**.", emoji="<a:WARN:1575859117623353424>")
            except discord.HTTPException:
                await send_cv2_msg(ctx, "Error!", f"An error occurred while banning **{member.name}**.", emoji="<a:WARN:1575859117623353424>")
        else:
            await ctx.send("User not found in this guild.", delete_after=3)
            await ctx.message.delete()

    @commands.command(name="ownerunban", aliases=["forceunban"])
    @commands.is_owner()
    async def _ownerunban(self, ctx: Context, user_id: int, *, reason: str = "No reason provided"):
        user = self.client.get_user(user_id)
        if user:
            try:
                await ctx.guild.unban(user, reason=reason)
                await send_cv2_msg(ctx, "Successfully Unbanned", f"**{user.name}** has been unbanned.", emoji="<:Lovebite_Tick:1575858735887159316>")
            except discord.Forbidden:
                await send_cv2_msg(ctx, "Error!", f"Missing permissions to unban **{user.name}**.", emoji="<a:WARN:1575859117623353424>")
            except discord.HTTPException:
                await send_cv2_msg(ctx, "Error!", f"An error occurred.", emoji="<a:WARN:1575859117623353424>")
        else:
            await send_cv2_msg(ctx, "Error", "User not found.")

    @commands.command(name="globalunban")
    @commands.is_owner()
    async def globalunban(self, ctx: Context, user: discord.User):
        success_guilds, error_guilds = [], []
        for guild in self.client.guilds:
            bans = [b async for b in guild.bans(limit=1000)]
            if any(ban_entry.user.id == user.id for ban_entry in bans):
                try:
                    await guild.unban(user, reason="Global Unban")
                    success_guilds.append(guild.name)
                except (discord.HTTPException, discord.Forbidden):
                    error_guilds.append(guild.name)
        user_mention = f"<@{user.id}> (**{user.name}**)"
        success_message = f"Successfully unbanned {user_mention} from: {', '.join(success_guilds)}" if success_guilds else "No guilds unbanned."
        error_message = f"Failed in: {', '.join(error_guilds)}" if error_guilds else "No errors."
        await send_cv2_msg(ctx, "Global Unban Results", f"{success_message}\n\n{error_message}")

    @commands.command(name="guildban")
    @commands.is_owner()
    async def guildban(self, ctx: Context, guild_id: int, user_id: int, *, reason: str = "No reason provided"):
        guild = self.client.get_guild(guild_id)
        if not guild:
            return await send_cv2_msg(ctx, "Error", "Bot is not present in the specified guild.")
        member = guild.get_member(user_id)
        if member:
            try:
                await guild.ban(member, reason=reason)
                await send_cv2_msg(ctx, "Success", f"Banned **{member.name}** from {guild.name}.")
            except discord.Forbidden:
                await send_cv2_msg(ctx, "Error", f"Missing permissions.")
            except discord.HTTPException as e:
                await send_cv2_msg(ctx, "Error", str(e))
        else:
            await send_cv2_msg(ctx, "Error", f"User not found in {guild.name}.")

    @commands.command(name="guildunban")
    @commands.is_owner()
    async def guildunban(self, ctx: Context, guild_id: int, user_id: int, *, reason: str = "No reason provided"):
        guild = self.client.get_guild(guild_id)
        if not guild:
            return await send_cv2_msg(ctx, "Error", "Bot is not present in the specified guild.")
        try:
            user = await self.client.fetch_user(user_id)
        except discord.NotFound:
            return await send_cv2_msg(ctx, "Error", f"User with ID {user_id} not found.")
        try:
            await guild.unban(user, reason=reason)
            await send_cv2_msg(ctx, "Success", f"Unbanned user ID {user_id} from {guild.name}.")
        except discord.Forbidden:
            await send_cv2_msg(ctx, "Error", "Missing permissions.")
        except discord.HTTPException as e:
            await send_cv2_msg(ctx, "Error", str(e))

    @commands.command(name="leaveguild", aliases=["leavesv"])
    @commands.is_owner()
    async def leave_guild(self, ctx, guild_id: int):
        guild = self.client.get_guild(guild_id)
        if guild is None:
            return await send_cv2_msg(ctx, "Error", f"Guild with ID {guild_id} not found.")
        await guild.leave()
        await send_cv2_msg(ctx, "Left Guild", f"Successfully left: {guild.name} ({guild.id})")

    @commands.command(name="guildinfo")
    @commands.check(is_owner_or_staff)
    async def guild_info(self, ctx, guild_id: int):
        guild = self.client.get_guild(guild_id)
        if guild is None:
            return await send_cv2_msg(ctx, "Error", f"Guild with ID {guild_id} not found.")
        v = ui.LayoutView()
        c = ui.Container()
        thumb_url = guild.icon.url if guild.icon else ctx.author.display_avatar.url
        sec = ui.Section(ui.TextDisplay(f"### {guild.name}"), accessory=ui.Thumbnail(thumb_url))
        c.add_item(sec)
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        info = (
            f"**Guild ID:** `{guild.id}`\n"
            f"**Owner:** {str(guild.owner)}\n"
            f"**Member Count:** {guild.member_count}\n"
            f"**Channels:** {len(guild.text_channels)} Text | {len(guild.voice_channels)} Voice\n"
            f"**Roles:** {len(guild.roles)}\n"
            f"**Created At:** {guild.created_at.strftime('%Y-%m-%d %H:%M:%S')}"
        )
        c.add_item(ui.TextDisplay(info))
        v.add_item(c)
        await ctx.send(view=v)

    @commands.command()
    @commands.is_owner()
    async def servertour(self, ctx, time_in_seconds: int, member: discord.Member):
        guild = ctx.guild
        if time_in_seconds > 3600:
            return await send_cv2_msg(ctx, "Error", "Time cannot be greater than 3600 seconds.")
        if not member.voice:
            return await send_cv2_msg(ctx, "Error", f"{member.display_name} is not in a voice channel.")
        voice_channels = [ch for ch in guild.voice_channels if ch.permissions_for(guild.me).move_members]
        if len(voice_channels) < 2:
            return await send_cv2_msg(ctx, "Error", "Not enough voice channels.")
        self.stop_tour = False

        class StopTourView(ui.LayoutView):
            def __init__(self, outer_self, timeout):
                super().__init__(timeout=timeout)
                self.outer_self = outer_self
                c = ui.Container()
                c.add_item(ui.TextDisplay(f"Started moving {member.display_name} for {time_in_seconds} seconds."))
                self.add_item(c)
                row = ui.ActionRow()
                btn = ui.Button(label="Stop", style=discord.ButtonStyle.danger)

                async def stop_cb(it: discord.Interaction):
                    if it.user.id not in self.outer_self.bot_owner_ids:
                        return await it.response.send_message("Only the bot owner can stop this.", ephemeral=True)
                    self.outer_self.stop_tour = True
                    await it.response.send_message("Server tour stopped.", ephemeral=True)
                    self.stop()

                btn.callback = stop_cb
                row.add_item(btn)
                self.add_item(row)

        await ctx.send(view=StopTourView(self, time_in_seconds))
        end_time = asyncio.get_event_loop().time() + time_in_seconds
        while asyncio.get_event_loop().time() < end_time and not self.stop_tour:
            for ch in voice_channels:
                if self.stop_tour:
                    return await send_cv2_msg(ctx, "Server Tour", "Tour manually stopped.")
                if not member.voice:
                    return await send_cv2_msg(ctx, "Server Tour Ended", f"{member.display_name} left the voice channel.")
                try:
                    await member.move_to(ch)
                    await asyncio.sleep(5)
                except Forbidden:
                    return await send_cv2_msg(ctx, "Error", f"Missing permissions to move {member.display_name}.")
                except Exception as e:
                    return await send_cv2_msg(ctx, "Error", str(e))
        if not self.stop_tour:
            await send_cv2_msg(ctx, "Finished", f"Finished moving {member.display_name}.")

    @commands.group(name="badge", aliases=["bdg"])
    @commands.check(is_owner_or_staff)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def badge(self, ctx):
        if ctx.invoked_subcommand is None:
            await send_cv2_msg(ctx, "Error", "Invalid `badge` command. Use `add` or `remove`.")

    @badge.command(name="list", aliases=["ls"])
    @commands.check(is_owner_or_staff)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def badge_list(self, ctx):
        badge_order = ['owner', 'staff', 'partner', 'sponsor', 'friend', 'early', 'vip', 'bug', 'manager', 'member', 'np']
        entries = [f"{BADGE_EMOJIS.get(k, '<:Lovebite_Tick:1575858735887159316>')} {BADGE_NAMES.get(k, k.title())} (`{k}`)" for k in badge_order]
        view = ui.LayoutView()
        c = ui.Container()
        c.add_item(ui.TextDisplay("### AxioN Badges\n" + "\n".join(entries)))
        view.add_item(c)
        await ctx.send(view=view)

    @badge.command(name="add")
    @commands.check(is_owner_or_staff)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def badge_add(self, ctx, member: discord.Member, badge: str):
        badge = badge.lower()
        user_id = member.id
        valid_badges = list(BADGE_URLS.keys()) + ['bug']
        if badge not in valid_badges and badge != 'all':
            return await send_cv2_msg(ctx, "Error", f"Invalid badge: `{badge}`")
        if badge == 'all':
            for b in valid_badges:
                await add_badge_async(user_id, b)
            await send_cv2_msg(ctx, "Badges Added", f"All badges added to {member.mention}.")
        else:
            success = await add_badge_async(user_id, badge)
            if success:
                await send_cv2_msg(ctx, "Badge Added", f"Badge `{badge}` added to {member.mention}.")
            else:
                await send_cv2_msg(ctx, "Information", f"{member.mention} already has the badge `{badge}`.")

    @badge.command(name="remove")
    @commands.check(is_owner_or_staff)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def badge_remove(self, ctx, member: discord.Member, badge: str):
        badge = badge.lower()
        user_id = member.id
        valid_badges = list(BADGE_URLS.keys()) + ['bug']
        if badge not in valid_badges and badge != 'all':
            return await send_cv2_msg(ctx, "Error", f"Invalid badge: `{badge}`")
        if badge == 'all':
            for b in valid_badges:
                await remove_badge_async(user_id, b)
            await send_cv2_msg(ctx, "Badges Removed", f"All badges removed from {member.mention}.")
        else:
            success = await remove_badge_async(user_id, badge)
            if success:
                await send_cv2_msg(ctx, "Badge Removed", f"Badge `{badge}` removed from {member.mention}.")
            else:
                await send_cv2_msg(ctx, "Information", f"{member.mention} does not have the badge `{badge}`.")

    @commands.command(name="forcepurgebots", aliases=["fpb"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.is_owner()
    @commands.bot_has_permissions(manage_messages=True)
    async def _purgebot(self, ctx, prefix=None, search=100):
        await ctx.message.delete()
        def predicate(m):
            return (m.webhook_id is None and m.author.bot) or (prefix and m.content.startswith(prefix))
        await do_removal(ctx, search, predicate)

    @commands.command(name="forcepurgeuser", aliases=["fpu"])
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.is_owner()
    @commands.bot_has_permissions(manage_messages=True)
    async def purguser(self, ctx, member: discord.Member, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: e.author == member)


# ─────────────────────────────────────────────────────────────────────────────
# Badges Cog
# ─────────────────────────────────────────────────────────────────────────────

class Badges(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = BADGES_DB_PATH
        self.bot.loop.create_task(self.setup_database())

    async def setup_database(self):
        await ensure_badges_db()

    @commands.hybrid_command(name='profile', aliases=['pr'])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def profile(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = member.id

        # ── Load custom badges from DB ────────────────────────────────────────
        badges_db = {k: 0 for k in list(BADGE_URLS.keys())}
        try:
                async with aiosqlite.connect(self.db_path) as db:
                    async with db.execute(
                        "SELECT owner, staff, partner, sponsor, friend, early, vip, bug, manager, member FROM badges WHERE user_id = ?",
                        (user_id,)
                    ) as cursor:
                        row = await cursor.fetchone()
                        if row:
                            badges_db = {
                                'owner': row[0], 'staff': row[1], 'partner': row[2],
                                'sponsor': row[3], 'friend': row[4], 'early': row[5],
                                'vip': row[6], 'bug': row[7], 'manager': row[8], 'member': row[9]
                            }
        except Exception as e:
            return await send_cv2_msg(ctx, "Error", f"Failed to load badges: {str(e)}")

        # ── Discord public flags badges ───────────────────────────────────────
        user_flags = member.public_flags
        user_badges = []

        if user_flags.hypesquad:
            user_badges.append("<:75105orangehypesquad:1446480490659057786> HypeSquad Events Member")
        if user_flags.hypesquad_balance:
            user_badges.append("<:33499hypesquadbalance:1446480306839486524> House Balance Member")
        if user_flags.hypesquad_bravery:
            user_badges.append("<:4871hypesquadbravery:1446480601422106694> House Bravery Member")
        if user_flags.hypesquad_brilliance:
            user_badges.append("<:2480hypesquadbrilliance:1446480243530403880> House Brilliance Member")
        if user_flags.early_supporter:
            user_badges.append("<:EarlySupporter:1459000379420315844> Early Supporter")
        if user_flags.active_developer:
            user_badges.append("<:7011activedeveloperbadge:1446480162798698518> Active Developer")
        if user_flags.verified_bot_developer:
            user_badges.append("<:276444developer:1446480186702041229> Verified Bot Developer")
        if user_flags.discord_certified_moderator:
            user_badges.append("Moderators Program Alumni")
        if user_flags.staff:
            user_badges.append("<:Staff:1446481106697322527> Discord Employee")
        if user_flags.partner:
            user_badges.append("<:Partnered_Server_Owner73:1446481082173096007> Partnered Server Owner")
        if user_flags.bug_hunter:
            user_badges.append("Bug Hunter Level 1")
        if user_flags.bug_hunter_level_2:
            user_badges.append("Bug Hunter Level 2")
        if user_flags.verified_bot:
            user_badges.append("<:aira_verified_app:1507649224337002586> Verified Bot")
        if user_flags.early_verified_bot_developer:
            user_badges.append("Early Verified Bot Developer")
        if user_flags.system:
            user_badges.append("System User")
        if user_flags.team_user:
            user_badges.append("👷 User is a Team")
        if user_flags.spammer:
            user_badges.append("Marked as Spammer")

        # ── Nitro / Booster check ─────────────────────────────────────────────
        try:
            fetched_user = await self.bot.fetch_user(member.id)
            if not member.bot:
                if fetched_user.banner or (fetched_user.avatar and fetched_user.avatar.is_animated()):
                    user_badges.append("<:Nitro:1508015683643113502> Nitro Subscriber")
                for guild in self.bot.guilds:
                    m = guild.get_member(member.id)
                    if m and m in guild.premium_subscribers:
                        user_badges.append("<:Nitrobooster:1508015688294596620> Server Booster")
                        break
        except Exception:
            pass

        # ── Custom bot badges ─────────────────────────────────────────────────
        badge_emojis = {
            'owner': '<:MekoOwner:1575881536572629092>',
            'staff': '<a:Discord_Staff_Gift:1575881545791836300>',
            'partner': '<:PartnerServer:1575881552414380142>',
            'sponsor': '<:MekoBoost:1575868512097018000>',
            'friend': '<:Humanity_Friends:1575881568667439164>',
            'early': '<:earlysupporter:1575881576452071525>',
            'vip': '<:vip:1575881582722552011>',
            'bug': '<:OxyTech_bug:1575881590217908287>',
            'manager': '<:management:1575881596614090752>',
            'member': '<:k_memb:1575881603186426157>'
        }

        custom_badges = [
            f"{badge_emojis.get(k, '<:Lovebite_Tick:1575858735887159316>')} {BADGE_NAMES[k]}"
            for k in ['owner', 'staff', 'partner', 'sponsor', 'friend', 'early', 'vip', 'bug', 'manager', 'member']
            if badges_db.get(k, 0) == 1
        ]

        # Check No Prefix (NP) status and add NP badge if active
        try:
            async with aiosqlite.connect(NP_DB_PATH) as npdb:
                async with npdb.execute("SELECT expiry_time, enabled FROM np WHERE id = ?", (user_id,)) as cur:
                    np_row = await cur.fetchone()
            np_active = False
            if np_row and (len(np_row) >= 2 and np_row[1] == 1):
                expiry = np_row[0]
                if expiry is None:
                    np_active = True
                else:
                    try:
                        exp_dt = datetime.datetime.fromisoformat(expiry)
                        if exp_dt > datetime.datetime.utcnow():
                            np_active = True
                    except Exception:
                        pass
            if np_active:
                custom_badges.append('<:mpremium:1575882827256561674> No Prefix')
        except Exception:
            pass

        user_badges_str = "\n".join(user_badges) if user_badges else "None"
        custom_badges_str = "\n".join(custom_badges) if custom_badges else "None"

        # ── Build V2 Layout ───────────────────────────────────────────────────
        v = ui.LayoutView(timeout=180)
        c = ui.Container()

        sec = ui.Section(ui.TextDisplay(f"### {member.display_name}'s Profile"), accessory=ui.Thumbnail(member.display_avatar.url))
        c.add_item(sec)

        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        joined_text = "N/A"
        if getattr(member, 'joined_at', None):
            joined_text = f"<t:{int(member.joined_at.timestamp())}:R>"

        info_text = (
            f"**User ID:** {member.id}\n"
            f"**Account Created:** <t:{int(member.created_at.timestamp())}:R>\n"
            f"**Joined Server:** {joined_text}"
        )
        c.add_item(ui.TextDisplay(info_text))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"### Discord Badges\n{user_badges_str}"))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"### AxioN Badges\n{custom_badges_str}"))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {ctx.author.display_name} "))

        v.add_item(c)
        await ctx.reply(view=v, mention_author=False)

    @commands.command(name="badges")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def badges(self, ctx, member: discord.Member = None):
        await Badges.profile.callback(self, ctx, member)


# ─────────────────────────────────────────────────────────────────────────────
# Setup
# ─────────────────────────────────────────────────────────────────────────────

async def setup(client):
    await client.add_cog(Owner(client))
    await client.add_cog(Badges(client))