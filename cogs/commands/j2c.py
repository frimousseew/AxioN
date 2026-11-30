import re
import json
import os
import traceback

import discord
from discord.ext import commands
from discord.http import Route
from typing import List, Optional

# ── Branding ──────────────────────────────────────────────────────────────────
FOOTER_TEXT = "Powered by AxioN Development"
FOOTER_ICON = (
    "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"
)
INTERFACE_IMAGE_URL = (
    "https://media.discordapp.net/attachments/1575910402804424806/"
    "1576886426375557260/Gemini_Generated_Image_3vpbf53vpbf53vpb.jpg"
    "?ex=6b0e8d6d&is=6b0d3bed&hm=53b02dd749a8dd67ee60729582d60692b1b6dcb779e0052e0261baf1146186ef"
    "&format=webp&width=2048&height=348"
)

CONFIG_PATH = "voice_configs.json"

# ── Component type IDs ────────────────────────────────────────────────────────
TYPE_ACTION_ROW   = 1
TYPE_BUTTON       = 2
TYPE_TEXT_DISPLAY = 10
TYPE_MEDIA_GALLERY = 12
TYPE_SEPARATOR    = 14
TYPE_CONTAINER    = 17

STYLE_SECONDARY = 2
STYLE_DANGER    = 4

IS_COMPONENTS_V2 = 1 << 15

# ── Custom emoji strings ──────────────────────────────────────────────────────
E = {
    "lock":     "<:lock:1471542200310432027>",
    "unlock":   "<:unlock:1475671389905358929>",
    "hide":     "<:hide:1475671394833666118>",
    "unhide":   "<:unhide:1475671400785383575>",
    "rename":   "<:rename:1475671404933419109>",
    "limit":    "<:limit:1475671408741711872>",
    "mute":     "<:mute:1475671412554465435>",
    "unmute":   "<:unmute:1475671423396741312>",
    "deafen":   "<:deafen:1475671419361693696>",
    "undeafen": "<:undefen:1475671416006377472>",
    "permit":   "<:region:1475671435983716524>",
    "ban":      "<:banuser:1475671428589420565>",
    "region":   "<:Region:1576885362771623986>",
    "transfer": "<:transfer:1475671432724746301>",
    "claim":    "<:claim:1475673709930090496>",
}

BUTTON_DEFINITIONS = {
    "tv_lock":     {"name": "Lock",      "emoji": E["lock"],     "desc": "Lock voice channel",                            "style": STYLE_SECONDARY},
    "tv_unlock":   {"name": "Unlock",    "emoji": E["unlock"],   "desc": "Unlock voice channel",                          "style": STYLE_SECONDARY},
    "tv_hide":     {"name": "Hide",      "emoji": E["hide"],     "desc": "Hide voice channel",                            "style": STYLE_SECONDARY},
    "tv_reveal":   {"name": "Reveal",    "emoji": E["unhide"],   "desc": "Reveal voice channel",                          "style": STYLE_SECONDARY},
    "tv_rename":   {"name": "Rename",    "emoji": E["rename"],   "desc": "Rename voice channel",                          "style": STYLE_SECONDARY},
    "tv_limit":    {"name": "Limit",     "emoji": E["limit"],    "desc": "Set user limit",                                "style": STYLE_SECONDARY},
    "tv_mute":     {"name": "Mute",      "emoji": E["mute"],     "desc": "Mute a user",                                   "style": STYLE_SECONDARY},
    "tv_unmute":   {"name": "Unmute",    "emoji": E["unmute"],   "desc": "Unmute a user",                                 "style": STYLE_SECONDARY},
    "tv_deafen":   {"name": "Deafen",    "emoji": E["deafen"],   "desc": "Deafen a user",                                 "style": STYLE_SECONDARY},
    "tv_undeafen": {"name": "Undeafen",  "emoji": E["undeafen"], "desc": "Undeafen a user",                               "style": STYLE_SECONDARY},
    "tv_permit":   {"name": "Permit",    "emoji": E["permit"],   "desc": "Permit a user",                                 "style": STYLE_SECONDARY},
    "tv_ban":      {"name": "Ban",       "emoji": E["ban"],      "desc": "Ban a user",                                    "style": STYLE_SECONDARY},
    "tv_region":   {"name": "Region",    "emoji": E["region"],   "desc": "Change voice channel region",                   "style": STYLE_SECONDARY},
    "tv_transfer": {"name": "Transfer",  "emoji": E["transfer"], "desc": "Transfer ownership",                            "style": STYLE_SECONDARY},
    "tv_claim":    {"name": "Claim",     "emoji": E["claim"],    "desc": "Claim ownership",                               "style": STYLE_SECONDARY},
}

DEFAULT_BUTTON_IDS = list(BUTTON_DEFINITIONS.keys())

# Shown instead of the custom Region emoji if the bot cannot see that emoji.
# A button whose only content is an unusable emoji can render blank/invisible.
REGION_FALLBACK_EMOJI = "🌐"
BUTTONS_VERSION = 2   # v2 = the Region button exists in every saved button list

# ── Emoji helpers ─────────────────────────────────────────────────────────────
_CUSTOM_RE = re.compile(r"<a?:([^:]+):(\d+)>")

def _emoji_obj(emoji_str: str) -> dict:
    m = _CUSTOM_RE.match(emoji_str.strip())
    if m:
        return {"name": m.group(1), "id": m.group(2)}
    return {"name": emoji_str.strip()}

def _btn(custom_id: str, emoji_str: str, style: int = STYLE_SECONDARY) -> dict:
    return {
        "type":      TYPE_BUTTON,
        "style":     style,
        "custom_id": custom_id,
        "emoji":     _emoji_obj(emoji_str),
    }

# ── Safe reply helper ─────────────────────────────────────────────────────────
async def _reply(interaction: discord.Interaction, content: str) -> None:
    try:
        if interaction.response.is_done():
            await interaction.followup.send(content, ephemeral=True)
        else:
            await interaction.response.send_message(content, ephemeral=True)
    except Exception as exc:
        print(f"[TempVoice] _reply error: {exc}")

# ── ✅ FIXED: build_interface_payload ─────────────────────────────────────────
# Structure (matches image exactly):
#   Separator (line) after title
#   Image guide between title and buttons
#   Separator (line) between buttons and footer
def _button_for(bid: str, bot: Optional[commands.Bot] = None) -> dict:
    info  = BUTTON_DEFINITIONS[bid]
    emoji = info["emoji"]
    if bid == "tv_region" and bot is not None:
        m = _CUSTOM_RE.match(emoji)
        if m and bot.get_emoji(int(m.group(2))) is None:
            print("[TempVoice] Region emoji is not available to the bot - using fallback emoji")
            emoji = REGION_FALLBACK_EMOJI
    return _btn(bid, emoji, info["style"])


def build_interface_payload(button_ids: Optional[List[str]] = None,
                            bot: Optional[commands.Bot] = None) -> dict:
    if button_ids is None:
        button_ids = DEFAULT_BUTTON_IDS
    button_ids = [bid for bid in button_ids if bid in BUTTON_DEFINITIONS]
    if not button_ids:
        button_ids = DEFAULT_BUTTON_IDS

    action_rows = []
    for i in range(0, len(button_ids), 5):
        action_rows.append({
            "type": TYPE_ACTION_ROW,
            "components": [_button_for(bid, bot) for bid in button_ids[i : i + 5]],
        })

    return {
        "flags": IS_COMPONENTS_V2,
        "components": [
            {
                "type": TYPE_CONTAINER,
                "components": [
                    # Title
                    {"type": TYPE_TEXT_DISPLAY, "content": "## VoiceMaster Interface"},
                    # ── line after title ──────────────────────────────────
                    {"type": TYPE_SEPARATOR, "divider": True, "spacing": 1},
                    # Image guide
                    {
                        "type": TYPE_MEDIA_GALLERY,
                        "items": [{"media": {"url": INTERFACE_IMAGE_URL}}],
                    },
                    # ── line before buttons ───────────────────────────────
                    {"type": TYPE_SEPARATOR, "divider": True, "spacing": 1},
                    # Button rows
                    *action_rows,
                    # ── line after buttons ────────────────────────────────
                    {"type": TYPE_SEPARATOR, "divider": True, "spacing": 1},
                    # Footer
                    {"type": TYPE_TEXT_DISPLAY, "content": f"-# {FOOTER_TEXT}"},
                ],
            }
        ],
    }


# ── ✅ FIXED: build_info_payload ──────────────────────────────────────────────
# Same separator pattern: line after title, line before footer.
def build_info_payload(title: str, description: str) -> dict:
    """Generic Components V2 informational message (no interactive buttons)."""
    return {
        "flags": IS_COMPONENTS_V2,
        "components": [
            {
                "type": TYPE_CONTAINER,
                "components": [
                    # Title
                    {"type": TYPE_TEXT_DISPLAY, "content": f"## {title}"},
                    # ── line after title ──────────────────────────────────
                    {"type": TYPE_SEPARATOR, "divider": True, "spacing": 1},
                    # Body
                    {"type": TYPE_TEXT_DISPLAY, "content": description},
                    # ── line before footer ────────────────────────────────
                    {"type": TYPE_SEPARATOR, "divider": True, "spacing": 1},
                    # Footer
                    {"type": TYPE_TEXT_DISPLAY, "content": f"-# {FOOTER_TEXT}"},
                ],
            }
        ],
    }


# ── Send helpers ──────────────────────────────────────────────────────────────
async def send_interface(bot: commands.Bot, channel, button_ids: Optional[List[str]] = None) -> dict:
    payload = build_interface_payload(button_ids, bot)
    route   = Route("POST", "/channels/{channel_id}/messages", channel_id=channel.id)
    try:
        response = await bot.http.request(route, json=payload)
        print(f"[TempVoice] <:Lovebite_Tick:1575858735887159316> Interface sent to #{channel.name}")
        return response
    except discord.HTTPException as exc:
        print(f"[TempVoice] <:crossx:1531646651163217920> HTTP {exc.status}: {exc.text}")
        traceback.print_exc()
        raise


async def send_info_message(bot: commands.Bot, channel, title: str, description: str) -> None:
    payload = build_info_payload(title, description)
    route   = Route("POST", "/channels/{channel_id}/messages", channel_id=channel.id)
    try:
        await bot.http.request(route, json=payload)
    except discord.HTTPException as exc:
        print(f"[TempVoice] send_info_message HTTP {exc.status}: {exc.text}")
        raise


async def delete_interface_message(bot: commands.Bot, channel_id: int, message_id: int) -> None:
    try:
        route = Route(
            "DELETE", "/channels/{channel_id}/messages/{message_id}",
            channel_id=channel_id, message_id=message_id,
        )
        await bot.http.request(route)
        print(f"[TempVoice] Deleted old interface message {message_id} in channel {channel_id}")
    except discord.HTTPException as exc:
        print(f"[TempVoice] Failed to delete old interface {message_id} in channel {channel_id}: {exc.status}")


# ── Button selection view ─────────────────────────────────────────────────────
class ButtonSelectionView(discord.ui.View):
    def __init__(self, author: discord.Member, bot: commands.Bot, channel,
                 save_callback, default: Optional[List[str]] = None):
        super().__init__(timeout=120)
        self.author        = author
        self.bot           = bot
        self.channel       = channel
        self.save_callback = save_callback
        self.default       = default or DEFAULT_BUTTON_IDS

        options = [
            discord.SelectOption(
                label=info["name"],
                value=bid,
                description=info["desc"],
                default=(bid in self.default),
            )
            for bid, info in BUTTON_DEFINITIONS.items()
        ]

        sel = discord.ui.Select(
            placeholder="Select the buttons for your VoiceMaster interface...",
            min_values=1,
            max_values=len(options),
            options=options,
            custom_id="voicemaster_button_select",
        )
        sel.callback = self.select_buttons
        self.add_item(sel)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await _reply(interaction, "Only the setup initiator can choose buttons.")
            return False
        return True

    async def on_timeout(self) -> None:
        for item in self.children:
            item.disabled = True

    async def select_buttons(self, interaction: discord.Interaction):
        selected = interaction.data.get("values", []) if interaction.data else []
        await interaction.response.defer(ephemeral=True)
        try:
            message_data = await send_interface(self.bot, self.channel, selected)
            await self.save_callback(selected, message_data)
            await interaction.followup.send(
                "VoiceMaster interface updated with your selected buttons.",
                ephemeral=True,
            )
        except Exception as exc:
            await interaction.followup.send(f"Failed to send the interface: {exc}", ephemeral=True)
        self.stop()


# ── User Select View ──────────────────────────────────────────────────────────
class UserSelectView(discord.ui.View):
    """Ephemeral view with a searchable member dropdown for VC actions."""

    def __init__(self, action_type: str, channel: discord.VoiceChannel, owner: discord.Member):
        super().__init__(timeout=60)
        self.action_type = action_type
        self.channel     = channel
        self.owner       = owner

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="🔍 Search and select a server member…",
        min_values=1,
        max_values=1,
    )
    async def user_select(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        if interaction.user.id != self.owner.id:
            return await _reply(interaction, "<:crossx:1531646651163217920> Only the channel owner can do this.")

        member = interaction.guild.get_member(select.values[0].id)
        if not member:
            return await _reply(interaction, "<:crossx:1531646651163217920> Member not found in this server.")

        action = self.action_type
        try:
            if action == "Transfer":
                await self.channel.set_permissions(member, manage_channels=True, connect=True, view_channel=True)
                await self.channel.set_permissions(self.owner, manage_channels=False)
                msg = f"{E['transfer']} Ownership transferred to {member.mention}."

            elif action == "Ban":
                await self.channel.set_permissions(member, connect=False, view_channel=False)
                if member in self.channel.members:
                    await member.move_to(None)
                msg = f"{E['ban']} {member.mention} has been **Banned** from the channel."

            elif action == "Permit":
                await self.channel.set_permissions(member, connect=True, speak=True, view_channel=True)
                msg = f"{E['permit']} {member.mention} has been **Permitted**."

            elif action == "Mute":
                if member in self.channel.members:
                    await member.edit(mute=True)
                msg = f"{E['mute']} {member.mention} has been **Muted**."

            elif action == "Unmute":
                if member in self.channel.members:
                    await member.edit(mute=False)
                msg = f"{E['unmute']} {member.mention} has been **Unmuted**."

            elif action == "Deafen":
                if member in self.channel.members:
                    await member.edit(deafen=True)
                msg = f"{E['deafen']} {member.mention} has been **Deafened**."

            elif action == "Undeafen":
                if member in self.channel.members:
                    await member.edit(deafen=False)
                msg = f"{E['undeafen']} {member.mention} has been **Undeafened**."

            else:
                msg = "<:Lovebite_Tick:1575858735887159316> Done."

            self.stop()
            await interaction.response.edit_message(content=msg, view=None)

        except Exception as exc:
            print(f"[TempVoice] UserSelectView({action}) error: {exc}")
            traceback.print_exc()
            await _reply(interaction, "<:crossx:1531646651163217920> Something went wrong. Please try again.")

    async def on_timeout(self):
        pass


class RegionSelectView(discord.ui.View):
    def __init__(self, channel: discord.VoiceChannel, owner: discord.Member):
        super().__init__(timeout=60)
        self.channel = channel
        self.owner = owner

        options = [
            discord.SelectOption(label="Automatic", value="automatic"),
            discord.SelectOption(label="Amsterdam", value="amsterdam"),
            discord.SelectOption(label="Brazil", value="brazil"),
            discord.SelectOption(label="Europe", value="europe"),
            discord.SelectOption(label="Hong Kong", value="hongkong"),
            discord.SelectOption(label="India", value="india"),
            discord.SelectOption(label="Japan", value="japan"),
            discord.SelectOption(label="Rotterdam", value="rotterdam"),
            discord.SelectOption(label="Singapore", value="singapore"),
            discord.SelectOption(label="South Africa", value="southafrica"),
            discord.SelectOption(label="Sydney", value="sydney"),
            discord.SelectOption(label="US Central", value="us-central"),
            discord.SelectOption(label="US East", value="us-east"),
            discord.SelectOption(label="US South", value="us-south"),
            discord.SelectOption(label="US West", value="us-west"),
        ]
        select = discord.ui.Select(
            placeholder="Choose a voice region...",
            min_values=1,
            max_values=1,
            options=options,
        )
        select.callback = self.select_region
        self.add_item(select)

    async def select_region(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner.id:
            return await _reply(interaction, "Only the channel owner can change its region.")

        values = interaction.data.get("values", []) if interaction.data else []
        selected = values[0] if values else None
        if selected is None:
            return await _reply(interaction, "<:crossx:1531646651163217920> No region was selected.")

        region = None if selected == "automatic" else selected
        try:
            await self.channel.edit(rtc_region=region)
            label = "Automatic" if region is None else selected.replace("-", " ").title()
            await interaction.response.edit_message(
                content=f"{E['region']} Voice region set to **{label}**.",
                view=None,
            )
        except Exception as exc:
            print(f"[TempVoice] RegionSelectView error: {exc}")
            traceback.print_exc()
            await _reply(interaction, "<:crossx:1531646651163217920> Failed to change the voice region.")


# ── Modals ────────────────────────────────────────────────────────────────────
class RenameModal(discord.ui.Modal, title="Rename Your VC"):
    name_input = discord.ui.TextInput(
        label="New Channel Name", placeholder="My Chill Zone", min_length=1)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            if not interaction.user.voice or not interaction.user.voice.channel:
                return await _reply(interaction, "<:crossx:1531646651163217920> You must be in a voice channel.")
            new_name = self.name_input.value
            await interaction.user.voice.channel.edit(name=f"| {new_name}")
            await _reply(interaction, f"{E['rename']} Channel renamed to **{new_name}**.")
        except Exception as exc:
            print(f"[TempVoice] RenameModal error: {exc}")
            await _reply(interaction, "<:crossx:1531646651163217920> Failed to rename. Please try again.")

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        print(f"[TempVoice] RenameModal.on_error: {error}")
        await _reply(interaction, "<:crossx:1531646651163217920> An unexpected error occurred.")


class LimitModal(discord.ui.Modal, title="Set User Limit"):
    limit_input = discord.ui.TextInput(
        label="User Limit (0 = No Limit)", placeholder="0", max_length=2)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            if not interaction.user.voice or not interaction.user.voice.channel:
                return await _reply(interaction, "<:crossx:1531646651163217920> You must be in a voice channel.")
            val = self.limit_input.value.strip()
            if not val.isdigit():
                return await _reply(interaction, "<:crossx:1531646651163217920> Numbers only.")
            await interaction.user.voice.channel.edit(user_limit=int(val))
            await _reply(interaction, f"{E['limit']} User limit set to **{val}**.")
        except Exception as exc:
            print(f"[TempVoice] LimitModal error: {exc}")
            await _reply(interaction, "<:crossx:1531646651163217920> Failed to set limit. Please try again.")

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        print(f"[TempVoice] LimitModal.on_error: {error}")
        await _reply(interaction, "<:crossx:1531646651163217920> An unexpected error occurred.")


# ── Cog ───────────────────────────────────────────────────────────────────────
class TempVoice(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot     = bot
        self.configs = self._load()
        self._migrate()

    def _migrate(self) -> None:
        """Older saved button lists were written before the Region button existed,
        so the interface kept leaving it out. Add it once to every saved list."""
        changed = False
        for conf in self.configs.values():
            if not isinstance(conf, dict) or conf.get("buttons_v", 1) >= BUTTONS_VERSION:
                continue
            saved = set(conf.get("buttons", DEFAULT_BUTTON_IDS))
            saved.add("tv_region")
            conf["buttons"]   = [b for b in DEFAULT_BUTTON_IDS if b in saved]
            conf["buttons_v"] = BUTTONS_VERSION
            changed = True
        if changed:
            self._save()
            print("[TempVoice] Added the Region button to saved interface layouts")

    def _load(self) -> dict:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH) as f:
                return json.load(f)
        return {}

    def _save(self) -> None:
        with open(CONFIG_PATH, "w") as f:
            json.dump(self.configs, f, indent=4)

    def _embed(self, title: str, description: str) -> discord.Embed:
        e = discord.Embed(title=title, description=description)
        e.set_footer(text=FOOTER_TEXT, icon_url=FOOTER_ICON)
        return e

    def _is_admin(self, ctx: commands.Context) -> bool:
        return (
            ctx.guild.owner_id == ctx.author.id
            or ctx.author.guild_permissions.administrator
        )

    # ── Owner guard ───────────────────────────────────────────────────────────
    async def _check_owner(self, interaction: discord.Interaction) -> bool:
        v = interaction.user.voice
        if v is None or v.channel is None:
            await _reply(interaction, "<:crossx:1531646651163217920> You must be in a voice channel!")
            return False
        if "| " not in v.channel.name:
            await _reply(interaction, "<:crossx:1531646651163217920> You must be in your temporary voice channel!")
            return False
        if not v.channel.permissions_for(interaction.user).manage_channels:
            await _reply(interaction, "<:crossx:1531646651163217920> Only the channel owner can do this.")
            return False
        return True

    # ── Interaction dispatcher ────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = interaction.data.get("custom_id", "")
        if not custom_id.startswith("tv_"):
            return
        print(f"[TempVoice] Interaction received: {custom_id} from {interaction.user}")
        try:
            await self._dispatch(interaction, custom_id)
        except Exception as exc:
            print(f"[TempVoice] Unhandled error in dispatch ({custom_id}): {exc}")
            traceback.print_exc()
            await _reply(interaction, "<:crossx:1531646651163217920> Something went wrong. Please try again.")

    async def _dispatch(self, interaction: discord.Interaction, custom_id: str) -> None:
        if custom_id == "tv_claim":
            v = interaction.user.voice
            if not v or not v.channel or "| " not in v.channel.name:
                return await _reply(interaction, "<:crossx:1531646651163217920> You are not in a temporary channel.")
            ch           = v.channel
            owner_exists = any(ch.permissions_for(m).manage_channels for m in ch.members)
            if owner_exists:
                return await _reply(interaction, "<:crossx:1531646651163217920> The owner is still in the channel!")
            await ch.set_permissions(interaction.user, manage_channels=True, connect=True, view_channel=True)
            return await _reply(interaction, f"{E['claim']} You are now the owner of this channel.")

        if not await self._check_owner(interaction):
            return

        ch = interaction.user.voice.channel

        if custom_id == "tv_lock":
            await ch.set_permissions(interaction.guild.default_role, connect=False)
            await _reply(interaction, f"{E['lock']} Channel **Locked**.")

        elif custom_id == "tv_unlock":
            await ch.set_permissions(interaction.guild.default_role, connect=True)
            await _reply(interaction, f"{E['unlock']} Channel **Unlocked**.")

        elif custom_id == "tv_hide":
            await ch.set_permissions(interaction.guild.default_role, view_channel=False)
            await _reply(interaction, f"{E['hide']} Channel **Hidden**.")

        elif custom_id == "tv_reveal":
            await ch.set_permissions(interaction.guild.default_role, view_channel=True)
            await _reply(interaction, f"{E['unhide']} Channel **Revealed**.")

        elif custom_id == "tv_rename":
            await interaction.response.send_modal(RenameModal())

        elif custom_id == "tv_limit":
            await interaction.response.send_modal(LimitModal())

        elif custom_id == "tv_region":
            view = RegionSelectView(ch, interaction.user)
            await interaction.response.send_message(
                f"{E['region']} **Choose a voice region** for this channel:",
                view=view,
                ephemeral=True,
            )

        elif custom_id in ("tv_mute", "tv_unmute", "tv_deafen", "tv_undeafen",
                           "tv_permit", "tv_ban", "tv_transfer"):
            action_map = {
                "tv_mute":     ("Mute",     E["mute"]),
                "tv_unmute":   ("Unmute",   E["unmute"]),
                "tv_deafen":   ("Deafen",   E["deafen"]),
                "tv_undeafen": ("Undeafen", E["undeafen"]),
                "tv_permit":   ("Permit",   E["permit"]),
                "tv_ban":      ("Ban",      E["ban"]),
                "tv_transfer": ("Transfer", E["transfer"]),
            }
            action, emoji = action_map[custom_id]
            view = UserSelectView(action, ch, interaction.user)
            await interaction.response.send_message(
                f"{emoji} **{action} a member** — use the dropdown below to search and select:",
                view=view,
                ephemeral=True,
            )

    # ── Commands ──────────────────────────────────────────────────────────────
    @commands.group(aliases=["j2c"], invoke_without_command=True)
    async def voicemaster(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)
        await ctx.send(embed=self._embed(
            "<:MekoUtility:1474399942167625780> AxioN VoiceMaster — Commands",
            "`voicemaster setup` — full auto setup (creates category + VC + interface channel)\n"
            "`voicemaster reset` — remove the system\n"
            "`voicemaster sync <category ID>` — bind an existing category; user VCs spawn there\n"
            "`voicemaster vc <category name or ID>` — create a VoiceMaster VC in an existing category\n"
            "`voicemaster interface <#channel or name or ID>` — send the interface to any channel\n"
            "`voicemaster button [#channel]` — configure active interface buttons\n"
            "`voicemaster status` — show current VoiceMaster setup"))

    # ─── setup ────────────────────────────────────────────────────────────────
    @voicemaster.command(name="setup")
    async def _setup(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        gid = str(ctx.guild.id)
        if gid in self.configs:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Error", "Setup already exists for this server."))

        cat = await ctx.guild.create_category("Temporary Channels")
        vc  = await ctx.guild.create_voice_channel("➕ Join To Create", category=cat)
        txt = await ctx.guild.create_text_channel("voice-interface",    category=cat)

        await txt.set_permissions(ctx.guild.default_role, send_messages=False)

        self.configs[gid] = {
            "vc":                vc.id,
            "cat":               cat.id,
            "buttons":           DEFAULT_BUTTON_IDS,
            "buttons_v":         BUTTONS_VERSION,
            "interface_channel": txt.id,
            "interface_message": None,
        }
        self._save()

        interface_data = await send_interface(self.bot, txt, self.configs[gid]["buttons"])
        if interface_data and isinstance(interface_data, dict):
            self.configs[gid]["interface_message"] = int(interface_data.get("id", 0)) or None
            self._save()

        await ctx.send(embed=self._embed(
            "<:Lovebite_Tick:1575858735887159316> AxioN JoinToCreate",
            f"Setup complete! Users can join {vc.mention} to create a channel.\n"
            f"Interface posted in {txt.mention}."))

    # ─── sync ─────────────────────────────────────────────────────────────────
    @voicemaster.command(name="sync")
    async def _sync(self, ctx: commands.Context, category_id: str):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        if not category_id.strip().isdigit():
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Invalid ID",
                "Please provide a numeric category ID.\n"
                "Right-click the category → **Copy ID** (Developer Mode must be on)."))

        resolved = ctx.guild.get_channel(int(category_id.strip()))
        if not isinstance(resolved, discord.CategoryChannel):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Not a Category",
                f"Channel/category with ID `{category_id}` was not found or is not a category."))

        cat: discord.CategoryChannel = resolved
        gid = str(ctx.guild.id)

        existing_trigger: Optional[discord.VoiceChannel] = None
        if gid in self.configs:
            old_vc_id = self.configs[gid].get("vc")
            if old_vc_id:
                old_vc = ctx.guild.get_channel(old_vc_id)
                if isinstance(old_vc, discord.VoiceChannel) and old_vc.category_id == cat.id:
                    existing_trigger = old_vc

        if existing_trigger is None:
            trigger_vc = await ctx.guild.create_voice_channel("➕ Join To Create", category=cat)
        else:
            trigger_vc = existing_trigger

        if gid not in self.configs:
            self.configs[gid] = {}
        self.configs[gid]["vc"]  = trigger_vc.id
        self.configs[gid]["cat"] = cat.id
        if "buttons" not in self.configs[gid]:
            self.configs[gid]["buttons"] = DEFAULT_BUTTON_IDS
        self.configs[gid].setdefault("buttons_v", BUTTONS_VERSION)
        self._save()

        reused_note = (
            f"\n> {E['lock']} Existing trigger VC {trigger_vc.mention} reused (already in this category)."
            if existing_trigger else ""
        )

        payload = build_info_payload(
            "<:Lovebite_Tick:1575858735887159316> VoiceMaster Synced",
            f"Category **{cat.name}** (`{cat.id}`) is now the active spawn zone.\n\n"
            f"**Trigger VC:** {trigger_vc.mention}\n"
            f"**Spawns in:** {cat.name}\n"
            f"{reused_note}\n\n"
            f"Members who join {trigger_vc.mention} will receive their own temporary VC "
            f"inside **{cat.name}**.\n\n"
            f"*Tip: use `voicemaster interface #channel` to post the control panel.*"
        )
        route = Route("POST", "/channels/{channel_id}/messages", channel_id=ctx.channel.id)
        try:
            await self.bot.http.request(route, json=payload)
        except discord.HTTPException:
            await ctx.send(embed=self._embed(
                "<:Lovebite_Tick:1575858735887159316> VoiceMaster Synced",
                f"Category **{cat.name}** is now the active spawn zone.\n"
                f"Trigger VC: {trigger_vc.mention}"))

    # ─── reset ────────────────────────────────────────────────────────────────
    @voicemaster.command(name="reset")
    async def _reset(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        gid = str(ctx.guild.id)
        if gid not in self.configs:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Error", "No setup found to reset."))

        cat = ctx.guild.get_channel(self.configs[gid]["cat"])
        if cat:
            for ch in cat.channels:
                try: await ch.delete()
                except Exception: pass
            try: await cat.delete()
            except Exception: pass

        del self.configs[gid]
        self._save()
        await ctx.send(embed=self._embed(
            "<:crossout:1575858163004088370> AxioN VoiceMaster",
            "System reset successfully."))

    # ─── status ───────────────────────────────────────────────────────────────
    @voicemaster.command(name="status")
    async def _status(self, ctx: commands.Context):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        gid  = str(ctx.guild.id)
        conf = self.configs.get(gid)
        if not conf:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> No Setup",
                "VoiceMaster is not configured for this server."))

        vc           = ctx.guild.get_channel(conf.get("vc"))
        cat          = ctx.guild.get_channel(conf.get("cat"))
        buttons      = conf.get("buttons", DEFAULT_BUTTON_IDS)
        button_names = [BUTTON_DEFINITIONS[b]["name"] for b in buttons if b in BUTTON_DEFINITIONS]

        payload = build_info_payload(
            "<:MekoUtility:1474399942167625780> VoiceMaster Status",
            f"**Category:** {cat.mention if isinstance(cat, discord.CategoryChannel) else 'Unknown'}\n"
            f"**Join-to-Create VC:** {vc.mention if isinstance(vc, discord.VoiceChannel) else 'Unknown'}\n"
            f"**Buttons:** {', '.join(button_names) if button_names else 'Default set'}"
        )
        route = Route("POST", "/channels/{channel_id}/messages", channel_id=ctx.channel.id)
        try:
            await self.bot.http.request(route, json=payload)
        except discord.HTTPException:
            await ctx.send(embed=self._embed(
                "<:MekoUtility:1474399942167625780> VoiceMaster Status",
                f"**Category:** {cat.mention if isinstance(cat, discord.CategoryChannel) else 'Unknown'}\n"
                f"**Join-to-Create VC:** {vc.mention if isinstance(vc, discord.VoiceChannel) else 'Unknown'}\n"
                f"**Buttons:** {', '.join(button_names) if button_names else 'Default set'}"))

    # ─── button ───────────────────────────────────────────────────────────────
    @voicemaster.command(name="button")
    async def _button(self, ctx: commands.Context, target: Optional[discord.TextChannel] = None):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        if target is None:
            gid                  = str(ctx.guild.id)
            interface_channel_id = self.configs.get(gid, {}).get("interface_channel")
            if interface_channel_id is not None:
                saved_channel = ctx.guild.get_channel(interface_channel_id)
                if isinstance(saved_channel, discord.TextChannel):
                    target = saved_channel
            if target is None and isinstance(ctx.channel, discord.TextChannel):
                target = ctx.channel
            if target is None:
                return await ctx.send(embed=self._embed(
                    "<:crossx:1531646651163217920> Invalid Channel",
                    "Please run this command from a text channel or mention a text channel."),
                    delete_after=10)

        gid = str(ctx.guild.id)
        if gid not in self.configs:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> No Setup",
                "VoiceMaster is not configured for this server. Run `voicemaster setup` first."),
                delete_after=10)

        selected    = self.configs[gid].get("buttons", DEFAULT_BUTTON_IDS)
        old_channel = self.configs[gid].get("interface_channel")
        old_message = self.configs[gid].get("interface_message")

        async def save_selected(button_ids: List[str], message_data: dict):
            new_message_id = int(message_data.get("id", 0)) if message_data else None
            self.configs[gid]["buttons"]           = button_ids
            self.configs[gid]["interface_channel"] = target.id
            self.configs[gid]["interface_message"] = new_message_id
            self._save()
            if old_channel and old_message and new_message_id and old_message != new_message_id:
                await delete_interface_message(self.bot, old_channel, old_message)

        view = ButtonSelectionView(ctx.author, self.bot, target, save_selected, selected)
        await ctx.send(embed=self._embed(
            "<:MekoUtility:1474399942167625780> VoiceMaster Button Selection",
            f"Select which buttons should appear in your VoiceMaster interface. "
            f"The updated interface will be posted in {target.mention}."),
            view=view)

    # ─── vc ───────────────────────────────────────────────────────────────────
    @voicemaster.command(name="vc")
    async def _vc_cmd(self, ctx: commands.Context, *, category: str):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        cat: Optional[discord.CategoryChannel] = None
        if category.strip().isdigit():
            resolved = ctx.guild.get_channel(int(category.strip()))
            if isinstance(resolved, discord.CategoryChannel):
                cat = resolved

        if cat is None:
            cat = discord.utils.find(
                lambda c: isinstance(c, discord.CategoryChannel)
                          and c.name.lower() == category.lower(),
                ctx.guild.channels,
            )

        if cat is None:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Category Not Found",
                f"Could not find a category named **{category}**.\n"
                "Provide the exact category name or its ID."))

        vc  = await ctx.guild.create_voice_channel("➕ Join To Create", category=cat)
        gid = str(ctx.guild.id)
        if gid not in self.configs:
            self.configs[gid] = {}
        self.configs[gid]["vc"]  = vc.id
        self.configs[gid]["cat"] = cat.id
        self.configs[gid].setdefault("buttons_v", BUTTONS_VERSION)
        self._save()

        await ctx.send(embed=self._embed(
            "<:Lovebite_Tick:1575858735887159316> VoiceMaster VC Created",
            f"Join-to-create channel {vc.mention} has been created in **{cat.name}**.\n"
            f"Members who join it will receive their own temporary VC in that category.\n\n"
            f"*Tip: use `voicemaster interface #channel` to post the control panel somewhere visible.*"))

    # ─── interface ────────────────────────────────────────────────────────────
    @voicemaster.command(name="interface")
    async def _interface_cmd(self, ctx: commands.Context, *, channel: str):
        if not self._is_admin(ctx):
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Access Denied",
                "Only Server Administrators or the Server Owner can use VoiceMaster commands."),
                delete_after=10)

        clean  = channel.strip().lstrip("<#").rstrip(">")
        target: Optional[discord.abc.GuildChannel] = None

        if clean.isdigit():
            target = ctx.guild.get_channel(int(clean))

        if target is None:
            target = discord.utils.find(
                lambda c: isinstance(c, (discord.TextChannel, discord.VoiceChannel))
                          and c.name.lower() == channel.lower().lstrip("#"),
                ctx.guild.channels,
            )

        if target is None:
            return await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Channel Not Found",
                f"Could not find channel **{channel}**.\n"
                "Mention the channel, provide its exact name, or paste its ID."))

        try:
            gid = str(ctx.guild.id)
            if gid not in self.configs:
                return await ctx.send(embed=self._embed(
                    "<:crossx:1531646651163217920> No Setup",
                    "VoiceMaster is not configured for this server. Run `voicemaster setup` first."),
                    delete_after=10)

            button_ids   = self.configs[gid].get("buttons", DEFAULT_BUTTON_IDS)
            old_channel  = self.configs[gid].get("interface_channel")
            old_message  = self.configs[gid].get("interface_message")
            message_data = await send_interface(self.bot, target, button_ids)

            self.configs[gid]["interface_channel"] = target.id
            self.configs[gid]["interface_message"] = int(message_data.get("id", 0)) if message_data else None
            self._save()

            if (old_channel and old_message
                    and self.configs[gid]["interface_message"]
                    and old_message != self.configs[gid]["interface_message"]):
                await delete_interface_message(self.bot, old_channel, old_message)

            await ctx.send(embed=self._embed(
                "<:Lovebite_Tick:1575858735887159316> Interface Sent",
                f"VoiceMaster interface has been posted in {target.mention}."))
        except discord.HTTPException as exc:
            await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Failed",
                f"Could not send the interface: {exc.text}"))

    # ── Error handler ─────────────────────────────────────────────────────────
    @voicemaster.error
    async def _voicemaster_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.CommandOnCooldown):
            mins = error.retry_after / 60
            await ctx.send(embed=self._embed(
                "<:warning:1474412006932222095> Slow Down!",
                f"Cooldown active — try again in **{mins:.1f} min**."), delete_after=10)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(embed=self._embed(
                "<:crossx:1531646651163217920> Missing Argument",
                "Usage: `voicemaster sync <category ID>` or `voicemaster interface <channel>`"),
                delete_after=10)

    # ── Voice state ───────────────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_voice_state_update(self,
                                    member: discord.Member,
                                    before: discord.VoiceState,
                                    after:  discord.VoiceState):
        gid = str(member.guild.id)
        if gid not in self.configs:
            return
        conf = self.configs[gid]

        # Joined trigger channel → create personal VC
        if after.channel and after.channel.id == conf["vc"]:
            cat    = self.bot.get_channel(conf["cat"])
            new_vc = await member.guild.create_voice_channel(
                name=f"| {member.display_name}'s VC", category=cat)
            await member.move_to(new_vc)
            await new_vc.set_permissions(
                member, manage_channels=True, connect=True, view_channel=True)
            try:
                button_ids = conf.get("buttons", DEFAULT_BUTTON_IDS)
                await send_interface(self.bot, new_vc, button_ids)
            except Exception as exc:
                print(f"[TempVoice] Could not send interface to new VC {new_vc.name}: {exc}")

        # Left a temp channel → delete if empty
        if (before.channel
                and before.channel.category_id == conf["cat"]
                and before.channel.id != conf["vc"]
                and len(before.channel.members) == 0):
            try: await before.channel.delete()
            except Exception: pass


# ── Extension entry point ─────────────────────────────────────────────────────
async def setup(bot: commands.Bot):
    await bot.add_cog(TempVoice(bot))