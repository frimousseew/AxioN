import discord
from discord.ext import commands
from discord import ui
import aiosqlite
import os
from utils.Tools import *

# Database setup
db_folder = 'db'
db_file = 'anti.db'
db_path = os.path.join(db_folder, db_file)

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    
    # Mentions and plain text must be inside TextDisplay for V2 compatibility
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

class Nightmode(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.initialize_db())
        self.ricky = ['1465650123320066182']
        self.color = 0x1A1818  

    async def initialize_db(self):
        self.db = await aiosqlite.connect(db_path)
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS Nightmode (
                guildId TEXT,
                roleId TEXT,
                adminPermissions INTEGER
            )
        ''')
        await self.db.commit()

    async def is_extra_owner(self, user, guild):
        async with self.db.execute('''
            SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?
        ''', (guild.id, user.id)) as cursor:
            extra_owner = await cursor.fetchone()
        return extra_owner is not None

    @commands.hybrid_group(name="nightmode", help="Manages Nightmode feature", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, commands.BucketType.guild)
    async def nightmode(self, ctx):
        await ctx.send_help(ctx.command)

    @nightmode.command(name="enable", help="Enable Nightmode and strip admin permissions.")
    @blacklist_check()
    @ignore_check()
    async def enable_nightmode(self, ctx):
        is_extra = await self.is_extra_owner(ctx.author, ctx.guild)
        if ctx.author.id != ctx.guild.owner_id and not is_extra and str(ctx.author.id) not in self.ricky:
            return await ctx.reply(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Access Denied",
                "Only Server Owner or Extraowner with a higher role than me can run this command."
            ))

        stripped_roles = []
        for role in ctx.guild.roles:
            if role.permissions.administrator and role < ctx.guild.me.top_role and not role.managed and role != ctx.guild.default_role:
                await self.db.execute('INSERT INTO Nightmode (guildId, roleId, adminPermissions) VALUES (?, ?, ?)',
                                    (str(ctx.guild.id), str(role.id), 1))
                await role.edit(permissions=discord.Permissions.none(), reason='Nightmode ENABLED')
                stripped_roles.append(role.name)
        
        await self.db.commit()

        if not stripped_roles:
            return await ctx.reply(view=v2_msg(
                "Nightmode",
                "No roles with administrator permissions were found that I can manage."
            ))

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Nightmode enabled! Stripped permissions from **{len(stripped_roles)}** roles.",
            author=ctx.author
        ))

    @nightmode.command(name="disable", help="Disable Nightmode and restore permissions.")
    @blacklist_check()
    @ignore_check()
    async def disable_nightmode(self, ctx):
        is_extra = await self.is_extra_owner(ctx.author, ctx.guild)
        if ctx.author.id != ctx.guild.owner_id and not is_extra and str(ctx.author.id) not in self.ricky:
            return await ctx.reply(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Access Denied",
                "Only Server Owner or Extraowner with a higher role than me can run this command."
            ))

        async with self.db.execute('SELECT roleId, adminPermissions FROM Nightmode WHERE guildId = ?', (str(ctx.guild.id),)) as cursor:
            stored_roles = await cursor.fetchall()

        if not stored_roles:
            return await ctx.reply(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Error",
                "Nightmode is not currently enabled for this server."
            ))

        for role_id, admin_permissions in stored_roles:
            role = ctx.guild.get_role(int(role_id))
            if role:
                permissions = discord.Permissions(administrator=bool(admin_permissions))
                await role.edit(permissions=permissions, reason='Nightmode DISABLED')

        await self.db.execute('DELETE FROM Nightmode WHERE guildId = ?', (str(ctx.guild.id),))
        await self.db.commit()

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Success",
            "Nightmode disabled! Restored permissions for all manageable roles.",
            author=ctx.author
        ))

async def setup(bot):
    await bot.add_cog(Nightmode(bot))