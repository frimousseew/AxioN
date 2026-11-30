import re
import discord
from discord.ext import commands
from discord import ui

EMOJI_HOME  = "<:home:1127607405061079061>"
EMOJI_QUIT  = "<:del:1188108090499923999>"

INVITE_URL  = "https://discord.com/oauth2/authorize?client_id=1576153981326069783&permissions=8&integration_type=0&scope=bot"
SERVER_URL  = "https://discord.gg/4WdpTb9cB4"
WEBSITE_URL = "https://axionbotz.vercel.app/"

IS_COMPONENTS_V2 = 1 << 15


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _parse_emoji(emoji_str: str) -> dict | None:
    if not emoji_str:
        return None
    m = re.match(r"<(a?):(\w+):(\d+)>", emoji_str)
    if m:
        return {"name": m.group(2), "id": m.group(3), "animated": m.group(1) == "a"}
    return {"name": emoji_str}


def _build_categories(mapping: dict) -> list[dict]:
    cats = []
    for cog in mapping.keys():
        if (
            cog is None
            or not cog.__module__.startswith("cogs.axion")
            or not hasattr(cog, "help_custom")
        ):
            continue
        emoji, label, desc = cog.help_custom()
        cmds = [c for c in cog.get_commands() if not c.hidden]
        if not cmds:
            continue
        cats.append({"emoji": emoji, "label": label, "desc": desc, "cmds": cmds})
    return cats


# ─────────────────────────────────────────────────────────────────────────────
# Public API used by cogs/commands/help.py
# ─────────────────────────────────────────────────────────────────────────────

def generate_pages(
    mapping: dict,
    bot_name: str,
    bot_id: int,
    prefix: str,
    author_str: str,
    bot_avatar_url: str,
) -> tuple[list, list]:
    invite     = INVITE_URL.format(bot_id=bot_id)
    categories = _build_categories(mapping)

    # ── Page 0 – Home ─────────────────────────────────────────────────────────
    home: list[dict] = [
        {
            "type": 9,
            "components": [
                {"type": 10, "content": f"# Hey, I'm {bot_name}!"},
                {"type": 10, "content": "> An All In One Discord Companion.\n"},
            ],
            "accessory": {
                "type": 11,
                "media": {"url": bot_avatar_url},
                "description": f"{bot_name} Avatar",
            },
        },
        {"type": 14},
        {
            "type": 10,
            "content": (
                f"**Quick Stats:**\n"
                f"<a:black_dot:1575873976599707759> **Total Commands** `961`\n"
                f"<a:black_dot:1575873976599707759> **Prefix for this server**: `{prefix}`\n"
                f"<a:black_dot:1575873976599707759> **Type** `{prefix}help [module]` **for more info**\n"
            ),
        },
        {"type": 14},
        {
            "type": 10,
            "content": (
                "**Command Modules:**\n"
                f"> <:anti:1389892187805974558> `:` **Security**\n"
                f"> <:Mods:1199282520114593884> `:` **Utility**\n"
                f"> <:Partners:1199282537357381762> `:` **General**\n"
                f"> <:devs:1199284736032514120> `:` **Automod**\n"
                f"> <:volumehigh:1188203004646666320> `:` **Voicemaster**\n"
                f"> <:admin:1222100914203263006> `:` **Moderation**\n"
                f"> <:music:1127607386799083592> `:` **Music**\n"
                f"> <:utility:1232983033871728651> `:` **Roles**\n"
                f"> <:Homies:1199282532852699198> `:` **ReactionRoles**\n"
                f"> <:love:1222100917206388766> `:` **Booster**\n"
                f"> <:web:1227202453309751298> `:` **Verification**\n"
                f"> <:roles:1389892180402765844> `:` **Fun**\n"
                f"> <:profile:1224281268934414427> `:` **Games**\n"
                f"> <:ignore:1224281352988397630> `:` **Ignore**\n"
                f"> <:sponsor:1222100909769883698> `:` **Server**\n"
                f"> <:filter:1188187546321158184> `:` **Voice**\n"
                f"> <:welc:1188198497120423957> `:` **Welcomer**\n"
                f"> <:special:1199284052046389329> `:` **Giveaway**\n"
                f"> <:leave:1188193876817752164> `:` **Ticket**\n"
                f"> <:extra:1389892183401824287> `:` **Logging**\n"
                f"> <:Voters:1202910625269948497> `:` **Economy**\n"
                f"> <:autoplay:1188188713428209777> `:` **Metrics**\n"
                f"> <:premium:1225681906851512380> `:` **Tracker**\n"
                f"> <:Owners:1199282508269879346> `:` **Owner**"
            ),
        },
        {"type": 14},
    ]

    pages: list[list[dict]] = [home]

    for cat in categories:
        lines: list[str] = []
        for cmd in cat["cmds"]:
            if isinstance(cmd, commands.Group):
                lines.append(cmd.help or "No description provided.")
            else:
                params    = "".join(f" <{p}>" for p in cmd.clean_params)
                help_text = (cmd.help or "No description provided.").split("\n")[0]
                lines.append(f"`{prefix}{cmd.name}{params}` — {help_text}")

        cat_page: list[dict] = [
            {
                "type": 9,
                "components": [
                    {"type": 10, "content": f"## {cat['emoji']} {cat['label']}"},
                    {"type": 10, "content": cat["desc"] or "No description provided."},
                ],
                "accessory": {
                    "type": 11,
                    "media": {"url": bot_avatar_url},
                    "description": f"{bot_name} Avatar",
                },
            },
            {"type": 14},
            {"type": 10, "content": "\n".join(lines) if lines else "No commands available."},
            {"type": 14},
        ]
        pages.append(cat_page)

    options: list[dict] = [
        {
            "label": "Home",
            "value": "help_page_0",
            "emoji": {"name": "MekoHome", "id": "1512786476004544513"},
            "description": "Back to main menu",
        }
    ]
    for i, cat in enumerate(categories):
        opt: dict = {
            "label": cat["label"],
            "value": f"help_page_{i + 1}",
            "description": (cat["desc"] or "")[:50],
        }
        parsed = _parse_emoji(cat["emoji"])
        if parsed:
            opt["emoji"] = parsed
        options.append(opt)

    return pages, options


def build_payload(
    pages: list,
    options: list,
    index: int,
    bot_avatar: str,
    disabled: bool = False,
) -> dict:
    page_body = list(pages[index])

    select_row: dict = {
        "type": 1,
        "components": [
            {
                "type": 3,
                "custom_id": "help_select",
                "placeholder": "Choose a Category..",
                "options": options[:25],
                "disabled": disabled,
            }
        ],
    }

    link_row: dict = {
        "type": 1,
        "components": [
            {
                "type": 2, "style": 5,
                "label": "Support",
                "url": SERVER_URL,
                "disabled": disabled,
            },
            {
                "type": 2, "style": 5,
                "label": "Website",
                "url": WEBSITE_URL,
                "disabled": disabled,
            },
        ],
    }

    rows = [select_row]
    if index > 0:
        back_row: dict = {
            "type": 1,
            "components": [
                {
                    "type": 2, "style": 1,
                    "custom_id": "help_back_home",
                    "label": "Back to Home",
                    "emoji": {"name": "MekoHome", "id": "1512786476004544513"},
                    "disabled": disabled,
                }
            ],
        }
        rows.append(back_row)

    rows.append(link_row)

    container: dict = {
        "type": 17,
        "components": page_body + rows,
    }

    return {
        "flags": IS_COMPONENTS_V2,
        "components": [container],
    }


# ─────────────────────────────────────────────────────────────────────────────
# HelpLayout  (ui.LayoutView)
# ─────────────────────────────────────────────────────────────────────────────

class HelpLayout(ui.LayoutView):
    def __init__(self, mapping: dict, ctx: commands.Context, prefix: str = None):
        super().__init__(timeout=1200.0)
        self.mapping    = mapping
        self.ctx        = ctx
        self.prefix     = prefix or getattr(ctx, "prefix", ">")
        self.bot        = ctx.bot
        self.message    = None

        self.total_commands = len(set(self.bot.walk_commands()))
        self.categories     = self._build_categories()

        self.container = ui.Container()
        self.setup_home_content()
        self.add_item(self.container)

    # ─────────────────────────────────────────────────────────────────────────
    # Internal builders
    # ─────────────────────────────────────────────────────────────────────────

    def _build_categories(self) -> list:
        cats = []
        for cog in self.mapping.keys():
            if (
                cog is None
                or not cog.__module__.startswith("cogs.axion")
                or not hasattr(cog, "help_custom")
            ):
                continue
            emoji, label, desc = cog.help_custom()
            cmds = [c for c in cog.get_commands() if not c.hidden]
            if not cmds:
                continue
            cats.append({"emoji": emoji, "label": label, "desc": desc, "cmds": cmds})
        return cats

    def _make_select(self) -> ui.ActionRow:
        options = [
            discord.SelectOption(
                label="Home",
                value="home",
                emoji=discord.PartialEmoji.from_str(EMOJI_HOME),
                description="Back to main menu",
            )
        ]
        for i, cat in enumerate(self.categories):
            opt = discord.SelectOption(
                label=cat["label"],
                value=f"cat_{i}",
                description=cat["desc"][:50] if cat["desc"] else "",
            )
            try:
                opt.emoji = discord.PartialEmoji.from_str(cat["emoji"])
            except Exception:
                pass
            options.append(opt)

        select = ui.Select(
            custom_id="help_select",
            placeholder="Choose a Category..",
            options=options[:25],
        )
        select.callback = self._select_callback
        return ui.ActionRow(select)

    def _make_link_buttons(self) -> ui.ActionRow:
        support_btn = ui.Button(
            label="Support",
            style=discord.ButtonStyle.link,
            url=SERVER_URL,
        )
        website_btn = ui.Button(
            label="Website",
            style=discord.ButtonStyle.link,
            url=WEBSITE_URL,
        )
        return ui.ActionRow(support_btn, website_btn)

    def _make_back_button(self) -> ui.ActionRow:
        button = ui.Button(
            label="Back to Home",
            style=discord.ButtonStyle.primary,
            emoji=discord.PartialEmoji.from_str(EMOJI_HOME),
            custom_id="help_back_home",
        )
        button.callback = self._back_button_callback
        return ui.ActionRow(button)

    # ─────────────────────────────────────────────────────────────────────────
    # Page setup
    # ─────────────────────────────────────────────────────────────────────────

    def setup_home_content(self):
        self.container.clear_items()

        author         = self.ctx.author
        avatar_url     = author.avatar.url if author.avatar else "https://cdn.discordapp.com/embed/avatars/0.png"
        bot_avatar_url = self.bot.user.avatar.url if self.bot.user.avatar else "https://cdn.discordapp.com/embed/avatars/0.png"

        header_section = ui.Section(
            accessory=ui.Thumbnail(
                media=bot_avatar_url,
                description=f"{self.bot.user.name} Avatar",
            )
        )
        header_section.add_item(ui.TextDisplay(f"# {self.bot.user.name} Help!"))
        header_section.add_item(ui.TextDisplay("> An All In One Discord Companion.\n"))
        self.container.add_item(header_section)
        self.container.add_item(ui.Separator())

        self.container.add_item(ui.TextDisplay(
            f"**Quick Stats:**\n"
            f"<:dot:1495034586210500729> **{len(self.categories)}** Command Categories\n"
            f"<:dot:1495034586210500729> **{self.total_commands}** Total Commands\n"
            f"<:dot:1495034586210500729> **Fast & Reliable** Support"
        ))
        self.container.add_item(ui.Separator())

        self.container.add_item(ui.TextDisplay(
            f"<a:ButterflyWhite:1495034191098810469> Hey [{author.display_name}]({avatar_url})!\n"
            f"I'm **{self.bot.user.name}**, your all-in-one Discord companion.\n\n"
            f"     <:Arrow:1495034432934121523> Prefix for this server: `{self.prefix}`\n"
            f"     <:Arrow:1495034432934121523> Pick a category from the menu below!"
        ))
        self.container.add_item(ui.Separator())

        # Home page: select + link buttons only (no Back to Home)
        self.container.add_item(self._make_select())
        self.container.add_item(self._make_link_buttons())

    def setup_category_content(self, index: int):
        self.container.clear_items()
        cat            = self.categories[index]
        bot_avatar_url = self.bot.user.avatar.url if self.bot.user.avatar else "https://cdn.discordapp.com/embed/avatars/0.png"

        lines = []
        for cmd in cat["cmds"]:
            if isinstance(cmd, commands.Group):
                lines.append(cmd.help or "No description provided.")
            else:
                params    = "".join(f" <{p}>" for p in cmd.clean_params)
                help_text = (cmd.help or "No description provided.").split("\n")[0]
                lines.append(f"`{self.prefix}{cmd.name}{params}` — {help_text}")

        header_section = ui.Section(
            accessory=ui.Thumbnail(
                media=bot_avatar_url,
                description=f"{self.bot.user.name} Avatar",
            )
        )
        header_section.add_item(ui.TextDisplay(f"## {cat['emoji']} {cat['label']}"))
        header_section.add_item(ui.TextDisplay(cat["desc"] or "No description provided."))
        self.container.add_item(header_section)
        self.container.add_item(ui.Separator())

        self.container.add_item(ui.TextDisplay(
            "\n".join(lines) if lines else "No commands available."
        ))
        self.container.add_item(ui.Separator())

        # Category page: select + Back to Home (blue) + link buttons
        self.container.add_item(self._make_select())
        self.container.add_item(self._make_back_button())
        self.container.add_item(self._make_link_buttons())

    # ─────────────────────────────────────────────────────────────────────────
    # Callbacks
    # ─────────────────────────────────────────────────────────────────────────

    async def _back_button_callback(self, interaction: discord.Interaction):
        # Guard: only the command author may use this menu
        if interaction.user != self.ctx.author:
            await interaction.response.send_message(
                "<:crossx:1531646651163217920> Not your menu.", ephemeral=True
            )
            return

        self.setup_home_content()
        await interaction.response.edit_message(view=self)

    async def _select_callback(self, interaction: discord.Interaction):
        # Guard: only the command author may use this menu
        if interaction.user != self.ctx.author:
            await interaction.response.send_message(
                "<:crossx:1531646651163217920> Not your menu.", ephemeral=True
            )
            return

        value = (interaction.data or {}).get("values", ["home"])[0]
        if value == "home":
            self.setup_home_content()
        elif value.startswith("cat_"):
            try:
                self.setup_category_content(int(value.split("_")[1]))
            except (IndexError, ValueError):
                pass

        await interaction.response.edit_message(view=self)

    # ─────────────────────────────────────────────────────────────────────────
    # View-level hooks
    # ─────────────────────────────────────────────────────────────────────────

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        # Store the message reference on first interaction
        if not self.message:
            self.message = interaction.message
        # Let individual callbacks handle the author guard so they can
        # send their own ephemeral reply; always return True here.
        return True

    async def on_timeout(self):
        # Disable every interactive component inside ActionRows
        for item in self.container.items:
            if isinstance(item, ui.ActionRow):
                for sub in item.items:
                    if hasattr(sub, "disabled"):
                        sub.disabled = True
            elif hasattr(item, "disabled"):
                item.disabled = True

        self.container.add_item(ui.TextDisplay(
            "\n*<a:Warning3:1531646980735107122> Help session expired. "
            "Run the command again to use the menu.*"
        ))

        try:
            if self.message:
                await self.message.edit(view=self)
        except Exception:
            pass