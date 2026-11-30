import discord
from discord.ext import commands
import asyncio
import sqlite3
import os

# --- Database Setup ---
if not os.path.exists('db'):
    os.makedirs('db')

class WhitelistDB:
    def __init__(self, db_name):
        self.path = f"db/{db_name}.db"
        self._create_table()

    def _create_table(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS whitelist (user_id INTEGER PRIMARY KEY)")

    def add(self, user_id):
        with sqlite3.connect(self.path) as conn:
            conn.execute("INSERT OR IGNORE INTO whitelist VALUES (?)", (user_id,))

    def remove(self, user_id):
        with sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM whitelist WHERE user_id = ?", (user_id,))

    def get_all(self):
        with sqlite3.connect(self.path) as conn:
            return [row[0] for row in conn.execute("SELECT user_id FROM whitelist").fetchall()]

# Custom check for Server Owner only
def is_guild_owner():
    async def predicate(ctx):
        if ctx.guild is None: return False
        return ctx.author.id == ctx.guild.owner_id
    return commands.check(predicate)

class RoleModeration(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.embed_color = 0x2b2d31
        self.kick_db = WhitelistDB("rolekick")
        self.ban_db = WhitelistDB("roleban")

    # --- RoleKick Group ---
    @commands.group(name="rolekick", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def rolekick_group(self, ctx):
        await ctx.send("Use `rolekick wl @user` to whitelist someone from mass kicks.")

    @rolekick_group.command(name="wl")
    @is_guild_owner() # Strictly Server Owner
    async def rk_wl(self, ctx, user: discord.User):
        self.kick_db.add(user.id)
        embed = discord.Embed(
            description=f"<:Lovebite_Tick:1575858735887159316> Added {user.mention} to **RoleKick** whitelist.", 
            color=0x43b581
        )
        await ctx.send(embed=embed)

    @rolekick_group.command(name="unwl")
    @is_guild_owner() # Strictly Server Owner
    async def rk_unwl(self, ctx, user: discord.User):
        self.kick_db.remove(user.id)
        await ctx.send(f"Removed {user.mention} from RoleKick whitelist.")

    # --- RoleBan Group ---
    @commands.group(name="roleban", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def roleban_group(self, ctx):
        await ctx.send("Use `roleban wl @user` to whitelist someone from mass bans.")

    @roleban_group.command(name="wl")
    @is_guild_owner() # Strictly Server Owner
    async def rb_wl(self, ctx, user: discord.User):
        self.ban_db.add(user.id)
        embed = discord.Embed(
            description=f"<:Lovebite_Tick:1575858735887159316> Added {user.mention} to **RoleBan** whitelist.", 
            color=0x43b581
        )
        await ctx.send(embed=embed)

    @roleban_group.command(name="unwl")
    @is_guild_owner() # Strictly Server Owner
    async def rb_unwl(self, ctx, user: discord.User):
        self.ban_db.remove(user.id)
        await ctx.send(f"Removed {user.mention} from RoleBan whitelist.")

    # --- Execution Commands ---
    @commands.command(name="kickrole")
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(kick_members=True)
    async def kickrole(self, ctx, role: discord.Role):
        wl_ids = self.kick_db.get_all()
        targets = [m for m in role.members if not m.bot and m.id != ctx.author.id and m.id not in wl_ids]
        
        if not targets:
            return await ctx.send(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> No eligible members found.", color=discord.Color.red()))

        confirm_embed = discord.Embed(
            title="<a:WARN:1575859117623353424> Mass Kick Confirmation",
            description=f"Kick **{len(targets)}** members with role {role.mention}?\n\nType `confirm` to proceed.",
            color=0xffcc00
        )
        confirm_msg = await ctx.send(embed=confirm_embed)

        def check(m): return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() == "confirm"
        try:
            await self.bot.wait_for("message", check=check, timeout=30)
        except asyncio.TimeoutError:
            return await confirm_msg.edit(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> **Cancelled.**", color=discord.Color.red()))

        success, failed = 0, 0
        msg = await ctx.send(embed=discord.Embed(description=f"<a:MekoLoading:1575872448988192768> **Processing...**", color=self.embed_color))

        for member in targets:
            try:
                await member.kick(reason=f"Mass kickrole by {ctx.author}")
                success += 1
            except: failed += 1
        
        res = discord.Embed(title="<:hedwig_wrong:1575869075660214303> Kickrole Complete", color=0x43b581)
        res.add_field(name="<:Lovebite_Tick:1575858735887159316> Succeeded", value=f"`{success}`")
        res.add_field(name="<:hedwig_wrong:1575869075660214303> Failed", value=f"`{failed}`")
        await msg.edit(embed=res)

    @commands.command(name="banrole")
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(ban_members=True)
    async def banrole(self, ctx, role: discord.Role):
        wl_ids = self.ban_db.get_all()
        targets = [m for m in role.members if not m.bot and m.id != ctx.author.id and m.id not in wl_ids]

        if not targets:
            return await ctx.send(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> No eligible members found.", color=discord.Color.red()))

        confirm_embed = discord.Embed(
            title="<a:alerta:1471536119509156054> Danger: Mass Ban",
            description=f"Ban **{len(targets)}** members with role {role.mention}?\n\nType `confirm ban` to proceed.",
            color=discord.Color.dark_red()
        )
        confirm_msg = await ctx.send(embed=confirm_embed)

        def check(m): return m.author == ctx.author and m.channel == ctx.channel and m.content.lower() == "confirm ban"
        try:
            await self.bot.wait_for("message", check=check, timeout=30)
        except asyncio.TimeoutError:
            return await confirm_msg.edit(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> **Cancelled.**", color=discord.Color.red()))

        success, failed = 0, 0
        msg = await ctx.send(embed=discord.Embed(description=f"<:banuser:1471536248253317183> **Banning...**", color=self.embed_color))

        for member in targets:
            try:
                await member.ban(reason=f"Mass banrole by {ctx.author}")
                success += 1
            except: failed += 1

        res = discord.Embed(title="<:banuser:1471536248253317183> Banrole Complete", color=discord.Color.red())
        res.add_field(name="<:Lovebite_Tick:1575858735887159316> Banned", value=f"`{success}`")
        res.add_field(name="<:hedwig_wrong:1575869075660214303> Failed", value=f"`{failed}`")
        await msg.edit(embed=res)

async def setup(bot):
    await bot.add_cog(RoleModeration(bot))