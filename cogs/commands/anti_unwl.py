import discord
from discord.ext import commands
from discord import ui
import aiosqlite
from utils.Tools import *

# Keep in sync with whitelist.py (set to 30 if you want the real 30-member rule).
MIN_MEMBERS = 2

WL_COLUMNS = [
    'ban', 'kick', 'prune', 'botadd', 'serverup', 'memup',
    'chcr', 'chdl', 'chup', 'rlcr', 'rlup', 'rldl', 'meneve', 'mngweb', 'mngstemo',
]


async def ensure_tables(db: aiosqlite.Connection):
    """Same schema as whitelist.py, so load order never matters."""
    cols = "\n".join(f"{c} BOOLEAN DEFAULT 0," for c in WL_COLUMNS)
    await db.execute(f'''
        CREATE TABLE IF NOT EXISTS whitelisted_users (
            guild_id INTEGER,
            user_id INTEGER,
            {cols}
            PRIMARY KEY (guild_id, user_id)
        )
    ''')
    async with db.execute("PRAGMA table_info(whitelisted_users)") as cur:
        existing = {r[1] for r in await cur.fetchall()}
    for col in WL_COLUMNS:
        if col not in existing:
            await db.execute(f"ALTER TABLE whitelisted_users ADD COLUMN {col} BOOLEAN DEFAULT 0")

    await db.execute('''
        CREATE TABLE IF NOT EXISTS antinuke (
            guild_id INTEGER PRIMARY KEY,
            status BOOLEAN
        )
    ''')
    await db.execute('''
        CREATE TABLE IF NOT EXISTS extraowners (
            guild_id INTEGER,
            owner_id INTEGER,
            PRIMARY KEY (guild_id, owner_id)
        )
    ''')
    await db.execute('''
        CREATE TABLE IF NOT EXISTS trusted_users (
            guild_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY (guild_id, user_id)
        )
    ''')
    await db.commit()


# ── Help view / embed ─────────────────────────────────────────────────────────

class HelpView(discord.ui.View):
    """Single-page pagination bar. Trash deletes the message."""

    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.message: discord.Message | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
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


def _help_embed(title, description, commands_info, ctx, page="Page 1/1") -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(ctx, title, description, commands_info, page="Page 1/1"):
    embed = _help_embed(title, description, commands_info, ctx, page)
    view = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


def notice_view(title: str, body: str) -> ui.LayoutView:
    lv = ui.LayoutView()
    c = ui.Container(accent_color=None)
    c.add_item(ui.TextDisplay(f"# {title}"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(body))
    lv.add_item(c)
    return lv


# ── Cog ───────────────────────────────────────────────────────────────────────

class Unwhitelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db: aiosqlite.Connection | None = None

    async def cog_load(self):
        self.db = await aiosqlite.connect('db/anti.db')
        await ensure_tables(self.db)

    async def cog_unload(self):
        if self.db:
            await self.db.close()

    @commands.hybrid_command(
        name='unwhitelist',
        aliases=['unwl'],
        help="Unwhitelist a user from antinuke",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.guild_only()
    async def unwhitelist(self, ctx, member: discord.Member = None):
        guild = ctx.guild

        # Guard: server too small
        if guild.member_count < MIN_MEMBERS:
            return await ctx.send(view=notice_view(
                "Error",
                f"<:crossout:1575858163004088370> | Your Server Doesn't Meet My {MIN_MEMBERS} Member Criteria",
            ))

        # Guard: permissions
        is_owner = ctx.author.id == guild.owner_id
        allowed = is_owner
        if not allowed:
            async with self.db.execute(
                "SELECT 1 FROM extraowners WHERE guild_id = ? AND owner_id = ?",
                (guild.id, ctx.author.id),
            ) as cur:
                allowed = (await cur.fetchone()) is not None
        if not allowed:
            async with self.db.execute(
                "SELECT 1 FROM trusted_users WHERE guild_id = ? AND user_id = ?",
                (guild.id, ctx.author.id),
            ) as cur:
                allowed = (await cur.fetchone()) is not None
        if not allowed:
            return await ctx.send(view=notice_view(
                "<:crossout:1575858163004088370> | Access Denied",
                "Only Server Owner, Extra Owner, or Trusted Users can Run this Command!",
            ))

        # Guard: antinuke enabled
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (guild.id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            return await ctx.send(view=notice_view(
                f"{guild.name} Security Settings <:875701greymoderatorroleicon:1575868227400110160>",
                "Ohh NO! looks like your server doesn't enabled security\n\n"
                "Current Status : <:disabled:1575866992366452831><:enable:1575867201808769227>\n\n"
                f"To enable use `{ctx.clean_prefix}antinuke enable`",
            ))

        # No member → help
        if not member:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Unwhitelist [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}unwhitelist <@user / id>",
                     "Removes a user from the whitelist so that antinuke\n"
                     "> will take action on them if they trigger it."),
                    (f"{p}unwl <@user / id>", "Alias for the command above."),
                ],
            )

        # Is the member actually whitelisted?
        async with self.db.execute(
            "SELECT 1 FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (guild.id, member.id),
        ) as cur:
            if not await cur.fetchone():
                return await ctx.send(view=notice_view(
                    "Not Whitelisted", f"{member.mention} is not a whitelisted member."
                ))

        await self.db.execute(
            "DELETE FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (guild.id, member.id),
        )
        await self.db.commit()

        await ctx.send(view=notice_view(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"User {member.mention} has been removed from the whitelist.",
        ))


async def setup(bot):
    await bot.add_cog(Unwhitelist(bot))
