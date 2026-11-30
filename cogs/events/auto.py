import discord
from discord.utils import *
from core import axion, Cog
from utils.Tools import getConfig
from utils.config import BotName, serverLink
from discord.ext import commands
from discord import ui


class Autorole(Cog):
    def __init__(self, bot: axion):
        self.bot = bot

    @commands.Cog.listener(name="on_guild_join")
    async def send_msg_to_adder(self, guild: discord.Guild):
        data = await getConfig(guild.id)
        prefix = data.get("prefix", "!")

        try:
            async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.bot_add):
                bot_avatar_url = (
                    self.bot.user.avatar.url
                    if self.bot.user.avatar
                    else self.bot.user.default_avatar.url
                )

                container = ui.Container(
                    ui.Section(
                        ui.TextDisplay(
                            f"### <:flame_invite:1575875386393497610> Thanks for adding {BotName}!\n"
                            f"-# We're glad to have you on board\n\n"
                            f"> <:B2R_Arrow:1575879470701617186> My default prefix is `{prefix}`\n"
                            f"> <:B2R_Arrow:1575879470701617186> Use `{prefix}help` to see all commands\n"
                            f"> <:B2R_Arrow:1575879470701617186> Check out our support server for guides & FAQ!"
                        ),
                        accessory=ui.Thumbnail(
                            media=discord.UnfurledMediaItem(url=bot_avatar_url),
                            description="Bot Avatar"
                        ),
                        id=1
                    ),
                    ui.Separator(),
                    ui.ActionRow(
                        ui.Button(
                            label="Support",
                            style=discord.ButtonStyle.link,
                            url="https://discord.gg/4WdpTb9cB4"
                        ),
                        ui.Button(
                            label="Invite",
                            style=discord.ButtonStyle.link,
                            url="https://discord.com/oauth2/authorize?client_id=1576153981326069783&permissions=8&integration_type=0&scope=bot"
                        ),
                        ui.Button(
                            label="Website",
                            style=discord.ButtonStyle.link,
                            url="https://axionbotz.vercel.app/"
                        ),
                    ),
                    ui.Separator(),
                    ui.TextDisplay(f"-#  {BotName} — by ken ")
                )

                view = ui.LayoutView(timeout=None)
                view.add_item(container)

                try:
                    await entry.user.send(view=view)
                except Exception as e:
                    print(f"Failed to send welcome message: {e}")
                break

        except discord.Forbidden:
            print(f"Missing permissions to view audit logs in {guild.name}")
        except Exception as e:
            print(f"Error in on_guild_join: {e}")