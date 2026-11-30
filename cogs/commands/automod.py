import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
import aiosqlite
from utils.Tools import *

PLACEHOLDER = "https://cdn.discordapp.com/embed/avatars/0.png"


# ─────────────────────────── HELPER ─────────────────────────── #

def _cv2(content: str, footer: str = "-#  AxioN Development ", thumbnail_url: str = None) -> LayoutView:
    section = Section(
        TextDisplay(content),
        accessory=Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url or PLACEHOLDER), description="Thumbnail")
    )
    container = Container(section, Separator(), TextDisplay(footer))
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view


# ─────────────────────────── HELP VIEW ─────────────────────────── #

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


# ─────────────────────────── EMBED HELPER ─────────────────────────── #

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


# ─────────────────────────── AUTOMOD COG ─────────────────────────── #

class Automod(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.default_punishment = "Mute"
        self.bot.loop.create_task(self.init_db())

    async def init_db(self):
        async with aiosqlite.connect("db/automod.db") as db:
            await db.execute("""CREATE TABLE IF NOT EXISTS automod (
                guild_id INTEGER PRIMARY KEY, enabled INTEGER DEFAULT 0)""")
            await db.execute("""CREATE TABLE IF NOT EXISTS automod_punishments (
                guild_id INTEGER, event TEXT, punishment TEXT, PRIMARY KEY (guild_id, event))""")
            await db.execute("""CREATE TABLE IF NOT EXISTS automod_ignored (
                guild_id INTEGER, type TEXT, id INTEGER, PRIMARY KEY (guild_id, type, id))""")
            await db.execute("""CREATE TABLE IF NOT EXISTS automod_logging (
                guild_id INTEGER, log_channel INTEGER, PRIMARY KEY (guild_id))""")
            await db.commit()

    async def get_exempt_roles_channels(self, guild_id):
        async with aiosqlite.connect("db/automod.db") as db:
            rc = await db.execute("SELECT id FROM automod_ignored WHERE guild_id=? AND type='role'", (guild_id,))
            cc = await db.execute("SELECT id FROM automod_ignored WHERE guild_id=? AND type='channel'", (guild_id,))
            return ([discord.Object(i) for (i,) in await rc.fetchall()],
                    [discord.Object(i) for (i,) in await cc.fetchall()])

    async def is_automod_enabled(self, guild_id):
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute("SELECT enabled FROM automod WHERE guild_id=?", (guild_id,))
            r = await cur.fetchone()
            return r is not None and r[0] == 1

    async def update_punishments(self, guild_id, event, punishment):
        async with aiosqlite.connect("db/automod.db") as db:
            await db.execute("INSERT OR REPLACE INTO automod_punishments VALUES (?,?,?)", (guild_id, event, punishment))
            await db.commit()

    async def get_current_punishments(self, guild_id):
        async with aiosqlite.connect("db/automod.db") as db:
            async with db.execute(
                "SELECT event, punishment FROM automod_punishments WHERE guild_id=? AND event!='Anti NSFW link'",
                (guild_id,)
            ) as cur:
                return await cur.fetchall()

    async def is_anti_nsfw_enabled(self, guild_id):
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute(
                "SELECT punishment FROM automod_punishments WHERE guild_id=? AND event='Anti NSFW link'", (guild_id,))
            return await cur.fetchone() is not None

    def _role_check_failed(self, ctx):
        return ctx.author != ctx.guild.owner and ctx.author.top_role.position < ctx.guild.me.top_role.position

    def _access_denied(self):
        return _cv2("### <:crossout:1575858163004088370> Access Denied\n\n> Your top role must be at the **same** position or **higher** than my top role.")

    def _not_enabled(self, ctx):
        return _cv2(
            f"### Automod Not Enabled\n\n"
            f"> Your server hasn't enabled Automoderation.\n"
            f"> Use `{ctx.prefix}automod enable` to get started.")

    # ── Commands ─────────────────────────────────────────────────────

    @commands.hybrid_group(invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def automod(self, ctx):
        if ctx.subcommand_passed is not None:
            return
        p = ctx.clean_prefix
        await _send_help(
            ctx,
            title="Automod [8]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}automod enable",              "Enable Automod and choose which events to activate."),
                (f"{p}automod disable",             "Disable Automod and remove all settings."),
                (f"{p}automod punishment",          "Set the punishment type for each automod event."),
                (f"{p}automod config",              "View current Automod settings and punishments."),
                (f"{p}automod logging <#channel>",  "Set a channel to receive Automod action logs."),
                (f"{p}automod ignore",              "Manage whitelisted channels, roles and users."),
                (f"{p}automod unignore",            "Remove channels, roles and users from the whitelist."),
                (f"{p}automod ignore show",         "View all currently whitelisted items."),
            ],
        )

    @automod.command(name="enable", help="Enable Automod on the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    @commands.bot_has_permissions(manage_guild=True)
    async def enable(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx):
            return await ctx.send(view=self._access_denied())
        if await self.is_automod_enabled(guild_id):
            return await ctx.send(view=_cv2(
                f"### Already Enabled\n\n"
                f"> Automoderation is already active on **{ctx.guild.name}**.\n"
                f"> To disable use `{ctx.prefix}automod disable`"))

        events = ["Anti spam", "Anti caps", "Anti link", "Anti invites",
                  "Anti mass mention", "Anti emoji spam", "Anti NSFW link"]
        events_list = "\n".join(f"> {event}" for event in events)

        select = discord.ui.Select(
            placeholder="Select events to enable",
            min_values=1, max_values=len(events), custom_id="am_select",
            options=[discord.SelectOption(label=e, value=e) for e in events])
        all_btn    = discord.ui.Button(label="Enable All Events", style=discord.ButtonStyle.primary, custom_id="am_all")
        cancel_btn = discord.ui.Button(label="Cancel",            style=discord.ButtonStyle.danger,  custom_id="am_cancel")

        setup_view = discord.ui.LayoutView(timeout=60)
        bot_icon = self.bot.user.avatar.url if self.bot.user.avatar else PLACEHOLDER

        container = Container(
            Section(
                TextDisplay(
                    f"### <:information:1575869212755496970> {ctx.guild.name} — Automod Setup\n\n"
                    f"{events_list}\n\n"
                    f"> Select the events you want to enable below."),
                accessory=Thumbnail(media=discord.UnfurledMediaItem(url=bot_icon), description="Bot")),
            Separator(),
            discord.ui.ActionRow(select),
            discord.ui.ActionRow(all_btn, cancel_btn),
            TextDisplay("-#  AxioN Development "))

        async def on_select(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            await self._do_enable_automod(ctx, guild_id, list(select.values), interaction)

        async def on_all(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            await self._do_enable_automod(ctx, guild_id, events, interaction)

        async def on_cancel(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            await interaction.response.edit_message(
                view=_cv2("### Setup Cancelled\n\n> Automod setup has been cancelled."))

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for item in child.children:
                    cid = getattr(item, "custom_id", None)
                    if cid == "am_select":   item.callback = on_select
                    elif cid == "am_all":    item.callback = on_all
                    elif cid == "am_cancel": item.callback = on_cancel

        setup_view.add_item(container)
        await ctx.send(view=setup_view)

    async def _do_enable_automod(self, ctx, guild_id, selected_events, interaction):
        async with aiosqlite.connect("db/automod.db") as db:
            await db.execute("INSERT OR REPLACE INTO automod (guild_id, enabled) VALUES (?,1)", (guild_id,))
            for e in selected_events:
                await db.execute("INSERT OR REPLACE INTO automod_punishments VALUES (?,?,?)",
                                 (guild_id, e, self.default_punishment))
            await db.commit()

        if "Anti NSFW link" in selected_events:
            exempt_roles, exempt_channels = await self.get_exempt_roles_channels(guild_id)
            nsfw_kw = ["porn", "xxx", "adult", "sex", "nsfw", "xnxx", "onlyfans", "brazzers",
                       "xhamster", "xvideos", "pornhub", "redtube", "livejasmin", "youporn",
                       "tube8", "pornhat", "swxvid", "ixxx"]
            try:
                await interaction.guild.create_automod_rule(
                    name="Anti NSFW Links",
                    event_type=discord.AutoModRuleEventType.message_send,
                    trigger=discord.AutoModTrigger(type=discord.AutoModRuleTriggerType.keyword, keyword_filter=nsfw_kw),
                    actions=[discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message)],
                    enabled=True, exempt_roles=exempt_roles, exempt_channels=exempt_channels,
                    reason="Automod - Anti NSFW Link setup")
            except (discord.Forbidden, discord.HTTPException) as e:
                print(f"Automod rule error: {e}")

        all_events = ["Anti spam", "Anti caps", "Anti link", "Anti invites",
                      "Anti mass mention", "Anti emoji spam", "Anti NSFW link"]
        full = "\n".join(
            f"> `{'ON' if event in selected_events else 'OFF'}` {event}"
            for event in all_events
        )

        show_btn    = discord.ui.Button(label="Show Rules",             style=discord.ButtonStyle.secondary, custom_id="sr_show")
        logging_btn = discord.ui.Button(label="Enable Automod Logging", style=discord.ButtonStyle.success,   custom_id="sr_logging")

        result_view = discord.ui.LayoutView(timeout=None)
        bot_icon = self.bot.user.avatar.url if self.bot.user.avatar else PLACEHOLDER

        container = Container(
            Section(
                TextDisplay(f"### Automod Enabled Successfully\n\n{full}"),
                accessory=Thumbnail(media=discord.UnfurledMediaItem(url=bot_icon), description="Bot")),
            Separator(),
            discord.ui.ActionRow(show_btn, logging_btn),
            TextDisplay("-#  AxioN Development "))

        rules_map = {
            "Anti NSFW link":    "**Anti NSFW Link**\n> Takes action if message contains a NSFW link.\n> Default punishment: Block message (unchangeable)",
            "Anti caps":         "**Anti Caps**\n> Takes action if message contains >70% caps. Under 45 chars bypassed.\n> Default punishment: Mute (1 min)",
            "Anti link":         "**Anti Link**\n> Takes action if message contains a link. Invites/Spotify/GIFs bypassed.\n> Default punishment: Mute (7 min)",
            "Anti invites":      "**Anti Invites**\n> Takes action if message contains a Discord invite. Own server bypassed.\n> Default punishment: Mute (12 min)",
            "Anti emoji spam":   "**Anti Emoji Spam**\n> Takes action if message contains more than 5 emojis.\n> Default punishment: Mute (1 min)",
            "Anti mass mention": "**Anti Mass Mention**\n> Takes action if message contains more than 4 mentions.\n> Default punishment: Mute (3 min)",
            "Anti spam":         "**Anti Spam**\n> Takes action if more than 5 messages sent rapidly.\n> Default punishment: Mute (12 min)",
        }

        async def on_show(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            rules_text = "\n\n".join([rules_map[e] for e in selected_events if e in rules_map])
            await interaction.response.send_message(
                view=_cv2(f"### Enabled Automod Rules\n\n{rules_text}\n\n-# Punishment type is changeable except Anti NSFW."),
                ephemeral=True)

        async def on_logging(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            if not interaction.guild.me.guild_permissions.manage_channels:
                return await interaction.response.send_message(
                    view=_cv2("### Missing Permissions\n\n> I need `Manage Channels` to create a logging channel."), ephemeral=True)
            for ch in interaction.guild.channels:
                if ch.name == "axion-automod":
                    return await interaction.response.send_message(
                        view=_cv2("### Already Exists\n\n> A channel named `axion-automod` already exists."), ephemeral=True)
            try:
                overwrites = {
                    interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
                    interaction.guild.me:           discord.PermissionOverwrite(view_channel=True)}
                log_ch = await interaction.guild.create_text_channel("axion-automod", overwrites=overwrites)
                async with aiosqlite.connect("db/automod.db") as db:
                    await db.execute("INSERT OR REPLACE INTO automod_logging VALUES (?,?)", (interaction.guild.id, log_ch.id))
                    await db.commit()
                await interaction.response.send_message(
                    view=_cv2(f"### <:Lovebite_Tick:1575858735887159316> Logging Enabled\n\n> Logging channel {log_ch.mention} created."), ephemeral=True)
            except discord.HTTPException as e:
                await interaction.response.send_message(
                    view=_cv2(f"### Error\n\n> Failed to create channel: `{e}`"), ephemeral=True)

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for item in child.children:
                    cid = getattr(item, "custom_id", None)
                    if cid == "sr_show":      item.callback = on_show
                    elif cid == "sr_logging": item.callback = on_logging

        result_view.add_item(container)
        await interaction.response.edit_message(view=result_view)

    # ── punishment ───────────────────────────────────────────────────

    @automod.command(name="punishment", aliases=["punish"], help="Set the punishment for automod events.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def punishment(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))

        current = await self.get_current_punishments(guild_id)
        events  = [e for e, _ in current]
        pun_text = "\n".join([f"> **{e}** — `{p or 'None'}`" for e, p in current])
        bot_icon = self.bot.user.avatar.url if self.bot.user.avatar else PLACEHOLDER

        select = discord.ui.Select(
            placeholder="Select events to update punishment",
            custom_id="pun_select", min_values=1, max_values=len(events),
            options=[discord.SelectOption(label=e) for e in events])

        pun_view = discord.ui.LayoutView(timeout=60)
        container = Container(
            Section(
                TextDisplay(
                    f"### Current Automod Punishments — {ctx.guild.name}\n\n"
                    f"{pun_text}"),
                accessory=Thumbnail(media=discord.UnfurledMediaItem(url=bot_icon), description="Bot")),
            Separator(),
            discord.ui.ActionRow(select),
            TextDisplay("-# Keep the default (Mute) to prevent raids without kicking or banning."))

        async def on_select(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            chosen = list(select.values)
            mute_btn = discord.ui.Button(label="Mute", style=discord.ButtonStyle.secondary, custom_id="p_mute")
            kick_btn = discord.ui.Button(label="Kick", style=discord.ButtonStyle.danger,    custom_id="p_kick")
            ban_btn  = discord.ui.Button(label="Ban",  style=discord.ButtonStyle.danger,    custom_id="p_ban")
            btn_view = discord.ui.LayoutView(timeout=30)
            btn_container = Container(
                TextDisplay(
                    f"### Select Punishment\n\n"
                    f"> Applying to: {', '.join(f'`{e}`' for e in chosen)}\n"
                    f"> Choose a punishment below."),
                Separator(),
                discord.ui.ActionRow(mute_btn, kick_btn, ban_btn),
                TextDisplay("-#  AxioN Development "))

            def make_cb(pname):
                async def cb(bi: discord.Interaction):
                    if bi.user != ctx.author:
                        return await bi.response.send_message(
                            view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
                    for ev in chosen:
                        await self.update_punishments(guild_id, ev, pname)
                    updated  = await self.get_current_punishments(guild_id)
                    new_text = "\n".join([f"> **{e}** — `{p or 'None'}`" for e, p in updated])
                    await bi.response.edit_message(
                        view=_cv2(f"### <:Lovebite_Tick:1575858735887159316> Punishments Updated\n\n{new_text}\n\n-# Run the command again to modify further."))
                return cb

            for child in btn_container.children:
                if isinstance(child, discord.ui.ActionRow):
                    for item in child.children:
                        cid = getattr(item, "custom_id", None)
                        if cid == "p_mute":   item.callback = make_cb("Mute")
                        elif cid == "p_kick": item.callback = make_cb("Kick")
                        elif cid == "p_ban":  item.callback = make_cb("Ban")

            btn_view.add_item(btn_container)
            await interaction.response.edit_message(view=btn_view)

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for item in child.children:
                    if getattr(item, "custom_id", None) == "pun_select":
                        item.callback = on_select

        pun_view.add_item(container)
        await ctx.send(view=pun_view)

    # ── ignore group ─────────────────────────────────────────────────

    @automod.group(name="ignore", aliases=["exempt", "whitelist", "wl"], invoke_without_command=True, help="Manage whitelisted roles, channels and users.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    async def ignore(self, ctx):
        if ctx.subcommand_passed is not None:
            return
        p = ctx.clean_prefix
        await _send_help(
            ctx,
            title="Automod Ignore [4]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}automod ignore channel <#channel>", "Add a channel to the automod whitelist."),
                (f"{p}automod ignore role <@role>",        "Add a role to the automod whitelist."),
                (f"{p}automod ignore user <@user>",        "Add a user to the automod whitelist."),
                (f"{p}automod ignore show",                "View all whitelisted channels, roles and users."),
                (f"{p}automod ignore reset",               "Clear all whitelisted items."),
            ],
        )

    @ignore.command(name="channel", help="Add a channel to the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def ignore_channel(self, ctx, channel: discord.TextChannel):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute("SELECT 1 FROM automod_ignored WHERE guild_id=? AND type='channel' AND id=?", (guild_id, channel.id))
            if await cur.fetchone():
                return await ctx.send(view=_cv2(
                    f"### Already Whitelisted\n\n> {channel.mention} is already in the ignore list.\n"
                    f"> Use `{ctx.prefix}automod unignore channel {channel.mention}` to remove it."))
            cnt = (await (await db.execute("SELECT COUNT(*) FROM automod_ignored WHERE guild_id=? AND type='channel'", (guild_id,))).fetchone())[0]
            if cnt >= 10:
                return await ctx.send(view=_cv2("### Limit Reached\n\n> You can only ignore up to **10** channels."))
            await db.execute("INSERT OR REPLACE INTO automod_ignored VALUES (?,'channel',?)", (guild_id, channel.id))
            await db.commit()
        if await self.is_anti_nsfw_enabled(guild_id):
            try:
                for rule in await ctx.guild.fetch_automod_rules():
                    if rule.name == "Anti NSFW Links":
                        await rule.edit(exempt_channels=list(rule.exempt_channels) + [channel], reason="automod ignore")
                        break
            except discord.HTTPException: pass
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Channel Whitelisted\n\n"
            f"> {channel.mention} added to the ignore list.\n"
            f"> Use `{ctx.prefix}automod ignore show` to view the full list."))

    @ignore.command(name="role", help="Add a role to the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def ignore_role(self, ctx, role: discord.Role):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute("SELECT 1 FROM automod_ignored WHERE guild_id=? AND type='role' AND id=?", (guild_id, role.id))
            if await cur.fetchone():
                return await ctx.send(view=_cv2(
                    f"### Already Whitelisted\n\n> {role.mention} is already in the ignore list.\n"
                    f"> Use `{ctx.prefix}automod unignore role {role.mention}` to remove it."))
            cnt = (await (await db.execute("SELECT COUNT(*) FROM automod_ignored WHERE guild_id=? AND type='role'", (guild_id,))).fetchone())[0]
            if cnt >= 10:
                return await ctx.send(view=_cv2("### Limit Reached\n\n> You can only ignore up to **10** roles."))
            await db.execute("INSERT OR REPLACE INTO automod_ignored VALUES (?,'role',?)", (guild_id, role.id))
            await db.commit()
        if await self.is_anti_nsfw_enabled(guild_id):
            try:
                for rule in await ctx.guild.fetch_automod_rules():
                    if rule.name == "Anti NSFW Links":
                        await rule.edit(exempt_roles=list(rule.exempt_roles) + [role], reason="automod ignore")
                        break
            except discord.HTTPException: pass
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Role Whitelisted\n\n"
            f"> {role.mention} added to the ignore list.\n"
            f"> Use `{ctx.prefix}automod ignore show` to view the full list."))

    @ignore.command(name="user", help="Add a user to the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def ignore_user(self, ctx, user: discord.Member):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute(
                "SELECT 1 FROM automod_ignored WHERE guild_id=? AND type='user' AND id=?", (guild_id, user.id))
            if await cur.fetchone():
                return await ctx.send(view=_cv2(
                    f"### Already Whitelisted\n\n> {user.mention} is already in the ignore list.\n"
                    f"> Use `{ctx.prefix}automod unignore user {user.mention}` to remove them."))
            cnt = (await (await db.execute(
                "SELECT COUNT(*) FROM automod_ignored WHERE guild_id=? AND type='user'", (guild_id,))).fetchone())[0]
            if cnt >= 10:
                return await ctx.send(view=_cv2("### Limit Reached\n\n> You can only ignore up to **10** users."))
            await db.execute("INSERT OR REPLACE INTO automod_ignored VALUES (?,'user',?)", (guild_id, user.id))
            await db.commit()
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> User Whitelisted\n\n"
            f"> {user.mention} (`{user.id}`) added to the ignore list.\n"
            f"> Automod will no longer take action against this user.\n"
            f"> Use `{ctx.prefix}automod ignore show` to view the full list."))

    # ── ignore show ───────────────────────────────────────────────────

    @ignore.command(name="show", aliases=["view", "list", "config"], help="Show the whitelisted roles, channels and users.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def ignore_show(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute("SELECT type, id FROM automod_ignored WHERE guild_id=?", (guild_id,))
            items = await cur.fetchall()
        if not items:
            return await ctx.send(view=_cv2("### No Ignored Items\n\n> No ignored channels, roles or users found for this server."))
        channels, roles, users = [], [], []
        for t, i in items:
            if t == "channel":
                ch = ctx.guild.get_channel(i)
                channels.append(f"{ch.mention} (ID: {ch.id})" if ch else f"Deleted Channel (ID: {i})")
            elif t == "role":
                r = ctx.guild.get_role(i)
                roles.append(f"{r.mention} (ID: {r.id})" if r else f"Deleted Role (ID: {i})")
            elif t == "user":
                m = ctx.guild.get_member(i)
                users.append(f"{m.mention} (ID: {m.id})" if m else f"Left Member (ID: {i})")
        await ctx.send(view=_cv2(
            f"### Ignored Channels, Roles & Users — {ctx.guild.name}\n\n"
            f"**Channels:**\n{chr(10).join(channels) if channels else 'None'}\n\n"
            f"**Roles:**\n{chr(10).join(roles) if roles else 'None'}\n\n"
            f"**Users:**\n{chr(10).join(users) if users else 'None'}"))

    @ignore.command(name="reset", help="Reset the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def ignore_reset(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            await db.execute("DELETE FROM automod_ignored WHERE guild_id=?", (guild_id,))
            await db.commit()
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Whitelist Reset\n\n"
            f"> All ignored channels, roles and users have been cleared.\n"
            f"> Use `{ctx.prefix}automod config` to view current settings."))

    # ── unignore group ────────────────────────────────────────────────

    @automod.group(name="unignore", aliases=["unwhitelist", "unwl"], invoke_without_command=True, help="Remove channels, roles and users from the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def unignore(self, ctx):
        if ctx.subcommand_passed is not None:
            return
        p = ctx.clean_prefix
        await _send_help(
            ctx,
            title="Automod Unignore [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}automod unignore channel <#channel>", "Remove a channel from the automod whitelist."),
                (f"{p}automod unignore role <@role>",        "Remove a role from the automod whitelist."),
                (f"{p}automod unignore user <@user>",        "Remove a user from the automod whitelist."),
            ],
        )

    @unignore.command(name="channel", help="Remove a channel from the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def unignore_channel(self, ctx, channel: discord.TextChannel):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        if await self.is_anti_nsfw_enabled(guild_id):
            try:
                for rule in await ctx.guild.fetch_automod_rules():
                    if rule.name == "Anti NSFW Links":
                        await rule.edit(exempt_channels=[c for c in rule.exempt_channels if c.id != channel.id], reason="automod unignore")
                        break
            except discord.HTTPException: pass
        async with aiosqlite.connect("db/automod.db") as db:
            result = await db.execute("DELETE FROM automod_ignored WHERE guild_id=? AND type='channel' AND id=?", (guild_id, channel.id))
            await db.commit()
        if result.rowcount > 0:
            await ctx.send(view=_cv2(f"### <:Lovebite_Tick:1575858735887159316> Success\n\n> {channel.mention} removed from the ignore list."))
        else:
            await ctx.send(view=_cv2(f"### Not Found\n\n> {channel.mention} is not in the automod ignore list."))

    @unignore.command(name="role", help="Remove a role from the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def unignore_role(self, ctx, role: discord.Role):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        if await self.is_anti_nsfw_enabled(guild_id):
            try:
                for rule in await ctx.guild.fetch_automod_rules():
                    if rule.name == "Anti NSFW Links":
                        await rule.edit(exempt_roles=[r for r in rule.exempt_roles if r.id != role.id], reason="automod unignore")
                        break
            except discord.HTTPException: pass
        async with aiosqlite.connect("db/automod.db") as db:
            result = await db.execute("DELETE FROM automod_ignored WHERE guild_id=? AND type='role' AND id=?", (guild_id, role.id))
            await db.commit()
        if result.rowcount > 0:
            await ctx.send(view=_cv2(f"### <:Lovebite_Tick:1575858735887159316> Success\n\n> {role.mention} removed from the ignore list."))
        else:
            await ctx.send(view=_cv2(f"### Not Found\n\n> {role.mention} is not in the automod ignore list."))

    @unignore.command(name="user", help="Remove a user from the whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def unignore_user(self, ctx, user: discord.Member):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            result = await db.execute(
                "DELETE FROM automod_ignored WHERE guild_id=? AND type='user' AND id=?", (guild_id, user.id))
            await db.commit()
        if result.rowcount > 0:
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Success\n\n"
                f"> {user.mention} (`{user.id}`) removed from the ignore list.\n"
                f"> Automod will now take action against this user normally."))
        else:
            await ctx.send(view=_cv2(
                f"### Not Found\n\n> {user.mention} is not in the automod ignore list."))

    # ── disable ───────────────────────────────────────────────────────

    @automod.command(name="disable", help="Disable Automod in the server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def disable(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))

        yes_btn = discord.ui.Button(label="Yes, Disable", style=discord.ButtonStyle.danger,    custom_id="cd_yes")
        no_btn  = discord.ui.Button(label="Cancel",       style=discord.ButtonStyle.secondary, custom_id="cd_no")

        confirm_view = discord.ui.LayoutView(timeout=30)
        bot_icon = self.bot.user.avatar.url if self.bot.user.avatar else PLACEHOLDER

        container = Container(
            Section(
                TextDisplay(
                    "### Disable Automod — Confirmation\n\n"
                    "> **Are you sure you want to disable Automod?**\n"
                    "> This will remove all event settings, punishments,\n"
                    "> ignored roles/channels/users, and logging channel data."),
                accessory=Thumbnail(media=discord.UnfurledMediaItem(url=bot_icon), description="Bot")),
            Separator(),
            discord.ui.ActionRow(yes_btn, no_btn),
            TextDisplay("-# Click **Yes, Disable** to confirm or **Cancel** to abort."))

        async def on_yes(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            async with aiosqlite.connect("db/automod.db") as db:
                for table in ["automod", "automod_punishments", "automod_ignored", "automod_logging"]:
                    await db.execute(f"DELETE FROM {table} WHERE guild_id=?", (guild_id,))
                await db.commit()
            for rule in await ctx.guild.fetch_automod_rules():
                if rule.name == "Anti NSFW Links":
                    try: await rule.delete(reason="Automod disabled")
                    except (discord.Forbidden, discord.HTTPException): pass
            await interaction.response.edit_message(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Automod Disabled\n\n"
                f"> Automod has been successfully disabled for **{ctx.guild.name}**.\n"
                f"> All settings, punishments, and logs have been removed.\n"
                f"> To re-enable use `{ctx.prefix}automod enable`."))

        async def on_no(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message(
                    view=_cv2("### Unauthorized\n\n> Only the command author can interact."), ephemeral=True)
            await interaction.response.edit_message(
                view=_cv2("### Cancelled\n\n> Automod disable has been cancelled."))

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for item in child.children:
                    cid = getattr(item, "custom_id", None)
                    if cid == "cd_yes":  item.callback = on_yes
                    elif cid == "cd_no": item.callback = on_no

        confirm_view.add_item(container)
        await ctx.send(view=confirm_view)

    # ── config ────────────────────────────────────────────────────────

    @automod.command(name="config", aliases=["settings", "show", "view"], help="View Automod settings.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def config(self, ctx):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))

        current  = await self.get_current_punishments(guild_id)
        pun_text = "\n".join([f"> **{e}** — `{p or 'None'}`" for e, p in current])
        if await self.is_anti_nsfw_enabled(guild_id):
            pun_text += "\n> **Anti NSFW Links** — `Block Message`"

        async with aiosqlite.connect("db/automod.db") as db:
            cur = await db.execute("SELECT log_channel FROM automod_logging WHERE guild_id=?", (guild_id,))
            row = await cur.fetchone()
        if row and row[0]:
            lc = ctx.guild.get_channel(row[0])
            log_text = lc.mention if lc else "Deleted Channel"
        else:
            log_text = "No logging channel set"

        thumbnail = ctx.guild.icon.url if ctx.guild.icon else (self.bot.user.avatar.url if self.bot.user.avatar else PLACEHOLDER)
        await ctx.send(view=_cv2(
            f"### Automod Config — {ctx.guild.name}\n\n"
            f"{pun_text}\n\n"
            f"> **Logging Channel:** {log_text}\n\n"
            f"-# Manage punishment types with `automod punishment`.",
            thumbnail_url=thumbnail))

    # ── logging ───────────────────────────────────────────────────────

    @automod.command(name="logging", help="Set the logging channel for Automod events.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def logging(self, ctx, channel: discord.TextChannel):
        guild_id = ctx.guild.id
        if self._role_check_failed(ctx): return await ctx.send(view=self._access_denied())
        if not await self.is_automod_enabled(guild_id): return await ctx.send(view=self._not_enabled(ctx))
        async with aiosqlite.connect("db/automod.db") as db:
            await db.execute("INSERT OR REPLACE INTO automod_logging VALUES (?,?)", (guild_id, channel.id))
            await db.commit()
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> Logging Channel Set\n\n"
            f"> Automod logging set to {channel.mention}.\n"
            f"> Use `{ctx.prefix}automod config` to view current settings."))

    # ── events ────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_remove(self, guild):
        async with aiosqlite.connect("db/automod.db") as db:
            for table in ["automod", "automod_punishments", "automod_ignored", "automod_logging"]:
                await db.execute(f"DELETE FROM {table} WHERE guild_id=?", (guild.id,))
            await db.commit()


async def setup(bot):
    await bot.add_cog(Automod(bot))