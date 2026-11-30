import discord
from discord.ext import commands
from discord import ui
import aiosqlite
import asyncio
from utils.Tools import *

class WarnView(ui.LayoutView):
    def __init__(self, ctx, user, cog, color):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.user = user
        self.cog = cog
        self.color = color

    @ui.button(label="Clear Warns", style=discord.ButtonStyle.gray, emoji="<:delete:1462107077370708108>")
    async def clear_button(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user != self.ctx.author:
            return await interaction.response.send_message("<:hedwig_wrong:1575869075660214303> This session is not for you.", ephemeral=True)

        await self.cog.reset_warns(interaction.guild.id, self.user.id)
        
        # Update UI to Cleared state
        new_view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.green())
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Warnings Cleared\nAll warnings for {self.user.mention} have been removed."),
            accessory=ui.Thumbnail(self.ctx.author.display_avatar.url)
        ))
        new_view.add_item(container)
        await interaction.response.edit_message(view=new_view)

class Warn(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31
        self.db_path = "db/warn.db"
        asyncio.create_task(self.setup())

    async def setup(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS warns (
                    guild_id INTEGER,
                    user_id INTEGER,
                    warns INTEGER,
                    PRIMARY KEY (guild_id, user_id)
                )
            """)
            await db.commit()

    async def add_warn(self, guild_id: int, user_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("INSERT OR IGNORE INTO warns (guild_id, user_id, warns) VALUES (?, ?, 0)", (guild_id, user_id))
            await db.execute("UPDATE warns SET warns = warns + 1 WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            await db.commit()

    async def get_total_warns(self, guild_id: int, user_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT warns FROM warns WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0

    async def reset_warns(self, guild_id: int, user_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE warns SET warns = 0 WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            await db.commit()

    @commands.hybrid_command(name="warn", aliases=["warnuser"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def warn(self, ctx, user: discord.Member, *, reason="No reason provided"):
        
        # --- Hierarchy Checks (V2 Error Style) ---
        if user == ctx.author or user.bot or (user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner):
            view = ui.LayoutView()
            container = ui.Container(accent_color=discord.Color.red())
            container.add_item(ui.Section(
                ui.TextDisplay(content="**Error:** You cannot warn this user due to hierarchy or account type."),
                accessory=ui.Thumbnail(ctx.author.display_avatar.url)
            ))
            view.add_item(container)
            return await ctx.reply(view=view, delete_after=10)

        await self.add_warn(ctx.guild.id, user.id)
        count = await self.get_total_warns(ctx.guild.id, user.id)

        try: await user.send(f"**Notice:** You have been warned in **{ctx.guild.name}** | {reason}")
        except: pass

        # --- Short CV2 Success Layout ---
        view = WarnView(ctx, user, self, self.color)
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Warned\n**<:flame_invite:1575875386393497610> Target:** {user.mention} (Total: `{count}`)\n<:MekoModeration:1575883783956070542> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @commands.hybrid_command(name="clearwarns", aliases=["clearwarn"])
    @blacklist_check()
    @ignore_check()
    @commands.guild_only()
    @commands.has_permissions(moderate_members=True)
    async def clearwarns(self, ctx, user: discord.Member):
        await self.reset_warns(ctx.guild.id, user.id)
        
        # --- Short CV2 Success Layout ---
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Warnings Cleared\nAll history for {user.mention} has been wiped."),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

