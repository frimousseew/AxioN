import discord
from discord.ext import commands
import aiosqlite
import os
import traceback
from discord import ui
from utils.Tools import *

DB_PATH = "db/autoresponder.db"

TICK = "<:Lovebite_Tick:1575858735887159316>"
CROSS = "<:hedwig_wrong:1575869075660214303>"


# ── Shared help embed + button view ───────────────────────────────────────────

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
            if self.message:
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
    embed = _help_embed(title, description, commands_info, ctx, page)
    view = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── Components V2 helper ──────────────────────────────────────────────────────

def _layout(title: str, *lines: str) -> ui.LayoutView:
    """Build a LayoutView: heading, separator, then one TextDisplay per line.
    LayoutView sets the components-v2 flag automatically, so no flags are needed."""
    view = ui.LayoutView()
    container = ui.Container()
    container.add_item(ui.TextDisplay(f"# {title}"))
    container.add_item(ui.Separator())
    for i, line in enumerate(lines):
        if i:
            container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(line))
    view.add_item(container)
    return view


# ── AutoResponder Cog ─────────────────────────────────────────────────────────

class AutoResponder(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        await self.initialize_db()

    async def initialize_db(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS autoresponses (
                    guild_id INTEGER,
                    name TEXT,
                    message TEXT,
                    PRIMARY KEY (guild_id, name)
                )
            ''')
            await db.commit()

    async def cog_command_error(self, ctx, error):
        # Print unexpected errors so they don't fail silently.
        ignored = (
            commands.CheckFailure,
            commands.CommandOnCooldown,
            commands.MaxConcurrencyReached,
            commands.CommandNotFound,
        )
        if isinstance(error, ignored):
            return
        original = getattr(error, "original", error)
        traceback.print_exception(type(original), original, original.__traceback__)

    # ── autoresponder (group) ─────────────────────────────────────────────────

    @commands.group(
        name="autoresponder", aliases=['ar'],
        help="Manage autoresponders in the server.",
        invoke_without_command=True
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.guild, wait=False)
    @commands.guild_only()
    async def _ar(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="AutoResponder [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (
                    f"{p}autoresponder create <name> <message>",
                    "Create a new autoresponder trigger and response. "
                    "Use quotes for multi-word triggers.",
                ),
                (
                    f"{p}autoresponder delete <name>",
                    "Delete an existing autoresponder by name.",
                ),
                (
                    f"{p}autoresponder config",
                    "Show all autoresponders configured in this server.",
                ),
            ],
        )

    # ── ar create ─────────────────────────────────────────────────────────────

    @_ar.command(name="create", help="Create a new autoresponder.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.guild, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _create(self, ctx, name: str = None, *, message: str = None):
        if not name or not message:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoResponder — Create [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}autoresponder create <name> <message>",
                        "Create a new autoresponder trigger and response. "
                        "Use quotes for multi-word triggers.",
                    ),
                ],
            )

        name = name.strip().lower()

        if len(name) > 100:
            return await ctx.reply(view=_layout(
                f"{CROSS} Error",
                "The trigger name must be 100 characters or fewer.",
            ))

        if len(message) > 2000:
            return await ctx.reply(view=_layout(
                f"{CROSS} Error",
                "The response message must be 2000 characters or fewer.",
            ))

        try:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "INSERT INTO autoresponses (guild_id, name, message) VALUES (?, ?, ?)",
                    (ctx.guild.id, name, message)
                )
                await db.commit()
        except aiosqlite.IntegrityError:
            return await ctx.reply(view=_layout(
                f"{CROSS} Error",
                f"An autoresponder with the name **{name}** already exists.",
            ))

        await ctx.reply(view=_layout(
            f"{TICK} Success",
            f"Created autoresponder for: **{name}**",
            f"**Executor:** {ctx.author.mention}",
        ))

    # ── ar delete ─────────────────────────────────────────────────────────────

    @_ar.command(name="delete", aliases=['remove'], help="Delete an autoresponder.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.guild, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _delete(self, ctx, *, name: str = None):
        if not name:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoResponder — Delete [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}autoresponder delete <name>",
                        "Delete an existing autoresponder by name.",
                    ),
                ],
            )

        name = name.strip().lower()

        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                "DELETE FROM autoresponses WHERE guild_id = ? AND name = ?",
                (ctx.guild.id, name)
            )
            await db.commit()
            deleted = cursor.rowcount

        if deleted == 0:
            return await ctx.reply(view=_layout(
                f"{CROSS} Error",
                f"No autoresponder found with name: **{name}**",
            ))

        await ctx.reply(view=_layout(
            f"{TICK} Deleted",
            f"Successfully removed autoresponder: **{name}**",
            f"**Executor:** {ctx.author.mention}",
        ))

    # ── ar config ─────────────────────────────────────────────────────────────

    @_ar.command(name="config", aliases=['list'], help="Show all autoresponders.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.guild, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _config(self, ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT name FROM autoresponses WHERE guild_id = ? ORDER BY name",
                (ctx.guild.id,)
            ) as cursor:
                rows = await cursor.fetchall()

        if not rows:
            return await ctx.reply(view=_layout(
                "AutoResponders",
                f"There are no autoresponders configured in **{ctx.guild.name}**.",
            ))

        ar_list = "\n".join(f"**{i}.** {row[0]}" for i, row in enumerate(rows, 1))
        if len(ar_list) > 3500:
            ar_list = ar_list[:3500].rsplit("\n", 1)[0] + "\n…"

        await ctx.reply(view=_layout(
            f"AutoResponders in {ctx.guild.name}",
            ar_list,
            f"**Requested by:** {ctx.author.mention}",
        ))

    # ── Listener ──────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not message.content:
            return

        trigger = message.content.strip().lower()
        if not trigger:
            return

        try:
            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT message FROM autoresponses WHERE guild_id = ? AND name = ?",
                    (message.guild.id, trigger)
                ) as cursor:
                    row = await cursor.fetchone()
        except Exception:
            traceback.print_exc()
            return

        if row:
            try:
                await message.channel.send(row[0])
            except discord.HTTPException:
                pass


async def setup(bot):
    await bot.add_cog(AutoResponder(bot))