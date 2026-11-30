import discord
from discord.ext import commands
import aiosqlite
from discord import ui
from utils import Paginator, DescriptionEmbedPaginator # Keeping imports for compatibility if needed elsewhere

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

# ─── V2 Paginator for Blacklist ──────────────────────────────────────────────
class V2Paginator(ui.LayoutView):
    def __init__(self, entries: list[str], title: str, author: discord.User):
        super().__init__(timeout=120)
        self.entries = entries
        self.title = title
        self.author = author
        self.per_page = 10
        self.current_page = 1
        self.max_pages = max(1, (len(entries) + self.per_page - 1) // self.per_page)

        self.container = ui.Container()
        self.text_display = ui.TextDisplay(self.get_page_content())
        self.container.add_item(self.text_display)
        self.container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        self.prev_btn = ui.Button(label="Previous", style=discord.ButtonStyle.secondary, disabled=True)
        self.next_btn = ui.Button(label="Next", style=discord.ButtonStyle.secondary, disabled=self.max_pages <= 1)
        self.prev_btn.callback = self.go_prev
        self.next_btn.callback = self.go_next

        self.container.add_item(ui.ActionRow(self.prev_btn, self.next_btn))
        self.add_item(self.container)

    def get_page_content(self):
        start = (self.current_page - 1) * self.per_page
        page_entries = self.entries[start:start + self.per_page]
        return f"### {self.title} ({self.current_page}/{self.max_pages})\n\n" + "\n".join(page_entries)

    async def update_view(self, interaction: discord.Interaction):
        if interaction.user != self.author:
            return await interaction.response.send_message("This menu is not for you.", ephemeral=True)
        self.prev_btn.disabled = self.current_page == 1
        self.next_btn.disabled = self.current_page == self.max_pages
        self.text_display.text = self.get_page_content()
        await interaction.response.edit_message(view=self)

    async def go_prev(self, interaction: discord.Interaction):
        self.current_page -= 1
        await self.update_view(interaction)

    async def go_next(self, interaction: discord.Interaction):
        self.current_page += 1
        await self.update_view(interaction)

class Block(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.set_db())

    async def set_db(self):
        async with aiosqlite.connect('db/block.db') as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS user_blacklist (
                    user_id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            await db.execute('''
                CREATE TABLE IF NOT EXISTS guild_blacklist (
                    guild_id INTEGER PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            await db.commit()

    @commands.group(name="blacklist", aliases=["bl"], invoke_without_command=True)
    @commands.is_owner()
    async def blacklist(self, ctx):
        await ctx.send_help(ctx.command)

    @blacklist.group(name="user", invoke_without_command=True)
    @commands.is_owner()
    async def user(self, ctx):
        await ctx.send_help(ctx.command)

    @user.command(name="add")
    @commands.is_owner()
    async def add_user(self, ctx, user: discord.User):
        async with aiosqlite.connect('db/block.db') as db:
            try:
                await db.execute('INSERT INTO user_blacklist (user_id) VALUES (?)', (user.id,))
                await db.commit()
                await ctx.reply(view=v2_msg(
                    "<:Lovebite_Tick:1575858735887159316> Success", 
                    f"Successfully blacklisted **{user}** ({user.id}).",
                    author=ctx.author
                ))
            except aiosqlite.IntegrityError:
                await ctx.reply(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", f"**{user}** is already blacklisted."))

    @user.command(name="remove")
    @commands.is_owner()
    async def remove_user(self, ctx, user: discord.User):
        async with aiosqlite.connect('db/block.db') as db:
            cursor = await db.execute('DELETE FROM user_blacklist WHERE user_id = ?', (user.id,))
            await db.commit()
            if cursor.rowcount == 0:
                return await ctx.reply(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", f"**{user}** is not in the blacklist."))
        
        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Removed", 
            f"Successfully removed **{user}** from the blacklist.",
            author=ctx.author
        ))

    @user.command(name="show", aliases=["list"])
    @commands.is_owner()
    async def show_users(self, ctx):
        async with aiosqlite.connect('db/block.db') as db:
            async with db.execute('SELECT user_id FROM user_blacklist') as cursor:
                rows = await cursor.fetchall()
        
        if not rows:
            return await ctx.reply(view=v2_msg("Blacklist", "There are no blacklisted users."))

        entries = [f"**{i+1}.** <@{row[0]}> (`{row[0]}`)" for i, row in enumerate(rows)]
        await ctx.reply(view=V2Paginator(entries, "Blacklisted Users", ctx.author))

    @blacklist.group(name="guild", invoke_without_command=True)
    @commands.is_owner()
    async def guild(self, ctx):
        await ctx.send_help(ctx.command)

    @guild.command(name="add")
    @commands.is_owner()
    async def add_guild(self, ctx, guild_id: int):
        async with aiosqlite.connect('db/block.db') as db:
            try:
                await db.execute('INSERT INTO guild_blacklist (guild_id) VALUES (?)', (guild_id,))
                await db.commit()
                await ctx.reply(view=v2_msg(
                    "<:Lovebite_Tick:1575858735887159316> Success", 
                    f"Successfully blacklisted Guild ID: `{guild_id}`.",
                    author=ctx.author
                ))
            except aiosqlite.IntegrityError:
                await ctx.reply(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "This guild is already blacklisted."))

    @guild.command(name="remove")
    @commands.is_owner()
    async def remove_guild(self, ctx, guild_id: int):
        async with aiosqlite.connect('db/block.db') as db:
            cursor = await db.execute('DELETE FROM guild_blacklist WHERE guild_id = ?', (guild_id,))
            await db.commit()
            if cursor.rowcount == 0:
                return await ctx.reply(view=v2_msg("<:hedwig_wrong:1575869075660214303> Error", "That guild ID is not in the blacklist."))
        
        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Removed", 
            f"Successfully removed Guild ID: `{guild_id}` from the blacklist.",
            author=ctx.author
        ))

    @guild.command(name="show", aliases=["list"])
    @commands.is_owner()
    async def show_guilds(self, ctx):
        async with aiosqlite.connect('db/block.db') as db:
            async with db.execute('SELECT guild_id FROM guild_blacklist') as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.reply(view=v2_msg("Blacklist", "There are no blacklisted guilds."))

        entries = [f"**{i+1}.** `{row[0]}`" for i, row in enumerate(rows)]
        await ctx.reply(view=V2Paginator(entries, "Blacklisted Guilds", ctx.author))

async def setup(bot):
    await bot.add_cog(Block(bot))