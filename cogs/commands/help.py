import traceback
import time
import asyncio
import discord
from discord.ext import commands
from discord.http import Route

from core.Cog import Cog
from core.axion import axion
from utils.Tools import getConfig, blacklist_check, ignore_check
from utils.help import generate_pages, build_payload

HELP_COLOR    = 0x2b2d31
LOADING_EMOJI = "<a:80081loadinggif:1462075785006289050>"


async def _post_message(bot, channel_id, payload):
    route = Route("POST", "/channels/{channel_id}/messages", channel_id=channel_id)
    return await bot.http.request(route, json=payload)


async def _patch_message(bot, channel_id, message_id, payload):
    route = Route(
        "PATCH",
        "/channels/{channel_id}/messages/{message_id}",
        channel_id=channel_id,
        message_id=message_id,
    )
    await bot.http.request(route, json=payload)


async def _delete_message(bot, channel_id, message_id):
    route = Route(
        "DELETE",
        "/channels/{channel_id}/messages/{message_id}",
        channel_id=channel_id,
        message_id=message_id,
    )
    try:
        await bot.http.request(route)
    except Exception:
        pass


async def _ack_silent(bot, interaction):
    try:
        route = Route(
            "POST",
            "/interactions/{interaction_id}/{interaction_token}/callback",
            interaction_id=interaction.id,
            interaction_token=interaction.token,
        )
        await bot.http.request(route, json={"type": 6})
        return True
    except Exception:
        return False


async def _ack_ephemeral(bot, interaction, content):
    try:
        route = Route(
            "POST",
            "/interactions/{interaction_id}/{interaction_token}/callback",
            interaction_id=interaction.id,
            interaction_token=interaction.token,
        )
        await bot.http.request(
            route,
            json={"type": 4, "data": {"content": content, "flags": 64}},
        )
    except Exception:
        pass


class HelpCommand(commands.HelpCommand):
    async def send_bot_help(self, mapping):
        ctx = self.context
        bot = ctx.bot
        if not await blacklist_check().predicate(ctx) or not await ignore_check().predicate(ctx):
            return

        try:
            data   = await getConfig(ctx.guild.id)
            prefix = data.get("prefix", ctx.prefix) if data else ctx.prefix
        except Exception:
            prefix = ctx.prefix

        try:
            pages, options = generate_pages(
                mapping,
                bot.user.name,
                bot.user.id,
                prefix,
                str(ctx.author),
                str(bot.user.display_avatar.url),
            )
            bot_avatar = str(bot.user.display_avatar.url)
            payload    = build_payload(pages, options, 0, bot_avatar)
            payload["message_reference"] = {
                "message_id": ctx.message.id,
                "channel_id": ctx.channel.id,
                "guild_id":   ctx.guild.id,
            }
            payload["allowed_mentions"] = {"replied_user": False}

            raw = await _post_message(bot, ctx.channel.id, payload)
            self.cog.sessions[str(raw["id"])] = {
                "pages":      pages,
                "options":    options,
                "index":      0,
                "invoker_id": ctx.author.id,
                "channel_id": ctx.channel.id,
                "last_used":  time.monotonic(),
            }
            asyncio.create_task(self.cog._expire_help_panel(str(raw["id"])))

        except discord.HTTPException as exc:
            if exc.status == 429:
                print(f"Help panel request was rate limited: {exc}")
                return
            traceback.print_exc()
            await ctx.reply(
                embed=discord.Embed(
                    description=f"<:crossx:1531646651163217920> **Error:** `{exc}`",
                    color=0xFF4545,
                ),
                mention_author=False,
            )
        except Exception as exc:
            traceback.print_exc()
            await ctx.reply(
                embed=discord.Embed(
                    description=f"<:crossx:1531646651163217920> **Error:** `{exc}`",
                    color=0xFF4545,
                ),
                mention_author=False,
            )

    async def send_command_help(self, command):
        ctx   = self.context
        embed = discord.Embed(
            title="Command Information",
            color=HELP_COLOR,
            description=(
                f"**Description:**\n{command.help or 'No description provided.'}\n\n"
                f"**Usage:**\n```python\n{self.get_command_signature(command)}```"
            ),
        )
        embed.set_author(name=ctx.bot.user.name, icon_url=ctx.bot.user.display_avatar.url)
        if command.aliases:
            embed.add_field(name="Aliases", value=" ".join(f"`{a}`" for a in command.aliases))
        embed.set_footer(
            text=f"Category: {(command.cog.qualified_name if command.cog else 'General').capitalize()}"
        )
        await ctx.reply(embed=embed, mention_author=False)


class Help(Cog, name="help"):
    def __init__(self, client: axion):
        self.client   = client
        self.sessions = {}
        self._original_help_command = client.help_command
        client.help_command = HelpCommand(
            command_attrs={
                "name":    "help",
                "aliases": ["h", "commands"],
                "help":    "Interactive help menu.",
            }
        )
        client.help_command.cog = self

    async def _expire_help_panel(self, msg_id: str):
        while True:
            session = self.sessions.get(msg_id)
            if not session:
                return
            expires_in = 60.0 - (time.monotonic() - session["last_used"])
            if expires_in > 0:
                await asyncio.sleep(expires_in)
                continue
            try:
                bot_avatar = str(self.client.user.display_avatar.url)
                payload    = build_payload(
                    session["pages"],
                    session["options"],
                    session["index"],
                    bot_avatar,
                    disabled=True,
                )
                await _patch_message(self.client, session["channel_id"], int(msg_id), payload)
            except Exception:
                pass
            self.sessions.pop(msg_id, None)
            return

    async def cog_unload(self):
        self.client.help_command = self._original_help_command

    # ── Slash command ──────────────────────────────────────────────────────────
    @discord.app_commands.command(name="help", description="Interactive help menu.")
    @discord.app_commands.describe(command="Get info on a specific command (optional).")
    async def help_slash(self, interaction: discord.Interaction, command: str = None):
        bot = self.client

        # Handle specific command lookup
        if command:
            cmd = bot.get_command(command)
            if not cmd:
                return await interaction.response.send_message(
                    embed=discord.Embed(
                        description=f"<:crossx:1531646651163217920> No command named `{command}` found.",
                        color=0xFF4545,
                    ),
                    ephemeral=True,
                )
            hc = bot.help_command
            embed = discord.Embed(
                title="Command Information",
                color=HELP_COLOR,
                description=(
                    f"**Description:**\n{cmd.help or 'No description provided.'}\n\n"
                    f"**Usage:**\n```python\n{hc.get_command_signature(cmd)}```"
                ),
            )
            embed.set_author(name=bot.user.name, icon_url=bot.user.display_avatar.url)
            if cmd.aliases:
                embed.add_field(name="Aliases", value=" ".join(f"`{a}`" for a in cmd.aliases))
            embed.set_footer(
                text=f"Category: {(cmd.cog.qualified_name if cmd.cog else 'General').capitalize()}"
            )
            return await interaction.response.send_message(embed=embed, ephemeral=True)

        # Full help panel
        try:
            data   = await getConfig(interaction.guild.id)
            prefix = data.get("prefix", "/") if data else "/"
        except Exception:
            prefix = "/"

        try:
            hc = bot.help_command
            mapping = {
                cog: cog.get_commands()
                for cog in bot.cogs.values()
            }
            mapping[None] = [c for c in bot.commands if c.cog is None]

            pages, options = generate_pages(
                mapping,
                bot.user.name,
                bot.user.id,
                prefix,
                str(interaction.user),
                str(bot.user.display_avatar.url),
            )
            bot_avatar = str(bot.user.display_avatar.url)
            payload    = build_payload(pages, options, 0, bot_avatar)

            # Send as a normal (non-ephemeral) channel message via raw HTTP,
            # then acknowledge the interaction silently.
            await interaction.response.defer(ephemeral=False, thinking=False)
            raw = await _post_message(bot, interaction.channel_id, payload)

            self.sessions[str(raw["id"])] = {
                "pages":      pages,
                "options":    options,
                "index":      0,
                "invoker_id": interaction.user.id,
                "channel_id": interaction.channel_id,
                "last_used":  time.monotonic(),
            }
            asyncio.create_task(self._expire_help_panel(str(raw["id"])))

            # Delete the deferred "thinking" followup so nothing extra appears
            try:
                await interaction.delete_original_response()
            except Exception:
                pass

        except discord.HTTPException as exc:
            if exc.status == 429:
                print(f"Slash help panel request was rate limited: {exc}")
                return
            traceback.print_exc()
            try:
                await interaction.followup.send(
                    embed=discord.Embed(
                        description=f"<:crossx:1531646651163217920> **Error:** `{exc}`",
                        color=0xFF4545,
                    ),
                    ephemeral=True,
                )
            except Exception:
                pass
        except Exception as exc:
            traceback.print_exc()
            try:
                await interaction.followup.send(
                    embed=discord.Embed(
                        description=f"<:crossx:1531646651163217920> **Error:** `{exc}`",
                        color=0xFF4545,
                    ),
                    ephemeral=True,
                )
            except Exception:
                pass

    # ── Autocomplete for the `command` parameter ───────────────────────────────
    @help_slash.autocomplete("command")
    async def help_slash_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[discord.app_commands.Choice[str]]:
        choices = [
            discord.app_commands.Choice(name=cmd.qualified_name, value=cmd.qualified_name)
            for cmd in self.client.walk_commands()
            if current.lower() in cmd.qualified_name.lower()
        ]
        return choices[:25]

    # ── Component interaction handler (shared by prefix + slash) ──────────────
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return

        custom_id = interaction.data.get("custom_id", "")
        if not custom_id.startswith("help_"):
            return

        msg_id  = str(interaction.message.id)
        session = self.sessions.get(msg_id)

        if not session:
            return await _ack_ephemeral(
                self.client, interaction,
                "<:MekoTimer:1575871857880600667> Session expired."
            )

        if interaction.user.id != session["invoker_id"]:
            return await _ack_ephemeral(
                self.client, interaction,
                "<:crossx:1531646651163217920> Not your menu."
            )

        if not await _ack_silent(self.client, interaction):
            return

        session["last_used"] = time.monotonic()

        index = session["index"]
        total = len(session["pages"])

        if custom_id == "help_back_home":
            index = 0
        elif custom_id == "help_select":
            try:
                raw_value = interaction.data.get("values", ["help_page_0"])[0]
                index     = int(raw_value.split("_")[-1])
            except (IndexError, ValueError):
                index = 0
        elif custom_id == "help_first":
            index = 0
        elif custom_id == "help_prev":
            index = max(0, index - 1)
        elif custom_id == "help_next":
            index = min(total - 1, index + 1)
        elif custom_id == "help_last":
            index = total - 1
        elif custom_id == "help_quit":
            del self.sessions[msg_id]
            return await _delete_message(self.client, session["channel_id"], int(msg_id))

        index = max(0, min(index, total - 1))
        session["index"] = index
        bot_avatar       = str(self.client.user.display_avatar.url)
        payload          = build_payload(session["pages"], session["options"], index, bot_avatar)
        await _patch_message(self.client, session["channel_id"], int(msg_id), payload)