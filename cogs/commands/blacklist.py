import discord
from discord.ext import commands
from discord import ui
import aiosqlite
import os
from utils.Tools import *
from typing import Union

DB_PATH = "db/blword.db"


# ── Shared ZEON-style help embed + button view ────────────────────────────────

class HelpView(discord.ui.View):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.message: discord.Message | None = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="<<", style=discord.ButtonStyle.secondary, disabled=True)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, disabled=True)
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.secondary)
    async def delete_msg(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await interaction.message.delete()

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, disabled=True)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label=">>", style=discord.ButtonStyle.secondary, disabled=True)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except Exception:
            pass


def _help_embed(
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    ctx: commands.Context,
    page: str = "Page 1/1",
) -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(
    ctx: commands.Context,
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    page: str = "Page 1/1",
):
    embed        = _help_embed(title, description, commands_info, ctx, page)
    view         = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── DB setup ──────────────────────────────────────────────────────────────────

async def create_blacklist_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS blacklist (
                guild_id TEXT,
                word TEXT,
                PRIMARY KEY (guild_id, word)
            )
        """)
        await db.commit()


async def create_bypass_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bypass (
                guild_id TEXT,
                user_id INTEGER,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        await db.commit()


async def create_bypass_roles_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bypass_roles (
                guild_id TEXT,
                role_id INTEGER,
                PRIMARY KEY (guild_id, role_id)
            )
        """)
        await db.commit()


# ── Cog ───────────────────────────────────────────────────────────────────────

class Blacklist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(create_blacklist_table())
        self.bot.loop.create_task(create_bypass_table())
        self.bot.loop.create_task(create_bypass_roles_table())

    # ── DB helpers ────────────────────────────────────────────────────────────

    async def is_word_blacklisted(self, guild_id, word):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT * FROM blacklist WHERE guild_id = ? AND word = ?", (guild_id, word)) as cursor:
                return await cursor.fetchone() is not None

    async def add_word_to_blacklist(self, guild_id, word):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("INSERT INTO blacklist (guild_id, word) VALUES (?, ?)", (guild_id, word))
            await db.commit()

    async def remove_word_from_blacklist(self, guild_id, word):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM blacklist WHERE guild_id = ? AND word = ?", (guild_id, word))
            await db.commit()

    async def get_blacklisted_words(self, guild_id):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT word FROM blacklist WHERE guild_id = ?", (guild_id,)) as cursor:
                return [row[0] async for row in cursor]

    async def is_user_bypassed(self, guild_id, user_id):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT * FROM bypass WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)) as cursor:
                return await cursor.fetchone() is not None

    async def add_user_to_bypass(self, guild_id, user_id):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("INSERT INTO bypass (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id))
            await db.commit()

    async def remove_user_from_bypass(self, guild_id, user_id):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM bypass WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            await db.commit()

    async def get_bypassed_users(self, guild_id):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT user_id FROM bypass WHERE guild_id = ?", (guild_id,)) as cursor:
                return [row[0] async for row in cursor]

    async def is_role_bypassed(self, guild_id, role_id):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT * FROM bypass_roles WHERE guild_id = ? AND role_id = ?", (guild_id, role_id)) as cursor:
                return await cursor.fetchone() is not None

    async def add_role_to_bypass(self, guild_id, role_id):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("INSERT INTO bypass_roles (guild_id, role_id) VALUES (?, ?)", (guild_id, role_id))
            await db.commit()

    async def remove_role_from_bypass(self, guild_id, role_id):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM bypass_roles WHERE guild_id = ? AND role_id = ?", (guild_id, role_id))
            await db.commit()

    async def get_bypassed_roles(self, guild_id):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT role_id FROM bypass_roles WHERE guild_id = ?", (guild_id,)) as cursor:
                return [row[0] async for row in cursor]

    async def remove_all_words_from_blacklist(self, guild_id):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("DELETE FROM blacklist WHERE guild_id = ?", (guild_id,))
            await db.commit()

    # ── CV2 error helper ──────────────────────────────────────────────────────

    async def _send_cv2_error(self, ctx, title: str, body: str):
        v = ui.LayoutView()
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"# {title}"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(body))
        v.add_item(c)
        await ctx.reply(view=v, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    async def _send_cv2_success(self, ctx, title: str, body: str):
        v = ui.LayoutView()
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"# {title}"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(body))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(f"**Executor:** {ctx.author.mention}"))
        v.add_item(c)
        await ctx.reply(view=v, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── Listener ──────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        guild_id      = str(message.guild.id)
        words         = await self.get_blacklisted_words(guild_id)
        bypassed_users = await self.get_bypassed_users(guild_id)
        bypassed_roles = await self.get_bypassed_roles(guild_id)

        if message.author.guild_permissions.administrator or message.author.id in bypassed_users:
            return

        for role in message.author.roles:
            if role.id in bypassed_roles:
                return

        for word in words:
            if word in message.content.lower():
                await message.delete()
                warning = await message.channel.send(
                    f"{message.author.mention} watch your language, your message contains a blacklisted word!"
                )
                await warning.delete(delay=3)
                break

    # ── blacklistword (group) ─────────────────────────────────────────────────

    @commands.group(name="blacklistword", aliases=["blword"], invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.guild_only()
    async def blacklistword(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Blacklist Word [7]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}blacklistword add <word>",              "Add a word to the blacklist (max 30)."),
                (f"{p}blacklistword remove <word>",           "Remove a word from the blacklist."),
                (f"{p}blacklistword reset",                   "Clear all blacklisted words for this server."),
                (f"{p}blacklistword config",                  "Show all blacklisted words for this server."),
                (f"{p}blacklistword bypass add <role/user>",  "Add a role or user to the bypass list."),
                (f"{p}blacklistword bypass remove <role/user>", "Remove a role or user from the bypass list."),
                (f"{p}blacklistword bypass list",             "Show all bypassed roles and users."),
            ],
        )

    # ── add ───────────────────────────────────────────────────────────────────

    @blacklistword.command(name="add")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def add(self, ctx, word: str = None):
        if not word:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Blacklist Word — Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}blacklistword add <word>", "Add a word to the blacklist (max 30)."),
                ],
            )

        guild_id = str(ctx.guild.id)
        if len(await self.get_blacklisted_words(guild_id)) >= 30:
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Limit Reached", "The blacklist is full. Maximum 30 words allowed.")

        if await self.is_word_blacklisted(guild_id, word.lower()):
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Already Blacklisted", f"`{word}` is already in the blacklist.")

        await self.add_word_to_blacklist(guild_id, word.lower())
        await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Added `{word}` to the blacklist.")

    # ── remove ────────────────────────────────────────────────────────────────

    @blacklistword.command(name="remove")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def remove(self, ctx, word: str = None):
        if not word:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Blacklist Word — Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}blacklistword remove <word>", "Remove a word from the blacklist."),
                ],
            )

        guild_id = str(ctx.guild.id)
        if not await self.is_word_blacklisted(guild_id, word.lower()):
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Not Found", f"`{word}` is not in the blacklist.")

        await self.remove_word_from_blacklist(guild_id, word.lower())
        await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Removed `{word}` from the blacklist.")

    # ── reset ─────────────────────────────────────────────────────────────────

    @blacklistword.command(name="reset")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def reset(self, ctx):
        guild_id = str(ctx.guild.id)
        words    = await self.get_blacklisted_words(guild_id)

        if not words:
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Nothing to Clear", "No words are currently blacklisted.")

        await self.remove_all_words_from_blacklist(guild_id)
        await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", "Cleared all blacklisted words.")

    # ── config ────────────────────────────────────────────────────────────────

    @blacklistword.command(name="config")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def config(self, ctx):
        guild_id = str(ctx.guild.id)
        words    = await self.get_blacklisted_words(guild_id)

        if not words:
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> No Words", "No words are currently blacklisted.")

        word_list = "\n".join([f"**{i}.** `{w}`" for i, w in enumerate(words, 1)])

        v = ui.LayoutView()
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"# Blacklisted Words — {ctx.guild.name}"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(word_list))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(f"**Requested by:** {ctx.author.mention}"))
        v.add_item(c)
        await ctx.reply(view=v, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── bypass (subgroup) ─────────────────────────────────────────────────────

    @blacklistword.group(name="bypass", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def bypass(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Blacklist Word — Bypass [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}blacklistword bypass add <@role / @user>",    "Add a role or user to the bypass list."),
                (f"{p}blacklistword bypass remove <@role / @user>", "Remove a role or user from the bypass list."),
                (f"{p}blacklistword bypass list",                   "Show all bypassed roles and users."),
            ],
        )

    # ── bypass add ────────────────────────────────────────────────────────────

    @bypass.command(name="add")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def bypass_add(self, ctx, target: Union[discord.Member, discord.Role] = None):
        if not target:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Blacklist Word — Bypass Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}blacklistword bypass add <@role / @user>", "Add a role or user to the bypass list."),
                ],
            )

        guild_id = str(ctx.guild.id)

        if isinstance(target, discord.Member):
            if len(await self.get_bypassed_users(guild_id)) >= 30:
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Limit Reached", "The bypass list for users is full. Maximum 30 users allowed.")
            if await self.is_user_bypassed(guild_id, target.id):
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Already Bypassed", f"{target.mention} is already bypassed.")
            await self.add_user_to_bypass(guild_id, target.id)
            await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Added {target.mention} to the bypass list.")

        elif isinstance(target, discord.Role):
            if len(await self.get_bypassed_roles(guild_id)) >= 30:
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Limit Reached", "The bypass list for roles is full. Maximum 30 roles allowed.")
            if await self.is_role_bypassed(guild_id, target.id):
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Already Bypassed", f"{target.mention} is already bypassed.")
            await self.add_role_to_bypass(guild_id, target.id)
            await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Added {target.mention} to the bypass list.")

    # ── bypass remove ─────────────────────────────────────────────────────────

    @bypass.command(name="remove")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def bypass_remove(self, ctx, target: Union[discord.Member, discord.Role] = None):
        if not target:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Blacklist Word — Bypass Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}blacklistword bypass remove <@role / @user>", "Remove a role or user from the bypass list."),
                ],
            )

        guild_id = str(ctx.guild.id)

        if isinstance(target, discord.Member):
            if not await self.is_user_bypassed(guild_id, target.id):
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Not Found", f"{target.mention} is not bypassed.")
            await self.remove_user_from_bypass(guild_id, target.id)
            await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Removed {target.mention} from the bypass list.")

        elif isinstance(target, discord.Role):
            if not await self.is_role_bypassed(guild_id, target.id):
                return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> Not Found", f"{target.mention} is not bypassed.")
            await self.remove_role_from_bypass(guild_id, target.id)
            await self._send_cv2_success(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Removed {target.mention} from the bypass list.")

    # ── bypass list ───────────────────────────────────────────────────────────

    @bypass.command(name="list")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def bypass_list(self, ctx):
        guild_id = str(ctx.guild.id)
        users    = await self.get_bypassed_users(guild_id)
        roles    = await self.get_bypassed_roles(guild_id)

        if not users and not roles:
            return await self._send_cv2_error(ctx, "<:hedwig_wrong:1575869075660214303> None", "No users or roles are currently bypassed.")

        bypassed_users = [ctx.guild.get_member(uid) for uid in users if ctx.guild.get_member(uid)]
        bypassed_roles = [ctx.guild.get_role(rid)   for rid in roles if ctx.guild.get_role(rid)]

        lines = []
        if bypassed_users:
            lines.append("**Bypassed Users:**\n" + ", ".join(m.mention for m in bypassed_users))
        if bypassed_roles:
            lines.append("**Bypassed Roles:**\n" + ", ".join(r.mention for r in bypassed_roles))

        v = ui.LayoutView()
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"# Bypass List — {ctx.guild.name}"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("\n\n".join(lines)))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(f"**Requested by:** {ctx.author.mention}"))
        v.add_item(c)
        await ctx.send(view=v, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── Error handler ─────────────────────────────────────────────────────────

    @add.error
    @remove.error
    @reset.error
    @config.error
    @bypass_add.error
    @bypass_remove.error
    async def command_error(self, ctx, error):
        if isinstance(error, commands.CommandError) and not isinstance(error, commands.CommandOnCooldown):
            v = ui.LayoutView()
            c = ui.Container(accent_color=None)
            c.add_item(ui.TextDisplay("# <:hedwig_wrong:1575869075660214303> Error"))
            c.add_item(ui.Separator())
            c.add_item(ui.TextDisplay("An error occurred. Make sure you have **Administrator** permissions."))
            v.add_item(c)
            await ctx.reply(view=v, flags=discord.MessageFlags.IS_COMPONENTS_V2)


async def setup(bot):
    await bot.add_cog(Blacklist(bot))