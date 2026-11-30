from discord.ext import commands
from core import axion, Cog
import discord
import logging
from discord.ui import View, Button, LayoutView
import discord.utils

class Guild(Cog):
    def __init__(self, client: axion):
        self.client = client
        self.theme = 0x1A1818
        self.join_icon = "<:Lovebite_Tick:1575858735887159316>"
        self._icon = "<:hedwig_wrong:1575869075660214303>"

    @commands.Cog.listener(name="on_guild_join")
    async def on_guild_add(self, guild):
        try:
            # --- INTERNAL LOGS ---
            log_channel = self.client.get_channel(1327829068644876391)
            if log_channel:
                total_channels = len(set(self.client.get_all_channels()))

                invites = await guild.invites() if guild.me.guild_permissions.manage_guild else []
                invite_text = invites[0].url if invites else "*No invite found*"

                log_container = discord.ui.Container(
                    discord.ui.TextDisplay(
                        f"## {self.join_icon} Joined New Server\n"
                        f"Successfully added to **{guild.name}**"
                    ),
                    discord.ui.Separator(),
                    discord.ui.Section(
                        discord.ui.TextDisplay(
                            f"**__Server Information__**\n"
                            f"> <:MekoServer:1575876741946146877> **Name:** {guild.name}\n"
                            f"> <:flame_invite:1575875386393497610> **ID:** `{guild.id}`\n"
                            f"> <:MekoOwner:1575881536572629092> **Owner:** {guild.owner} (<@{guild.owner_id}>)\n"
                            f"> <:profile:1224281268934414427> **Created:** <t:{int(guild.created_at.timestamp())}:R>"
                        ),
                        accessory=discord.ui.Thumbnail(media=guild.icon.url) if guild.icon else discord.ui.Thumbnail(media=self.client.user.avatar.url)
                    ),
                    discord.ui.Separator(),
                    discord.ui.TextDisplay(
                        f"**__Statistics__**\n"
                        f"> <:Meko_Role:1575871766985969747> **Members:** `{len(guild.members)}`\n"
                        f"> <:MekoRoleYellow:1472055178541793523> **Humans:** `{len([m for m in guild.members if not m.bot])}`\n"
                        f"> <:1145botv2:1575878242504548478> **Bots:** `{len([m for m in guild.members if m.bot])}`\n\n"
                        f"**__Bot Global__**\n"
                        f"> <:icons_serverpartner:1462107006327590954> **Servers:** `{len(self.client.guilds)}`\n"
                        f"> <:ExoticUser:1472497509900226590> **Users:** `{len(self.client.users)}`\n"
                        f"> <:MekoChannel:1575877763565625475> **Channels:** `{total_channels}`"
                    ),
                    discord.ui.Separator(),
                    discord.ui.TextDisplay(f"-# Guild ID: {guild.id} • **Invite:** {invite_text}"),
                    accent_colour=discord.Colour(self.theme)
                )

                log_view = LayoutView()
                log_view.add_item(log_container)
                await log_channel.send(view=log_view)

            # --- SERVER WELCOME ---
            welcome_container = discord.ui.Container(
                discord.ui.Section(
                    discord.ui.TextDisplay(
                        f"## Thanks for adding AxioN!\n"
                        f"I am now ready to assist in securing and managing your server.\n\n"
                        f"### **Quick Setup Guide**\n"
                        f"> <a:Lovebite_pink_arrow:1575879733705572493> **Default Prefix:** `.`\n"
                        f"> <a:Lovebite_pink_arrow:1575879733705572493> **Help Menu:** `.help`\n"
                        f"> <a:Lovebite_pink_arrow:1575879733705572493> **Security:** `.antinuke enable`"
                    ),
                    accessory=discord.ui.Thumbnail(media=self.client.user.avatar.url)
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(
                    Button(label="Support Server", style=discord.ButtonStyle.link, url="https://discord.gg/rxb5vXp5dg"),
                    Button(label="Invite Me", style=discord.ButtonStyle.link, url="https://axionbotz.vercel.app/")
                ),
                discord.ui.Separator(),
                discord.ui.TextDisplay("-# AxioN Development"),
                accent_colour=discord.Colour(self.theme)
            )

            welcome_view = LayoutView()
            welcome_view.add_item(welcome_container)

            target = next((c for c in guild.text_channels if c.permissions_for(guild.me).send_messages), None)
            if target:
                await target.send(view=welcome_view)

        except Exception as e:
            logging.error(f"Error in on_guild_join: {e}")

    @commands.Cog.listener(name="on_guild_remove")
    async def on_guild_remove(self, guild):
        try:
            leave_channel = self.client.get_channel(1271825683672203294)
            if leave_channel:
                leave_container = discord.ui.Container(
                    discord.ui.Section(
                        discord.ui.TextDisplay(
                            f"## {self._icon} Left Server\n"
                            f"Removed from **{guild.name}**\n\n"
                            f"**__Final Logs__**\n"
                            f"> **Name:** {guild.name}\n"
                            f"> **ID:** `{guild.id}`\n"
                            f"> **Owner:** {guild.owner}\n"
                            f"> **Members:** `{len(guild.members)}`"
                        ),
                        accessory=discord.ui.Thumbnail(media=guild.icon.url) if guild.icon else discord.ui.Thumbnail(media=self.client.user.avatar.url)
                    ),
                    discord.ui.Separator(),
                    discord.ui.TextDisplay(f"-# <t:{int(discord.utils.utcnow().timestamp())}:F>"),
                    accent_colour=discord.Colour(0x2b2d31)
                )

                leave_view = LayoutView()
                leave_view.add_item(leave_container)
                await leave_channel.send(view=leave_view)

        except Exception as e:
            logging.error(f"Error in on_guild_remove: {e}")


async def setup(client):
    await client.add_cog(Guild(client))