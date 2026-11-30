import discord
from discord.ext import commands
import aiosqlite
import asyncio
from discord import ui
from utils.Tools import *

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    
    if content:
        text += f"{content}\n\n"
    if title:
        text += f"### {title}\n"
    text += description
    
    c.add_item(ui.TextDisplay(text))
    
    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))
        
    view.add_item(c)
    return view

class Invcrole(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = 'db/invc.db'
        self.bot.loop.create_task(self.create_table())

    async def create_table(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS vcroles (
                    guild_id INTEGER PRIMARY KEY,
                    role_id INTEGER NOT NULL
                )
            ''')
            await db.commit()

    @commands.group(name='vcrole', help="Vcrole Setup commands", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def vcrole(self, ctx):
        await ctx.send_help(ctx.command)

    @vcrole.command(name='add', help="Adds a role to the vcrole list")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def add(self, ctx, role: discord.Role):
        # SECURITY: Check if the user is trying to assign a role higher than their own
        if ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role:
            return await ctx.reply(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Hierarchy Error",
                "You cannot assign a role that is higher than or equal to your own top role."
            ))

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute('INSERT OR REPLACE INTO vcroles (guild_id, role_id) VALUES (?, ?)', (ctx.guild.id, role.id))
            await db.commit()

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Successfully set {role.mention} as the In-Voice Role for this server.",
            author=ctx.author
        ))

    @vcrole.command(name='remove', help="Removes the role from the vcrole list")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def remove(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute('SELECT role_id FROM vcroles WHERE guild_id = ?', (ctx.guild.id,))
            row = await cursor.fetchone()
            if not row:
                return await ctx.reply(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "No In-Voice Role is currently set."))

            await db.execute('DELETE FROM vcroles WHERE guild_id = ?', (ctx.guild.id,))
            await db.commit()

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Removed",
            "The In-Voice Role configuration has been cleared.",
            author=ctx.author
        ))

    @vcrole.command(name='config', aliases=['settings', 'show'], help="Shows the current vcrole configuration")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def config(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute('SELECT role_id FROM vcroles WHERE guild_id = ?', (ctx.guild.id,)) as cursor:
                row = await cursor.fetchone()

        if not row:
            return await ctx.reply(view=v2_msg("Vcrole Configuration", "There is no In-Voice Role configured for this server."))

        role = ctx.guild.get_role(row[0])
        role_mention = role.mention if role else "`Deleted Role`"
        
        await ctx.reply(view=v2_msg(
            "Vcrole Configuration",
            f"**Current Role:** {role_mention}\n**Status:** Active",
            author=ctx.author
        ))

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        # Check if voice state actually changed (ignore deafen/mute)
        if before.channel == after.channel:
            return

        try:
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute('SELECT role_id FROM vcroles WHERE guild_id = ?', (member.guild.id,)) as cursor:
                    row = await cursor.fetchone()
                    if not row:
                        return

                    role = member.guild.get_role(row[0])
                    if not role:
                        return

                    # Logic: Joined a VC
                    if after.channel and role not in member.roles:
                        await self.add_role_with_retry(member, role, reason="Invc: Joined Voice Channel")
                    
                    # Logic: Left a VC
                    elif not after.channel and role in member.roles:
                        await self.remove_role_with_retry(member, role, reason="Invc: Left Voice Channel")
        except Exception as e:
            print(f"Error in on_voice_state_update: {e}")

    async def add_role_with_retry(self, member, role, reason, retries=3):
        for attempt in range(retries):
            try:
                await member.add_roles(role, reason=reason)
                break
            except discord.Forbidden:
                break 
            except discord.errors.RateLimited as e:
                await asyncio.sleep(e.retry_after)
            except Exception:
                await asyncio.sleep(1)

    async def remove_role_with_retry(self, member, role, reason, retries=3):
        for attempt in range(retries):
            try:
                await member.remove_roles(role, reason=reason)
                break
            except discord.Forbidden:
                break
            except discord.errors.RateLimited as e:
                await asyncio.sleep(e.retry_after)
            except Exception:
                await asyncio.sleep(1)

async def setup(bot):
    await bot.add_cog(Invcrole(bot))