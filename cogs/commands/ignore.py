from __future__ import annotations
import discord
from discord.ext import commands
from core import *
from utils.Tools import *
from typing import Optional
import aiosqlite

# ─── EMOJIS ───
CROSS_EMOJI = "<:crossout:1575858163004088370>"
TICK_EMOJI = "<:Lovebite_Tick:1575858735887159316>"
ERROR_EMOJI = "<:error:1504653258478583858>"
ARROW_EMOJI = "<:B2R_Arrow:1575879470701617186>"

IGNORE_COLOR = 0x2b2d31

class Ignore(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_path = "db/ignore.db"
        bot.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("CREATE TABLE IF NOT EXISTS ignored_commands (guild_id INTEGER, command_name TEXT)")
            await db.execute("CREATE TABLE IF NOT EXISTS ignored_channels (guild_id INTEGER, channel_id INTEGER)")
            await db.execute("CREATE TABLE IF NOT EXISTS ignored_users (guild_id INTEGER, user_id INTEGER)")
            await db.execute("CREATE TABLE IF NOT EXISTS bypassed_users (guild_id INTEGER, user_id INTEGER)")
            await db.execute("CREATE TABLE IF NOT EXISTS ignored_modules (guild_id INTEGER, module_name TEXT)")
            await db.execute("CREATE TABLE IF NOT EXISTS bypassed_channels (guild_id INTEGER, channel_id INTEGER)")
            await db.commit()

    def create_embed(self, title: str, description: str, emoji: str = TICK_EMOJI, is_error: bool = False) -> discord.Embed:
        """Create an embed with emoji and title."""
        color = IGNORE_COLOR if not is_error else 0xff0000
        embed = discord.Embed(
            title=f"{emoji} {title}",
            description=description,
            color=color
        )
        return embed

    def create_list_embed(self, title: str, items: list[str], page_index: int = 0, emoji: str = TICK_EMOJI) -> discord.Embed:
        """Create an embed with pagination."""
        items_per_page = 10
        total_pages = (len(items) + items_per_page - 1) // items_per_page
        
        start_idx = page_index * items_per_page
        end_idx = start_idx + items_per_page
        page_items = items[start_idx:end_idx]
        
        description = "\n".join(page_items) if page_items else "*No items to display.*"
        
        embed = discord.Embed(
            title=f"{emoji} {title}",
            description=description,
            color=IGNORE_COLOR
        )
        
        if total_pages > 1:
            embed.set_footer(text=f"Page {page_index + 1}/{total_pages}")
        
        return embed, total_pages

    @commands.group(name="ignore", help="Manage ignored commands, channels, users, and bypassed users.", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _ignore(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    # ─── COMMANDS ───
    @_ignore.group(name="command", help="Manage ignored commands in this guild.", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _command(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    @_command.command(name="add", help="Adds a command to the ignore list.")
    @commands.has_permissions(administrator=True)
    @blacklist_check()
    async def command_add(self, ctx: commands.Context, command_name: str):
        command_name_normalized = command_name.strip().lower()
        if not self.bot.get_command(command_name_normalized):
            embed = self.create_embed("Error", f"`{command_name}` is not a valid command.", ERROR_EMOJI, is_error=True)
            return await ctx.reply(embed=embed, mention_author=False)
            
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM ignored_commands WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 25:
                embed = self.create_embed("Limit Reached", "You can only add up to 25 commands to the ignore list.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)
                
            cursor = await db.execute("SELECT command_name FROM ignored_commands WHERE guild_id = ? AND command_name = ?", (ctx.guild.id, command_name_normalized))
            if await cursor.fetchone():
                embed = self.create_embed("Info", f"`{command_name}` is already in the ignore list.", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO ignored_commands VALUES (?, ?)", (ctx.guild.id, command_name_normalized))
                await db.commit()
                embed = self.create_embed("Success", f"Added `{command_name}` to the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_command.command(name="remove")
    @commands.has_permissions(administrator=True)
    @blacklist_check()
    async def command_remove(self, ctx: commands.Context, command_name: str):
        command_name_normalized = command_name.strip().lower()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT command_name FROM ignored_commands WHERE guild_id = ? AND command_name = ?", (ctx.guild.id, command_name_normalized))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"`{command_name}` is not in the ignore list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM ignored_commands WHERE guild_id = ? AND command_name = ?", (ctx.guild.id, command_name_normalized))
                await db.commit()
                embed = self.create_embed("Success", f"Removed `{command_name}` from the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_command.command(name="show")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def command_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT command_name FROM ignored_commands WHERE guild_id = ?", (ctx.guild.id,))
            commands = await cursor.fetchall()
            if not commands:
                embed = self.create_embed("Ignored Commands", "*No commands are currently ignored.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [f"> `{c[0]}`" for c in commands]
                embed, total_pages = self.create_list_embed("Ignored Commands", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    # ─── CHANNELS ───
    @_ignore.group(name="channel", invoke_without_command=True)
    @blacklist_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _channel(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_channel.command(name="add")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def channel_add(self, ctx: commands.Context, channel: discord.TextChannel):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM ignored_channels WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 30:
                embed = self.create_embed("Access Denied", "You can only add up to 30 channels.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT channel_id FROM ignored_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
            if await cursor.fetchone():
                embed = self.create_embed("Error", f"{channel.mention} is already in the ignore list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO ignored_channels VALUES (?, ?)", (ctx.guild.id, channel.id))
                await db.commit()
                embed = self.create_embed("Success", f"Added {channel.mention} to the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_channel.command(name="remove")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def channel_remove(self, ctx: commands.Context, channel: discord.TextChannel):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT channel_id FROM ignored_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"{channel.mention} is not in the ignore list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM ignored_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
                await db.commit()
                embed = self.create_embed("Success", f"Removed {channel.mention} from the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_channel.command(name="show")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def channel_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT channel_id FROM ignored_channels WHERE guild_id = ?", (ctx.guild.id,))
            channels = await cursor.fetchall()
            if not channels:
                embed = self.create_embed("Ignored Channels", "*No channels are currently ignored.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [ctx.guild.get_channel(c[0]).mention if ctx.guild.get_channel(c[0]) else f"> ID: {c[0]}" for c in channels]
                embed, total_pages = self.create_list_embed("Ignored Channels", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    # ─── USERS ───
    @_ignore.group(name="user", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def _user(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_user.command(name="add")
    @commands.has_permissions(administrator=True)
    @blacklist_check()
    async def user_add(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM ignored_users WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 30:
                embed = self.create_embed("Access Denied", "You can only add up to 30 users.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT user_id FROM ignored_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is already ignored.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO ignored_users VALUES (?, ?)", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Added {user.mention} to the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_user.command(name="remove")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def user_remove(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM ignored_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is not in the ignore list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM ignored_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Removed {user.mention} from the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_user.command(name="show")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def user_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM ignored_users WHERE guild_id = ?", (ctx.guild.id,))
            users = await cursor.fetchall()
            if not users:
                embed = self.create_embed("Ignored Users", "*No users are currently ignored.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [ctx.guild.get_member(u[0]).mention if ctx.guild.get_member(u[0]) else f"> ID: {u[0]}" for u in users]
                embed, total_pages = self.create_list_embed("Ignored Users", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    # ─── MODULES ───
    @_ignore.group(name="module", invoke_without_command=True)
    @blacklist_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    async def _module(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_module.command(name="add")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def module_add(self, ctx: commands.Context, module_name: str):
        module_name_normalized = module_name.strip().lower()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM ignored_modules WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 25:
                embed = self.create_embed("Limit Reached", "You can only add up to 25 modules to the ignore list.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT module_name FROM ignored_modules WHERE guild_id = ? AND module_name = ?", (ctx.guild.id, module_name_normalized))
            if await cursor.fetchone():
                embed = self.create_embed("Info", f"`{module_name}` is already in the ignore list.", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO ignored_modules VALUES (?, ?)", (ctx.guild.id, module_name_normalized))
                await db.commit()
                embed = self.create_embed("Success", f"Added `{module_name}` to the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_module.command(name="remove")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def module_remove(self, ctx: commands.Context, module_name: str):
        module_name_normalized = module_name.strip().lower()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT module_name FROM ignored_modules WHERE guild_id = ? AND module_name = ?", (ctx.guild.id, module_name_normalized))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"`{module_name}` is not in the ignore list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM ignored_modules WHERE guild_id = ? AND module_name = ?", (ctx.guild.id, module_name_normalized))
                await db.commit()
                embed = self.create_embed("Success", f"Removed `{module_name}` from the ignore list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_module.command(name="show")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def module_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT module_name FROM ignored_modules WHERE guild_id = ?", (ctx.guild.id,))
            modules = await cursor.fetchall()
            if not modules:
                embed = self.create_embed("Ignored Modules", "*No modules are currently ignored.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [f"> `{m[0]}`" for m in modules]
                embed, total_pages = self.create_list_embed("Ignored Modules", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    # ─── BYPASS ───
    @_ignore.group(name="bypass", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def _bypass(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_bypass.command(name="add")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_add(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM bypassed_users WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 30:
                embed = self.create_embed("Limit Reached", "You can only add up to 30 bypass users.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is already bypassed.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO bypassed_users VALUES (?, ?)", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Added {user.mention} to the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass.command(name="remove")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_remove(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is not in the bypass list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Removed {user.mention} from the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass.command(name="show", aliases=["list"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ?", (ctx.guild.id,))
            users = await cursor.fetchall()
            if not users:
                embed = self.create_embed("Bypassed Users", "*No bypassed users currently.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [ctx.guild.get_member(u[0]).mention if ctx.guild.get_member(u[0]) else f"> ID: {u[0]}" for u in users]
                embed, total_pages = self.create_list_embed("Bypassed Users", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    @_bypass.group(name="channel", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def _bypass_channel(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_bypass_channel.command(name="add")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def bypass_channel_add(self, ctx: commands.Context, channel: discord.TextChannel):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM bypassed_channels WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 30:
                embed = self.create_embed("Access Denied", "You can only add up to 30 bypass channels.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT channel_id FROM bypassed_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
            if await cursor.fetchone():
                embed = self.create_embed("Error", f"{channel.mention} is already in the bypass list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO bypassed_channels VALUES (?, ?)", (ctx.guild.id, channel.id))
                await db.commit()
                embed = self.create_embed("Success", f"Added {channel.mention} to the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass_channel.command(name="remove")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def bypass_channel_remove(self, ctx: commands.Context, channel: discord.TextChannel):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT channel_id FROM bypassed_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"{channel.mention} is not in the bypass list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM bypassed_channels WHERE guild_id = ? AND channel_id = ?", (ctx.guild.id, channel.id))
                await db.commit()
                embed = self.create_embed("Success", f"Removed {channel.mention} from the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass_channel.command(name="show")
    @blacklist_check()
    @commands.has_permissions(administrator=True)
    async def bypass_channel_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT channel_id FROM bypassed_channels WHERE guild_id = ?", (ctx.guild.id,))
            channels = await cursor.fetchall()
            if not channels:
                embed = self.create_embed("Bypassed Channels", "*No bypassed channels currently.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [ctx.guild.get_channel(c[0]).mention if ctx.guild.get_channel(c[0]) else f"> ID: {c[0]}" for c in channels]
                embed, total_pages = self.create_list_embed("Bypassed Channels", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

    @_bypass.group(name="user", invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def _bypass_user(self, ctx):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)

    @_bypass_user.command(name="add")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_user_add(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM bypassed_users WHERE guild_id = ?", (ctx.guild.id,))
            if (await cursor.fetchone())[0] >= 30:
                embed = self.create_embed("Limit Reached", "You can only add up to 30 bypass users.", ERROR_EMOJI, is_error=True)
                return await ctx.reply(embed=embed)

            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is already bypassed.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                await db.execute("INSERT INTO bypassed_users VALUES (?, ?)", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Added {user.mention} to the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass_user.command(name="remove")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_user_remove(self, ctx: commands.Context, user: discord.User):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
            if not await cursor.fetchone():
                embed = self.create_embed("Error", f"{user.mention} is not in the bypass list.", ERROR_EMOJI, is_error=True)
                await ctx.reply(embed=embed)
            else:
                await db.execute("DELETE FROM bypassed_users WHERE guild_id = ? AND user_id = ?", (ctx.guild.id, user.id))
                await db.commit()
                embed = self.create_embed("Success", f"Removed {user.mention} from the bypass list.", TICK_EMOJI)
                await ctx.reply(embed=embed)

    @_bypass_user.command(name="show", aliases=["list"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    async def bypass_user_show(self, ctx: commands.Context, page: int = 1):
        page = max(1, page)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT user_id FROM bypassed_users WHERE guild_id = ?", (ctx.guild.id,))
            users = await cursor.fetchall()
            if not users:
                embed = self.create_embed("Bypassed Users", "*No bypassed users currently.*", ARROW_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)
            else:
                items = [ctx.guild.get_member(u[0]).mention if ctx.guild.get_member(u[0]) else f"> ID: {u[0]}" for u in users]
                embed, total_pages = self.create_list_embed("Bypassed Users", items, page - 1, TICK_EMOJI)
                await ctx.reply(embed=embed, mention_author=False)

async def setup(bot):
    await bot.add_cog(Ignore(bot))