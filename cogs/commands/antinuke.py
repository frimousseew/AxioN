import discord
from discord.ext import commands
from discord import ui
import aiosqlite
from utils.Tools import *

# ── Constants ─────────────────────────────────────────────────────────────────

DEFAULT_LIMITS = {
    'ban': 3,
    'kick': 3,
    'channel_create': 2,
    'channel_delete': 1,
    'channel_update': 5,
    'role_create': 3,
    'role_delete': 2,
    'role_update': 5,
    'member_update': 5,
    'guild_update': 2,
    'webhook_create': 2,
    'webhook_delete': 2,
    'webhook_update': 3,
    'integration': 2,
    'prune': 1,
}

TIME_WINDOW = 60
ACCENT = 0x0BA7FF
SECURITY_ROLE_NAME = "AxioN Prime Security"

ALL_MODULES: dict[str, str] = {
    'ban':            'Anti Ban',
    'kick':           'Anti Kick',
    'bot':            'Anti Bot',
    'channel_create': 'Anti Channel Create',
    'channel_delete': 'Anti Channel Delete',
    'channel_update': 'Anti Channel Update',
    'everyone':       'Anti Everyone/Here',
    'role_create':    'Anti Role Create',
    'role_delete':    'Anti Role Delete',
    'role_update':    'Anti Role Update',
    'member_update':  'Anti Member Update',
    'guild_update':   'Anti Guild Update',
    'integration':    'Anti Integration',
    'webhook_create': 'Anti Webhook Create',
    'webhook_delete': 'Anti Webhook Delete',
    'webhook_update': 'Anti Webhook Update',
    'prune':          'Anti Prune',
    'auto_recovery':  'Auto Recovery',
}

PUNISHMENT_TEXT = (
    "**Anti Ban:** Ban\n"
    "**Anti Kick:** Ban\n"
    "**Anti Bot:** Ban the bot inviter\n"
    "**Anti Channel Create/Delete/Update:** Ban\n"
    "**Anti Everyone/Here:** Remove message & 1-hour timeout\n"
    "**Anti Role Create/Delete/Update:** Ban\n"
    "**Anti Member Update:** Ban\n"
    "**Anti Guild Update:** Ban\n"
    "**Anti Integration:** Ban\n"
    "**Anti Webhook Create/Delete/Update:** Ban\n"
    "**Anti Prune:** Ban\n"
    "**Auto Recovery:** Automatically recover damaged channels, roles & settings\n\n"
    "-# In the case of member updates, action is taken only if the role contains "
    "dangerous permissions such as Ban Members, Administrator, Manage Guild, "
    "Manage Channels, Manage Roles, Manage Webhooks, or Mention Everyone."
)


def _module_line(key: str, enabled: bool) -> str:
    label = ALL_MODULES[key]
    status = "ON" if enabled else "OFF"
    return f"> `{status}` {label}"


def _modules_text(enabled_set: set[str]) -> str:
    special_modules = {"bot", "integration", "prune", "auto_recovery"}
    groups = (
        ("Security Filters", [key for key in ALL_MODULES if key not in special_modules]),
        ("Additional Filters", [key for key in ALL_MODULES if key in special_modules]),
    )
    return "\n\n".join(
        f"**{title}**\n" + "\n".join(_module_line(key, key in enabled_set) for key in keys)
        for title, keys in groups
    )


# ── Small view helpers ────────────────────────────────────────────────────────

def notice_view(title: str, body: str, accent: int | None = None) -> ui.LayoutView:
    """Simple 'title + separator + body' Components V2 message."""
    lv = ui.LayoutView()
    c = ui.Container(accent_color=accent)
    c.add_item(ui.TextDisplay(f"# {title}"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(body))
    lv.add_item(c)
    return lv


def add_text_with_thumb(container: ui.Container, text: str, bot: commands.Bot) -> None:
    """Adds text, with the bot avatar as a thumbnail if it has one."""
    if bot.user and bot.user.avatar:
        container.add_item(
            ui.Section(ui.TextDisplay(text), accessory=ui.Thumbnail(bot.user.avatar.url))
        )
    else:
        container.add_item(ui.TextDisplay(text))


def status_view(bot: commands.Bot, guild_name: str, info: str) -> ui.LayoutView:
    lv = ui.LayoutView()
    c = ui.Container(accent_color=None)
    c.add_item(ui.TextDisplay(f"# Security Settings For {guild_name}"))
    c.add_item(ui.Separator())
    add_text_with_thumb(c, info, bot)
    lv.add_item(c)
    return lv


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


async def send_help(ctx, title, description, commands_info, page="Page 1/1"):
    embed = _help_embed(title, description, commands_info, ctx, page)
    view = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── Punishment types (ephemeral) ──────────────────────────────────────────────

async def show_punishment_types(interaction: discord.Interaction):
    lv = ui.LayoutView()
    c = ui.Container(accent_color=None)
    c.add_item(ui.TextDisplay("# Punishment Types for Unwhitelisted Admins/Mods"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(PUNISHMENT_TEXT))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(
        "-# These punishment types are fixed and assigned as required "
        "to ensure guild security/protection."
    ))
    lv.add_item(c)
    await interaction.response.send_message(view=lv, ephemeral=True)


# ── Module select view ────────────────────────────────────────────────────────

class ModuleSelectView(ui.LayoutView):
    """Shown after `antinuke enable`. Pick modules, then Confirm."""

    def __init__(self, cog: "Antinuke", ctx: commands.Context, enabled: set[str] | None = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.ctx = ctx
        self.enabled_modules: set[str] = set(ALL_MODULES) if enabled is None else set(enabled)
        self._rebuild()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these controls.", ephemeral=True
            )
            return False
        return True

    def _rebuild(self) -> None:
        self.clear_items()

        # Preview
        preview = ui.Container(accent_color=ACCENT)
        preview.add_item(ui.TextDisplay(f"# Security Settings For {self.ctx.guild.name}"))
        preview.add_item(ui.Separator())
        add_text_with_thumb(
            preview,
            f"**Module Status**\n\n{_modules_text(self.enabled_modules)}",
            self.cog.bot,
        )
        self.add_item(preview)

        # Controls
        ctrl = ui.Container(accent_color=None)
        ctrl.add_item(ui.TextDisplay("**Select Modules to Enable**"))
        ctrl.add_item(ui.Separator())
        ctrl.add_item(ui.TextDisplay(
            f"-# Enabled: **{len(self.enabled_modules)} / {len(ALL_MODULES)}**  —  "
            "Choose modules below, then press **Confirm**."
        ))
        ctrl.add_item(ui.Separator(visible=False))

        options = [
            discord.SelectOption(label=label, value=key, default=(key in self.enabled_modules))
            for key, label in ALL_MODULES.items()
        ]
        select = ui.Select(
            placeholder=f"Choose modules (1 – {len(options)})…",
            min_values=0,
            max_values=len(options),
            options=options,
        )
        select.callback = self._sel_callback
        ctrl.add_item(ui.ActionRow(select))

        confirm_btn = ui.Button(label="Confirm & Enable", style=discord.ButtonStyle.success)
        all_btn     = ui.Button(label="Select All",       style=discord.ButtonStyle.secondary)
        none_btn    = ui.Button(label="Deselect All",     style=discord.ButtonStyle.secondary)
        cancel_btn  = ui.Button(label="Cancel",           style=discord.ButtonStyle.danger)
        confirm_btn.callback = self._confirm_cb
        all_btn.callback     = self._all_cb
        none_btn.callback    = self._none_cb
        cancel_btn.callback  = self._cancel_cb
        ctrl.add_item(ui.ActionRow(confirm_btn, all_btn, none_btn, cancel_btn))
        self.add_item(ctrl)

    async def _sel_callback(self, interaction: discord.Interaction):
        self.enabled_modules = set(interaction.data.get("values", []))
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _all_cb(self, interaction: discord.Interaction):
        self.enabled_modules = set(ALL_MODULES)
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _none_cb(self, interaction: discord.Interaction):
        self.enabled_modules = set()
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _cancel_cb(self, interaction: discord.Interaction):
        self.stop()
        try:
            await interaction.message.delete()
        except Exception:
            await interaction.response.defer()

    async def _confirm_cb(self, interaction: discord.Interaction):
        guild = self.ctx.guild
        guild_id = guild.id
        await interaction.response.defer()

        # Security role
        try:
            target_pos = max(guild.me.top_role.position - 1, 1)
            role = discord.utils.get(guild.roles, name=SECURITY_ROLE_NAME)
            if role is None:
                role = await guild.create_role(
                    name=SECURITY_ROLE_NAME,
                    color=discord.Color(ACCENT),
                    permissions=discord.Permissions(administrator=True),
                    hoist=False,
                    mentionable=False,
                    reason="Antinuke setup — security role",
                )
            await guild.edit_role_positions(positions={role: target_pos})
            if role not in guild.me.roles:
                await guild.me.add_roles(role)
        except discord.Forbidden:
            pass
        except Exception as e:
            print(f"[Antinuke] Role setup warning: {e}")

        # Save
        db = self.cog.db
        await db.execute(
            "INSERT OR REPLACE INTO antinuke (guild_id, status) VALUES (?, ?)",
            (guild_id, True),
        )
        await self.cog.enable_limit_settings(guild_id)
        await db.execute("DELETE FROM antinuke_modules WHERE guild_id = ?", (guild_id,))
        for mod in self.enabled_modules:
            await db.execute(
                "INSERT INTO antinuke_modules (guild_id, module) VALUES (?, ?)",
                (guild_id, mod),
            )
        await db.commit()

        try:
            from cogs.antinuke.database_migration import migrate_whitelist_table
            await migrate_whitelist_table()
        except Exception:
            pass

        # Final view
        done_view = ui.LayoutView()
        done = ui.Container(accent_color=ACCENT)
        done.add_item(ui.TextDisplay("# Security Setup Done"))
        done.add_item(ui.Separator())
        done.add_item(ui.TextDisplay(
            f"Antinuke is enabled for **{guild.name}**.\n"
            f"Active filters: **{len(self.enabled_modules)} / {len(ALL_MODULES)}**.\n\n"
            "**Tip:** Keep the bot's role above the roles and channels it needs to protect."
        ))
        done.add_item(ui.Separator())
        add_text_with_thumb(
            done,
            _modules_text(self.enabled_modules),
            self.cog.bot,
        )
        done.add_item(ui.Separator())
        done.add_item(ui.TextDisplay(
            "-# Protection settings saved | Powered by AxioN Development"
        ))
        pun_btn = ui.Button(label="Show Punishment Types", style=discord.ButtonStyle.primary)
        pun_btn.callback = show_punishment_types
        done.add_item(ui.ActionRow(pun_btn))
        done_view.add_item(done)

        self.stop()
        await interaction.edit_original_response(view=done_view)


# ── Disable confirmation view ─────────────────────────────────────────────────

class DisableConfirmView(ui.LayoutView):
    def __init__(self, cog: "Antinuke", ctx: commands.Context):
        super().__init__(timeout=120)
        self.cog = cog
        self.ctx = ctx

        c = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("# Disable Antinuke"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay(
            "<a:Warning3:1531646980735107122> **Are you sure you want to disable Antinuke?**\n\n"
            "This will remove all protection from your server. "
            "Your server will be vulnerable to attacks."
        ))
        c.add_item(ui.Separator())
        confirm = ui.Button(label="Confirm Disable", style=discord.ButtonStyle.danger)
        cancel  = ui.Button(label="Cancel",          style=discord.ButtonStyle.secondary)
        confirm.callback = self._confirm
        cancel.callback  = self._cancel
        c.add_item(ui.ActionRow(confirm, cancel))
        self.add_item(c)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id or not await self.cog._is_authorized(interaction):
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True
            )
            return False
        return True

    async def _confirm(self, interaction: discord.Interaction):
        await interaction.response.defer()
        guild = interaction.guild
        try:
            db = self.cog.db
            await db.execute("DELETE FROM antinuke WHERE guild_id = ?", (guild.id,))
            await db.execute("DELETE FROM antinuke_modules WHERE guild_id = ?", (guild.id,))
            await db.commit()
            await self.cog.disable_limit_settings(guild.id)

            try:
                sec_role = discord.utils.get(guild.roles, name=SECURITY_ROLE_NAME)
                if sec_role:
                    await sec_role.delete(reason="Antinuke disabled")
            except Exception as e:
                print(f"[Antinuke] Error deleting security role: {e}")

            self.stop()
            await interaction.edit_original_response(view=status_view(
                self.cog.bot, guild.name,
                "Successfully disabled Antinuke for this server.\n\n"
                "Current Status: <:disabled:1575866992366452831> Disabled\n\n"
                "To Enable use `antinuke enable`",
            ))
        except Exception as e:
            await interaction.followup.send(f"Error disabling Antinuke: `{e}`", ephemeral=True)

    async def _cancel(self, interaction: discord.Interaction):
        self.stop()
        await interaction.response.edit_message(view=notice_view(
            "Antinuke Disable Cancelled",
            "Antinuke disable has been cancelled. Your server remains protected.",
        ))


# ── Cog ───────────────────────────────────────────────────────────────────────

class Antinuke(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.theme = 0x1A1818
        self.db: aiosqlite.Connection | None = None

    async def cog_load(self):
        await self.initialize_db()

    async def cog_unload(self):
        if self.db:
            await self.db.close()

    # ── DB ────────────────────────────────────────────────────────────────

    async def initialize_db(self):
        self.db = await aiosqlite.connect("db/anti.db")
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke (
                guild_id INTEGER PRIMARY KEY,
                status   BOOLEAN
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS limit_settings (
                guild_id     INTEGER,
                action_type  TEXT,
                action_limit INTEGER,
                time_window  INTEGER,
                PRIMARY KEY (guild_id, action_type)
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke_modules (
                guild_id INTEGER,
                module   TEXT,
                PRIMARY KEY (guild_id, module)
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS extraowners (
                guild_id INTEGER,
                owner_id INTEGER,
                PRIMARY KEY (guild_id, owner_id)
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke_log (
                guild_id   INTEGER PRIMARY KEY,
                channel_id INTEGER
            )
        """)
        await self.db.commit()

    async def enable_limit_settings(self, guild_id):
        try:
            for action, limit in DEFAULT_LIMITS.items():
                await self.db.execute(
                    "INSERT OR REPLACE INTO limit_settings "
                    "(guild_id, action_type, action_limit, time_window) VALUES (?, ?, ?, ?)",
                    (guild_id, action, limit, TIME_WINDOW),
                )
            await self.db.commit()
        except Exception as e:
            print(f"[Antinuke] Error enabling limit settings: {e}")

    async def disable_limit_settings(self, guild_id):
        try:
            await self.db.execute("DELETE FROM limit_settings WHERE guild_id = ?", (guild_id,))
            await self.db.commit()
        except Exception as e:
            print(f"[Antinuke] Error disabling limit settings: {e}")

    async def get_log_channel(self, guild_id: int) -> int | None:
        async with self.db.execute(
            "SELECT channel_id FROM antinuke_log WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def send_log(
        self,
        guild: discord.Guild,
        action_type: str,
        attacker: discord.Member | discord.User | None,
        extra_fields: dict[str, str],
        reverted: bool,
        punishment: str,
    ):
        """Send a formatted antinuke log to the guild's log channel."""
        channel_id = await self.get_log_channel(guild.id)
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if channel is None:
            return

        lv = ui.LayoutView()
        cont = ui.Container(accent_color=ACCENT)
        cont.add_item(ui.TextDisplay(f"## {action_type}"))
        cont.add_item(ui.Separator())

        lines = []
        if attacker:
            lines.append(f"**Attacker:** {attacker.mention} ( {attacker.id} )")
        for name, val in extra_fields.items():
            lines.append(f"**{name}:** {val}")
        lines.append(f"**Reverted:** {'Yes' if reverted else 'No'}")
        lines.append(f"**Action:** {punishment}")
        cont.add_item(ui.TextDisplay("\n".join(lines)))
        lv.add_item(cont)

        try:
            await channel.send(view=lv)
        except Exception as e:
            print(f"[Antinuke] Failed to send log: {e}")

    # ── Permission guard ──────────────────────────────────────────────────

    async def _is_authorized(self, ctx_or_interaction) -> bool:
        if isinstance(ctx_or_interaction, commands.Context):
            uid = ctx_or_interaction.author.id
        else:
            uid = ctx_or_interaction.user.id
        guild = ctx_or_interaction.guild

        if uid == guild.owner_id:
            return True
        async with self.db.execute(
            "SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?",
            (guild.id, uid),
        ) as cur:
            return (await cur.fetchone()) is not None

    async def _deny(self, ctx):
        await ctx.send(view=notice_view(
            "<:crossout:1575858163004088370> | Access Denied",
            "Only Server Owner or Extra Owner can run this command!",
        ))

    async def _is_enabled(self, guild_id: int) -> bool:
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        return bool(row[0]) if row else False

    # ── antinuke (root) ───────────────────────────────────────────────────

    @commands.hybrid_group(
        name="antinuke",
        aliases=["antiwizz", "anti"],
        invoke_without_command=True,
        help="Enables/Disables Anti-Nuke Module in the server",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await self._deny(ctx)

        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Antinuke [4]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}antinuke enable",
                 "Enable Antinuke and choose which modules to activate\n"
                 "> for this server."),
                (f"{p}antinuke disable",
                 "Disable Antinuke and remove all server protection."),
                (f"{p}antinuke logging [#channel]",
                 "Set or view the channel where antinuke events are logged.\n"
                 "> Omit the channel to see the current setting."),
                (f"{p}antinuke logging disable",
                 "Stop logging antinuke events entirely."),
            ],
        )

    # ── antinuke enable ───────────────────────────────────────────────────

    @antinuke.command(name="enable", help="Enable Antinuke for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_enable(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await self._deny(ctx)

        guild_id = ctx.guild.id

        if await self._is_enabled(guild_id):
            async with self.db.execute(
                "SELECT module FROM antinuke_modules WHERE guild_id = ?", (guild_id,)
            ) as cur:
                saved = {r[0] for r in await cur.fetchall()}

            if saved >= set(ALL_MODULES):
                return await ctx.send(view=status_view(
                    self.bot, ctx.guild.name,
                    "Antinuke is already enabled for this server.\n\n"
                    "To disable it, use `antinuke disable`.",
                ))
            # Partially enabled → let them edit modules
            return await ctx.send(view=ModuleSelectView(self, ctx, enabled=saved))

        if not ctx.guild.me.guild_permissions.administrator:
            return await ctx.send(view=notice_view(
                "Antinuke Setup",
                "Setup failed: the bot needs **Administrator** permission.",
            ))

        await ctx.send(view=ModuleSelectView(self, ctx))

    # ── antinuke disable ──────────────────────────────────────────────────

    @antinuke.command(name="disable", help="Disable Antinuke for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_disable(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await self._deny(ctx)

        if not await self._is_enabled(ctx.guild.id):
            return await ctx.send(view=status_view(
                self.bot, ctx.guild.name,
                "Looks like your server hasn't enabled Antinuke.\n\n"
                "Current Status: <:disabled:1575866992366452831> Disabled\n\n"
                "To Enable use `antinuke enable`",
            ))

        await ctx.send(view=DisableConfirmView(self, ctx))

    # ── antinuke logging ──────────────────────────────────────────────────

    @antinuke.command(
        name="logging",
        aliases=["log", "logs"],
        help="Set a channel for antinuke action logs.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_logging(self, ctx: commands.Context, channel: str = None):
        if not await self._is_authorized(ctx):
            return await self._deny(ctx)

        guild_id = ctx.guild.id

        # No argument → show current setting
        if channel is None:
            ch_id = await self.get_log_channel(guild_id)
            p = ctx.clean_prefix
            if ch_id:
                info = [
                    (f"{p}antinuke logging #channel", "Change the log channel to a different one."),
                    (f"{p}antinuke logging disable",  "Stop logging antinuke events entirely."),
                ]
                desc = f"Currently logging to <#{ch_id}>"
            else:
                info = [(f"{p}antinuke logging #channel", "Set a text channel to receive antinuke logs.")]
                desc = "No log channel is currently set."
            return await send_help(ctx, "Antinuke Logging [2]", desc, info)

        # Disable keyword
        if channel.lower() in ("disable", "off", "none", "remove"):
            await self.db.execute("DELETE FROM antinuke_log WHERE guild_id = ?", (guild_id,))
            await self.db.commit()
            return await ctx.send(view=notice_view(
                "Antinuke Logging", "✅ Antinuke logging has been **disabled**."
            ))

        # Convert to a text channel ourselves
        try:
            target = await commands.TextChannelConverter().convert(ctx, channel)
        except commands.BadArgument:
            return await ctx.send(view=notice_view(
                "Antinuke Logging",
                "<a:WARN:1575859117623353424> Invalid channel. "
                "Please mention a text channel or provide its ID.",
            ))

        perms = target.permissions_for(ctx.guild.me)
        if not perms.send_messages or not perms.view_channel:
            return await ctx.send(view=notice_view(
                "Antinuke Logging",
                f"<a:WARN:1575859117623353424> I don't have permission to send "
                f"messages in {target.mention}. Please fix my permissions first.",
            ))

        await self.db.execute(
            "INSERT OR REPLACE INTO antinuke_log (guild_id, channel_id) VALUES (?, ?)",
            (guild_id, target.id),
        )
        await self.db.commit()

        await ctx.send(view=notice_view(
            "Antinuke Logging",
            f"✅ Antinuke log channel set to {target.mention}\n\n"
            "-# All future antinuke actions will be logged there.",
            accent=ACCENT,
        ))

        try:
            await target.send(view=notice_view(
                "Antinuke Logging Enabled",
                f"This channel has been set as the antinuke log channel for **{ctx.guild.name}**.\n"
                f"Set by: {ctx.author.mention} ( {ctx.author.id} )",
                accent=ACCENT,
            ))
        except Exception:
            pass


async def setup(bot):
    await bot.add_cog(Antinuke(bot))