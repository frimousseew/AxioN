import discord
from discord.ext import commands
from discord import ui
import aiosqlite
from utils.Tools import *

# NOTE: the original check was `< 2` while the message said 30.
# Set this to 30 if you really want the 30-member rule.
MIN_MEMBERS = 2

# (column, label, select description)
PERMISSIONS: list[tuple[str, str, str]] = [
    ('ban',      'Ban',              'Whitelist a member with ban permission'),
    ('kick',     'Kick',             'Whitelist a member with kick permission'),
    ('prune',    'Prune',            'Whitelist a member with prune permission'),
    ('botadd',   'Bot Add',          'Whitelist a member with bot add permission'),
    ('serverup', 'Server Update',    'Whitelist a member with server update permission'),
    ('memup',    'Member Update',    'Whitelist a member with member update permission'),
    ('chcr',     'Channel Create',   'Whitelist a member with channel create permission'),
    ('chdl',     'Channel Delete',   'Whitelist a member with channel delete permission'),
    ('chup',     'Channel Update',   'Whitelist a member with channel update permission'),
    ('rlcr',     'Role Create',      'Whitelist a member with role create permission'),
    ('rlup',     'Role Update',      'Whitelist a member with role update permission'),
    ('rldl',     'Role Delete',      'Whitelist a member with role delete permission'),
    ('meneve',   'Mention Everyone', 'Whitelist a member with mention everyone permission'),
    ('mngweb',   'Manage Webhooks',  'Whitelist a member with manage webhook permission'),
]
PERM_KEYS = [p[0] for p in PERMISSIONS]
PERM_LABELS = {k: label for k, label, _ in PERMISSIONS}
ALL_WL_COLUMNS = PERM_KEYS + ['mngstemo']


async def ensure_whitelist_tables(db: aiosqlite.Connection):
    """Creates every table this cog needs and adds any missing columns."""
    cols = "\n".join(f"{c} BOOLEAN DEFAULT 0," for c in ALL_WL_COLUMNS)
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
    for col in ALL_WL_COLUMNS:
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
        CREATE TABLE IF NOT EXISTS whitelisted_roles (
            guild_id INTEGER,
            role_id INTEGER,
            PRIMARY KEY (guild_id, role_id)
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


# ── Whitelist panel ───────────────────────────────────────────────────────────

class WhitelistLayoutView(ui.LayoutView):
    def __init__(self, cog, ctx, member: discord.Member):
        super().__init__(timeout=300.0)
        self.cog = cog
        self.ctx = ctx
        self.member = member
        self.selected: set[str] = set()
        self._build_ui()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("You cannot interact with this.", ephemeral=True)
            return False
        return True

    def _permissions_text(self) -> str:
        lines = []
        for key in PERM_KEYS:
            emoji = "<:Lovebite_Tick:1575858735887159316>" if key in self.selected else "<:crossout:1575858163004088370>"
            lines.append(f"{emoji} : **{PERM_LABELS[key]}**")
        return "\n".join(lines)

    def _text_with_thumb(self, container: ui.Container, text: str):
        if self.cog.bot.user and self.cog.bot.user.avatar:
            container.add_item(ui.Section(
                ui.TextDisplay(text),
                accessory=ui.Thumbnail(self.cog.bot.user.avatar.url),
            ))
        else:
            container.add_item(ui.TextDisplay(text))

    def _build_ui(self):
        self.clear_items()
        c = ui.Container(accent_color=None)

        c.add_item(ui.TextDisplay(f"# {self.ctx.guild.name}"))
        c.add_item(ui.Separator())
        self._text_with_thumb(c, self._permissions_text())
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            f"**Executor:** {self.ctx.author.mention}\n**Target:** {self.member.mention}"
        ))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("Developed by AxioN Development"))
        c.add_item(ui.Separator())

        options = [
            discord.SelectOption(label=label, description=desc, value=key, default=(key in self.selected))
            for key, label, desc in PERMISSIONS
        ]
        select = ui.Select(
            placeholder="Choose Your Options",
            min_values=0,
            max_values=len(options),
            options=options,
        )
        select.callback = self.select_callback
        c.add_item(ui.ActionRow(select))

        all_btn     = ui.Button(label="Whitelist From All", style=discord.ButtonStyle.primary, emoji="<:Lovebite_Tick:1575858735887159316>")
        remove_btn  = ui.Button(label="Remove From All",    style=discord.ButtonStyle.danger,  emoji="<:crossout:1575858163004088370>")
        confirm_btn = ui.Button(label="Confirm",            style=discord.ButtonStyle.success, emoji="<:Lovebite_Tick:1575858735887159316>")
        all_btn.callback     = self.whitelist_all_callback
        remove_btn.callback  = self.remove_all_callback
        confirm_btn.callback = self.confirm_callback
        c.add_item(ui.ActionRow(all_btn, remove_btn, confirm_btn))

        self.add_item(c)

    async def select_callback(self, interaction: discord.Interaction):
        self.selected = set(interaction.data.get("values", [])) & set(PERM_KEYS)
        self._build_ui()
        await interaction.response.edit_message(view=self)

    async def whitelist_all_callback(self, interaction: discord.Interaction):
        self.selected = set(PERM_KEYS)
        self._build_ui()
        await interaction.response.edit_message(view=self)

    async def remove_all_callback(self, interaction: discord.Interaction):
        self.selected = set()
        self._build_ui()
        await interaction.response.edit_message(view=self)

    async def confirm_callback(self, interaction: discord.Interaction):
        if not self.selected:
            return await interaction.response.send_message(
                "Please select at least one permission before confirming.", ephemeral=True
            )

        db = self.cog.db
        gid, uid = self.ctx.guild.id, self.member.id

        # Column names come from the PERM_KEYS constant, never from user input.
        await db.execute(
            "INSERT OR IGNORE INTO whitelisted_users (guild_id, user_id) VALUES (?, ?)",
            (gid, uid),
        )
        set_clause = ", ".join(f"{k} = ?" for k in PERM_KEYS)
        values = [1 if k in self.selected else 0 for k in PERM_KEYS]
        await db.execute(
            f"UPDATE whitelisted_users SET {set_clause} WHERE guild_id = ? AND user_id = ?",
            (*values, gid, uid),
        )
        await db.commit()

        granted = ", ".join(f"**{PERM_LABELS[k]}**" for k in PERM_KEYS if k in self.selected)

        self.clear_items()
        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay(f"# {self.ctx.guild.name}"))
        c.add_item(ui.Separator())
        self._text_with_thumb(
            c,
            f"<:Lovebite_Tick:1575858735887159316> Successfully whitelisted {self.member.mention}!\n\n"
            f"**Granted Permissions:**\n{granted}",
        )
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            f"**Executor:** {self.ctx.author.mention}\n**Target:** {self.member.mention}"
        ))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("Developed by AxioN Development"))
        self.add_item(c)

        self.stop()
        await interaction.response.edit_message(view=self)


# ── Cog ───────────────────────────────────────────────────────────────────────

class Whitelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db: aiosqlite.Connection | None = None

    async def cog_load(self):
        self.db = await aiosqlite.connect('db/anti.db')
        await ensure_whitelist_tables(self.db)

    async def cog_unload(self):
        if self.db:
            await self.db.close()

    # ── Guard helpers (return True when the command should stop) ──────────────

    async def _send_error(self, ctx, title: str, body: str):
        await ctx.send(view=notice_view(title, body))

    async def _check_member_count(self, ctx) -> bool:
        if ctx.guild.member_count < MIN_MEMBERS:
            await self._send_error(
                ctx, "Error",
                f"<:crossout:1575858163004088370> | Your Server Doesn't Meet My {MIN_MEMBERS} Member Criteria",
            )
            return True
        return False

    async def _check_antinuke_enabled(self, ctx) -> bool:
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (ctx.guild.id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or not row[0]:
            await self._send_error(
                ctx,
                f"{ctx.guild.name} Security Settings <:875701greymoderatorroleicon:1575868227400110160>",
                "Ohh NO! looks like your server doesn't enabled security\n\n"
                "Current Status : <:disabled:1575866992366452831><:enable:1575867201808769227>\n\n"
                f"To enable use `{ctx.clean_prefix}antinuke enable`",
            )
            return True
        return False

    async def _is_extra_owner(self, ctx) -> bool:
        async with self.db.execute(
            "SELECT 1 FROM extraowners WHERE guild_id = ? AND owner_id = ?",
            (ctx.guild.id, ctx.author.id),
        ) as cur:
            return (await cur.fetchone()) is not None

    async def _check_owner_or_extra(self, ctx) -> bool:
        if ctx.author.id == ctx.guild.owner_id or await self._is_extra_owner(ctx):
            return False
        await self._send_error(
            ctx,
            "<:crossout:1575858163004088370> | Access Denied",
            "Only Server Owner or Extra Owner can Run this Command!",
        )
        return True

    async def _check_owner_extra_or_trusted(self, ctx) -> bool:
        if ctx.author.id == ctx.guild.owner_id or await self._is_extra_owner(ctx):
            return False
        async with self.db.execute(
            "SELECT 1 FROM trusted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, ctx.author.id),
        ) as cur:
            if await cur.fetchone():
                return False
        await self._send_error(
            ctx,
            "<:crossout:1575858163004088370> Access Denied",
            "Only Server Owner, Extra Owner, or Trusted Users can Run this Command!",
        )
        return True

    # ── whitelist ─────────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name='whitelist', aliases=['wl'],
        help="Whitelists a user from antinuke for a specific action.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def whitelist(self, ctx, member: discord.Member = None):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_extra_or_trusted(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        if not member:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist [2]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}whitelist <@user / id>",
                     "Add a user to the antinuke whitelist and choose\n"
                     "> which actions they are permitted to perform."),
                    (f"{p}wl <@user / id>", "Alias for the command above."),
                ],
            )

        async with self.db.execute(
            "SELECT 1 FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id),
        ) as cur:
            exists = await cur.fetchone()

        if exists:
            return await self._send_error(
                ctx, "Already Whitelisted",
                f"{member.mention} is already a whitelisted member, **Unwhitelist** the user and try again.",
            )

        # The row is only written when the user presses Confirm.
        await ctx.send(view=WhitelistLayoutView(self, ctx, member))

    # ── whitelisted ───────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name='whitelisted', aliases=['wlist'],
        help="Shows the list of whitelisted users.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def whitelisted(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT user_id FROM whitelisted_users WHERE guild_id = ?", (ctx.guild.id,)
        ) as cur:
            rows = await cur.fetchall()

        if not rows:
            return await self._send_error(ctx, "No Whitelisted Users", "No whitelisted users found.")

        text = ", ".join(f"<@{r[0]}>" for r in rows)
        if len(text) > 3800:
            text = text[:3800].rsplit(", ", 1)[0] + " …"

        await ctx.send(view=notice_view(f"Whitelisted Users for {ctx.guild.name}", text))

    # ── wlrole ────────────────────────────────────────────────────────────────

    @commands.hybrid_group(
        name="wlrole", invoke_without_command=True,
        help="Manage role whitelist for antinuke.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def wlrole(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Whitelist Role [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}wlrole add <@role / id>",    "Add a role to the antinuke role whitelist."),
                (f"{p}wlrole remove <@role / id>", "Remove a role from the antinuke role whitelist."),
                (f"{p}wlrole list",                "Show all roles currently whitelisted for antinuke."),
            ],
        )

    @wlrole.command(name="add", help="Adds a role to the antinuke role whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def wlrole_add(self, ctx, role: discord.Role = None):
        if await self._check_member_count(ctx):
            return

        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist Role — Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[(f"{p}wlrole add <@role / id>", "Add a role to the antinuke role whitelist.")],
            )

        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT 1 FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id),
        ) as cur:
            if await cur.fetchone():
                return await self._send_error(
                    ctx, "Already Whitelisted", f"{role.mention} is already whitelisted for antinuke."
                )

        await self.db.execute(
            "INSERT INTO whitelisted_roles (guild_id, role_id) VALUES (?, ?)",
            (ctx.guild.id, role.id),
        )
        await self.db.commit()

        await ctx.send(view=notice_view(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Role {role.mention} has been added to the antinuke whitelist.",
        ))

    @wlrole.command(name="remove", aliases=["rm"], help="Removes a role from the antinuke role whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def wlrole_remove(self, ctx, role: discord.Role = None):
        if await self._check_member_count(ctx):
            return

        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist Role — Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[(f"{p}wlrole remove <@role / id>", "Remove a role from the antinuke role whitelist.")],
            )

        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT 1 FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id),
        ) as cur:
            if not await cur.fetchone():
                return await self._send_error(
                    ctx, "Not Whitelisted", f"{role.mention} is not in the antinuke role whitelist."
                )

        await self.db.execute(
            "DELETE FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id),
        )
        await self.db.commit()

        await ctx.send(view=notice_view(
            "<:Lovebite_Tick:1575858735887159316> Success",
            f"Role {role.mention} has been removed from the antinuke whitelist.",
        ))

    @wlrole.command(name="list", help="Shows whitelisted roles for antinuke.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def wlrole_list(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT role_id FROM whitelisted_roles WHERE guild_id = ?", (ctx.guild.id,)
        ) as cur:
            rows = await cur.fetchall()

        if not rows:
            return await self._send_error(
                ctx, "No Whitelisted Roles", "No roles are currently whitelisted for antinuke."
            )

        text = ", ".join(f"<@&{r[0]}>" for r in rows)
        if len(text) > 3800:
            text = text[:3800].rsplit(", ", 1)[0] + " …"

        await ctx.send(view=notice_view(f"Whitelisted Roles for {ctx.guild.name}", text))

    # ── whitelistreset ────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name="whitelistreset", aliases=['wlreset'],
        help="Resets the whitelisted users.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.guild_only()
    async def whitelistreset(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT 1 FROM whitelisted_users WHERE guild_id = ? LIMIT 1", (ctx.guild.id,)
        ) as cur:
            if not await cur.fetchone():
                return await self._send_error(ctx, "No Whitelisted Users", "No whitelisted users found.")

        await self.db.execute("DELETE FROM whitelisted_users WHERE guild_id = ?", (ctx.guild.id,))
        await self.db.commit()

        await ctx.send(view=notice_view(
            "<:Lovebite_Tick:1575858735887159316> | Success",
            f"Removed all whitelisted members from {ctx.guild.name}",
        ))


async def setup(bot):
    await bot.add_cog(Whitelist(bot))
