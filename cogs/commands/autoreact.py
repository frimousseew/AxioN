import discord
from discord.ext import commands
import aiosqlite
import re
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


# ─── HelpView ────────────────────────────────────────────────────────────────
class HelpView(discord.ui.View):
    """
    ZEON-style pagination bar.
    Nav buttons are disabled (single-page). Trash deletes the message.
    Only the original invoker can interact.
    """

    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx     = ctx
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


# ─── Embed Helper ─────────────────────────────────────────────────────────────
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


async def _send_help(
    ctx: commands.Context,
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    page: str = "Page 1/1",
):
    embed        = _help_embed(title, description, commands_info, ctx, page)
    view         = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ─── V2 Paginator for List Command ───────────────────────────────────────────
class V2Paginator(ui.LayoutView):
    def __init__(self, entries: list[str], title: str, author: discord.User):
        super().__init__(timeout=120)
        self.entries      = entries
        self.title        = title
        self.author       = author
        self.per_page     = 10
        self.current_page = 1
        self.max_pages    = max(1, (len(entries) + self.per_page - 1) // self.per_page)

        self.container    = ui.Container()
        self.text_display = ui.TextDisplay(self.get_page_content())
        self.container.add_item(self.text_display)
        self.container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        self.prev_btn = ui.Button(label="Previous", style=discord.ButtonStyle.secondary, disabled=True)
        self.next_btn = ui.Button(label="Next",     style=discord.ButtonStyle.secondary, disabled=self.max_pages <= 1)
        self.prev_btn.callback = self.go_prev
        self.next_btn.callback = self.go_next

        self.container.add_item(ui.ActionRow(self.prev_btn, self.next_btn))
        self.add_item(self.container)

    def get_page_content(self):
        start       = (self.current_page - 1) * self.per_page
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


# ─── Cog ──────────────────────────────────────────────────────────────────────
class AutoReaction(commands.Cog):
    def __init__(self, bot):
        self.bot     = bot
        self.db_path = 'db/autoreact.db'
        self.bot.loop.create_task(self.setup_database())

    async def setup_database(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS autoreact (
                    guild_id INTEGER,
                    trigger  TEXT,
                    emojis   TEXT
                )
            """)
            await db.commit()

    async def get_triggers(self, guild_id):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT trigger, emojis FROM autoreact WHERE guild_id = ?", (guild_id,)
            )
            return await cursor.fetchall()

    # ── root command ──────────────────────────────────────────────────

    @commands.group(
        name="react",
        aliases=["autoreact"],
        help="Lists all subcommands of autoreact group.",
        invoke_without_command=True,
    )
    @blacklist_check()
    @ignore_check()
    async def react(self, ctx):
        p = ctx.clean_prefix
        await _send_help(
            ctx,
            title="AutoReact [4]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (
                    f"{p}react add <trigger> <emojis>",
                    "Add an auto-reaction trigger with one or more emojis.",
                ),
                (
                    f"{p}react remove <trigger>",
                    "Remove an existing auto-reaction trigger.",
                ),
                (
                    f"{p}react list",
                    "List all auto-reaction triggers set for this server.",
                ),
                (
                    f"{p}react reset",
                    "Remove all auto-reaction triggers from this server.",
                ),
            ],
        )

    # ── subcommands ───────────────────────────────────────────────────

    @react.command(name="add", help="Add an auto-reaction trigger.")
    @commands.has_permissions(administrator=True)
    async def add(self, ctx, trigger: str, *, emojis: str):
        triggers = await self.get_triggers(ctx.guild.id)
        if len(triggers) >= 20:
            return await ctx.reply(view=v2_msg(
                "<:hedwig_wrong:1575869075660214303> Limit Reached",
                "You can only have up to **20** auto-reaction triggers per server."
            ))

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT INTO autoreact (guild_id, trigger, emojis) VALUES (?, ?, ?)",
                (ctx.guild.id, trigger.lower(), emojis)
            )
            await db.commit()

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Successfully added trigger: **{trigger}** with reactions: {emojis}",
            author=ctx.author
        ))

    @react.command(name="remove", help="Remove an auto-reaction trigger.")
    @commands.has_permissions(administrator=True)
    async def remove(self, ctx, *, trigger: str):
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM autoreact WHERE guild_id = ? AND trigger = ?",
                (ctx.guild.id, trigger.lower())
            )
            await db.commit()
            if cursor.rowcount == 0:
                return await ctx.reply(view=v2_msg(
                    "<:hedwig_wrong:1575869075660214303> Error",
                    f"No trigger found named: **{trigger}**"
                ))

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Successfully removed trigger: **{trigger}**",
            author=ctx.author
        ))

    @react.command(name="list", help="List all auto-reaction triggers.")
    async def list_triggers(self, ctx):
        triggers = await self.get_triggers(ctx.guild.id)
        if not triggers:
            return await ctx.reply(view=v2_msg("Triggers", "There are no auto-reaction triggers set."))

        entries = [f"**{i+1}.** `{t[0]}` → {t[1]}" for i, t in enumerate(triggers)]
        await ctx.reply(view=V2Paginator(entries, "Auto-Reaction Triggers", ctx.author))

    @react.command(name="reset", help="Remove all auto-reaction triggers.")
    @commands.has_permissions(administrator=True)
    async def reset(self, ctx):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM autoreact WHERE guild_id = ?", (ctx.guild.id,))
            await db.commit()

        await ctx.reply(view=v2_msg(
            "<:Lovebite_Tick:1575858735887159316> Reset Complete",
            "Successfully removed all auto-reaction triggers from this server.",
            author=ctx.author
        ))

    # ── listener ──────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        triggers = await self.get_triggers(message.guild.id)
        content  = message.content.lower()

        for trigger, emojis in triggers:
            if trigger in content:
                emoji_list = re.findall(r'<a?:\w+:\d+>|[\U00010000-\U0010ffff]|\S', emojis)
                for emoji in emoji_list:
                    try:
                        await message.add_reaction(emoji.strip())
                    except Exception:
                        continue


async def setup(bot):
    await bot.add_cog(AutoReaction(bot))