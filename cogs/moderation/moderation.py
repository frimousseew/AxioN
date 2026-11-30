import discord
import asyncio
import datetime
import re
import typing
from collections import Counter
from utils.Tools import *
from core import Cog, axion, Context
from discord.ext.commands import Converter
from discord.ext import commands, tasks
from discord import ui
from typing import Union, Optional
from io import BytesIO
import requests
import aiohttp
import time
from datetime import datetime, timezone, timedelta
import sqlite3
from discord.utils import utcnow

time_regex = re.compile(r"(?:(\d{1,5})(h|s|m|d))+?")
time_dict = {"h": 3600, "s": 1, "m": 60, "d": 86400}

def convert(argument):
    args = argument.lower()
    matches = re.findall(time_regex, args)
    time_val = 0
    for key, value in matches:
        try:
            time_val += time_dict[value] * float(key)
        except KeyError:
            raise commands.BadArgument(f"{value} is an invalid time key! h|m|s|d are valid arguments")
        except ValueError:
            raise commands.BadArgument(f"{key} is not a number!")
    return round(time_val)

class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sniped = {}

    def create_cv2_view(self, title: str, description: str, footer: str = None) -> ui.LayoutView:
        view = ui.LayoutView()
        container = ui.Container()
        if title:
            container.add_item(ui.TextDisplay(f"### {title}"))
            container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        if description:
            container.add_item(ui.TextDisplay(description))
        
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(ui.TextDisplay(f"-# {footer if footer else 'Moderation Actions'}"))
        view.add_item(container)
        return view

    async def do_removal(self, ctx, limit, predicate, *, before=None, after=None):
        if limit > 2000:
            return await ctx.send(view=self.create_cv2_view("Error", f"Too many messages to search given ({limit}/2000)"))

        if before is None: before = ctx.message
        else: before = discord.Object(id=before)

        if after is not None: after = discord.Object(id=after)

        try:
            deleted = await ctx.channel.purge(limit=limit, before=before, after=after, check=predicate)
        except discord.Forbidden:
            return await ctx.send(view=self.create_cv2_view("Error", "I do not have permissions to delete messages."))
        except discord.HTTPException as e:
            return await ctx.send(view=self.create_cv2_view("Error", f"Error: {e} (try a smaller search?)"))

        spammers = Counter(m.author.display_name for m in deleted)
        deleted_count = len(deleted)
        messages = [f'Successfully removed {deleted_count} messages.']
        if deleted_count:
            messages.append("")
            spammers = sorted(spammers.items(), key=lambda t: t[1], reverse=True)
            messages.extend(f"**{name}**: {count}" for name, count in spammers)

        to_send = "\n".join(messages)

        if len(to_send) > 2000:
            await ctx.send(view=self.create_cv2_view("Success", f"Successfully removed {deleted_count} messages."), delete_after=7)
        else:
            await ctx.send(view=self.create_cv2_view("Success", to_send), delete_after=7)

    @commands.command()
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def enlarge(self, ctx, emoji: Union[discord.Emoji, discord.PartialEmoji, str]):
        if isinstance(emoji, str):
            return await ctx.send(view=self.create_cv2_view("Error", "Must be a custom emoji."))
        await ctx.send(emoji.url)

    @commands.hybrid_command(name="give", help="Gives the mentioned user a role.", aliases=["addrole"])
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    async def give(self, ctx, member: discord.Member, *, role: discord.Role):
        if not ctx.guild.me.guild_permissions.manage_roles:
            return await ctx.send(view=self.create_cv2_view("Error", "I don't have permission to manage roles!"))

        if role >= ctx.guild.me.top_role:
            return await ctx.send(view=self.create_cv2_view("Error", "I can't manage roles for a user with a higher or equal role!"))

        if ctx.author != ctx.guild.owner and ctx.author.top_role <= member.top_role:
            return await ctx.send(view=self.create_cv2_view("Access Denied", "You can't manage roles for a user with a higher or equal role than yours!"))

        try:
            if role not in member.roles:
                await member.add_roles(role, reason=f"Role added by {ctx.author}")
                await ctx.send(view=self.create_cv2_view("Role Added", f"Successfully added role {role.name} to {member.mention}."))
            else:
                await member.remove_roles(role, reason=f"Role removed by {ctx.author}")
                await ctx.send(view=self.create_cv2_view("Role Removed", f"Successfully removed role {role.name} from {member.mention}."))
        except discord.Forbidden:
            await ctx.send(view=self.create_cv2_view("Error", "I don't have permission to manage roles for this user!"))
        except Exception as e:
            await ctx.send(view=self.create_cv2_view("Error", f"An unexpected error occurred: {str(e)}"))

    @commands.hybrid_command(name="prefix", aliases=["setprefix", "prefixset"], help="Changes the bot prefix for this server")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def _prefix(self, ctx: commands.Context, prefix: str):
        if not prefix:
            return await ctx.reply(view=self.create_cv2_view("Error", "Provide A Valid Prefix !!"))
            
        data = await getConfig(ctx.guild.id)
        if ctx.author == ctx.guild.owner or ctx.author.top_role.position > ctx.guild.me.top_role.position:
            data["prefix"] = str(prefix)
            await updateConfig(ctx.guild.id, data)
            desc = f"Successfully Changed Prefix To `{prefix}`\n\nPrefix For **{ctx.guild.name}** is : `{prefix}`\nUse `{prefix}help` For Info."
            await ctx.reply(view=self.create_cv2_view("Success", desc))
        else:
            await ctx.send(view=self.create_cv2_view("Access Denied", "You must outrank my top role."))

    @commands.hybrid_command(name="clone", help="Clones a channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_channels=True)
    async def clone(self, ctx: commands.Context, channel: discord.TextChannel):
        if not ctx.guild.me.guild_permissions.manage_channels:
            return await ctx.send(view=self.create_cv2_view("Error", "I don't have permission to manage channels!"))

        try:
            await channel.clone()
            await ctx.send(view=self.create_cv2_view("Success", f"{channel.name} has been successfully cloned"))
        except discord.Forbidden:
            await ctx.send(view=self.create_cv2_view("Error", "I don't have permission to clone channels!"))
        except Exception as e:
            await ctx.send(view=self.create_cv2_view("Error", f"An error occurred while trying to clone the channel: {str(e)}"))

    @commands.hybrid_command(name="nick", aliases=['setnick'], help="To change someone's nickname.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    async def changenickname(self, ctx: commands.Context, member: discord.Member, *, name: str = None):
        if member == ctx.guild.owner:
            return await ctx.send(view=self.create_cv2_view("Error", "I can't change the nickname of the server owner!"))
        if member.top_role >= ctx.guild.me.top_role:
            return await ctx.send(view=self.create_cv2_view("Error", "I can't change the nickname of a user with a higher or equal role than mine!"))
        if ctx.author != ctx.guild.owner and ctx.author.top_role <= member.top_role:
            return await ctx.send(view=self.create_cv2_view("Access Denied", "You can't change the nickname of a user with a higher or equal role than you!"))

        try:
            await member.edit(nick=name)
            if name:
                await ctx.send(view=self.create_cv2_view("Nickname Updated", f"Successfully changed nickname of {member.mention} to {name}."))
            else:
                await ctx.send(view=self.create_cv2_view("Nickname Cleared", f"Successfully cleared nickname of {member.mention}."))
        except discord.Forbidden:
            await ctx.send(view=self.create_cv2_view("Error", "I don't have permission to manage this user's nickname!"))
        except Exception as e:
            await ctx.send(view=self.create_cv2_view("Error", f"An error occurred: {str(e)}"))

    @commands.hybrid_command(name="nuke", help="Nukes a channel")
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.cooldown(1, 7, commands.BucketType.user)
    @commands.has_permissions(manage_channels=True)
    async def _nuke(self, ctx: commands.Context):
        view = ui.LayoutView()
        container = ui.Container()
        container.add_item(ui.TextDisplay("### Confirm Nuke"))
        container.add_item(ui.TextDisplay("Are you sure you want to nuke the channel? You have 30 seconds to decide."))
        view.add_item(container)

        row = ui.ActionRow()
        btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.success)
        btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.danger)

        async def button_callback(interaction: discord.Interaction):
            if interaction.user == ctx.author:
                if interaction.guild.me.guild_permissions.manage_channels:
                    channel = interaction.channel
                    newchannel = await channel.clone()
                    await newchannel.edit(position=channel.position)
                    await channel.delete()
                    await newchannel.send(view=self.create_cv2_view("Channel Nuked", f"Channel has been Successfully nuked by **{ctx.author.name}**"))
                else:
                    await interaction.response.edit_message(view=self.create_cv2_view("Error", "Missing manage channel permissions."))
            else:
                await interaction.response.send_message("Not your session!", ephemeral=True)

        async def button1_callback(interaction: discord.Interaction):
            if interaction.user == ctx.author:
                await interaction.response.edit_message(view=self.create_cv2_view("Cancelled", "I won't proceed with nuking the channel."))
            else:
                await interaction.response.send_message("Not your session!", ephemeral=True)

        btn_confirm.callback = button_callback
        btn_cancel.callback = button1_callback
        row.add_item(btn_confirm)
        row.add_item(btn_cancel)
        view.add_item(row)
        await ctx.reply(view=view, mention_author=False, delete_after=30)

    @commands.hybrid_command(name="slowmode", aliases=["slow"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 2, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    async def _slowmode(self, ctx: commands.Context, seconds: int = 0):
        if seconds > 120:
            return await ctx.send(view=self.create_cv2_view("Error", "Slowmode cannot be over 2 minutes"))
        
        await ctx.channel.edit(slowmode_delay=seconds)
        if seconds == 0:
            await ctx.send(view=self.create_cv2_view("Slowmode Disabled", "Slowmode has been disabled."))
        else:
            await ctx.send(view=self.create_cv2_view("Slowmode Set", f"Successfully Set slowmode to **{seconds}** seconds."))

    @commands.hybrid_command(name="unslowmode", aliases=["unslow"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 2, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    async def _unslowmode(self, ctx: commands.Context):
        await ctx.channel.edit(slowmode_delay=0)
        await ctx.send(view=self.create_cv2_view("Unslowmode", "Successfully Disabled slowmode"))

    @commands.command(aliases=["deletesticker", "removesticker"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(manage_emojis=True)
    @commands.bot_has_permissions(manage_emojis=True)
    async def delsticker(self, ctx: commands.Context, *, name=None):
        if ctx.message.reference is None:
            return await ctx.reply(view=self.create_cv2_view("Error", "No replied message found"))
        msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
        if len(msg.stickers) == 0:
            return await ctx.reply(view=self.create_cv2_view("Error", "No sticker found"))
        try:
            for i in msg.stickers:
                name = i.name
                await ctx.guild.delete_sticker(i)
            await ctx.reply(view=self.create_cv2_view("Success", f"Successfully deleted sticker named `{name}`"))
        except:
            await ctx.reply(view=self.create_cv2_view("Error", "Failed to delete the sticker"))

    @commands.command(aliases=["deleteemoji", "removeemoji"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(manage_emojis=True)
    async def delemoji(self, ctx, emoji: str = None):
        init_message = await ctx.reply("Processing to delete emojis...", mention_author=False)
        message_content = None

        if ctx.message.reference is not None:
            referenced_message = await ctx.channel.fetch_message(ctx.message.reference.message_id)
            message_content = str(referenced_message.content)
        else:
            message_content = str(ctx.message.content)

        if message_content:
            emoji_pattern = r"<a?:\w+:(\d+)>"
            found_emojis = re.findall(emoji_pattern, message_content)
            delete_count = 0

            if len(found_emojis) != 0:
                if len(found_emojis) > 15:
                    await init_message.delete()
                    return await ctx.reply(view=self.create_cv2_view("Error", "Maximum 15 emojis can be deleted at a time."))
                for emoji_id in found_emojis:
                    try:
                        emoji_to_delete = await ctx.guild.fetch_emoji(int(emoji_id))
                        await emoji_to_delete.delete(reason=f"Deleted by {ctx.author}")
                        delete_count += 1
                    except discord.NotFound: continue  
                    except discord.Forbidden: continue  
                await init_message.delete()
                return await ctx.reply(view=self.create_cv2_view("Success", f"Successfully deleted {delete_count}/{len(found_emojis)} emoji(s)."))

        await init_message.delete()
        return await ctx.reply(view=self.create_cv2_view("Error", "No valid emoji found to delete."))

    @commands.command()
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(administrator=True)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def roleicon(self, ctx: commands.Context, role: discord.Role, *, icon: Union[discord.Emoji, discord.PartialEmoji, str] = None):
        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(view=self.create_cv2_view("Error", f"{role.mention} is higher than my role. Please move my role above it."))

        if ctx.author != ctx.guild.owner and ctx.author.top_role.position <= role.position:
            return await ctx.send(view=self.create_cv2_view("Error", f"{role.mention} has the same or a higher position than your top role!"))

        if icon is None:
            attachment_found = False
            attachment_url = None
            for attachment in ctx.message.attachments:
                attachment_url = attachment.url
                attachment_found = True

            if attachment_found:
                try:
                    async with aiohttp.request("GET", attachment_url) as r:
                        image_data = await r.read()
                    await role.edit(display_icon=image_data)
                    return await ctx.send(view=self.create_cv2_view("Icon Updated", f"Successfully changed the icon of {role.mention}."))
                except Exception as e:
                    return await ctx.reply(view=self.create_cv2_view("Error", "Failed to change the icon of the role."))
            else:
                await role.edit(display_icon=None)
                return await ctx.reply(view=self.create_cv2_view("Icon Removed", f"Successfully removed the icon from {role.mention}."), mention_author=False)

        if isinstance(icon, discord.Emoji) or isinstance(icon, discord.PartialEmoji):
            emoji_url = f"https://cdn.discordapp.com/emojis/{icon.id}.png"
            try:
                async with aiohttp.request("GET", emoji_url) as r:
                    image_data = await r.read()
                await role.edit(display_icon=image_data)
                return await ctx.reply(view=self.create_cv2_view("Icon Updated", f"Successfully changed the icon for {role.mention}."), mention_author=False)
            except Exception as e:
                return await ctx.reply(view=self.create_cv2_view("Error", "Failed to change the icon of the role."))
        else:
            if not icon.startswith("https://"):
                return await ctx.reply(view=self.create_cv2_view("Error", "Please provide a valid link."))
            try:
                async with aiohttp.request("GET", icon) as r:
                    image_data = await r.read()
                await role.edit(display_icon=image_data)
                return await ctx.reply(view=self.create_cv2_view("Success", f"Successfully changed the icon for {role.mention}."), mention_author=False)
            except Exception as e:
                return await ctx.reply(view=self.create_cv2_view("Error", "An error occurred while changing the icon for the role."))

    @commands.hybrid_command(name="unbanall", aliases=['massunban'])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 30, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(ban_members=True)
    async def unbanall(self, ctx):
        view = ui.LayoutView()
        container = ui.Container()
        container.add_item(ui.TextDisplay("### Confirm Mass Unban"))
        container.add_item(ui.TextDisplay("Are you sure you want to unban all members in this guild?"))
        view.add_item(container)

        row = ui.ActionRow()
        btn_confirm = ui.Button(label="Confirm", style=discord.ButtonStyle.success)
        btn_cancel = ui.Button(label="Cancel", style=discord.ButtonStyle.danger)

        async def button_callback(interaction: discord.Interaction):
            a = 0
            if interaction.user == ctx.author:
                if interaction.guild.me.guild_permissions.ban_members:
                    await interaction.response.edit_message(view=self.create_cv2_view("Processing", "Unbanning All Banned Members..."))
                    async for idk in interaction.guild.bans(limit=None):
                        await interaction.guild.unban(user=idk.user, reason=f"Unbanall Command used by: {ctx.author}")
                        a += 1
                    await interaction.channel.send(view=self.create_cv2_view("Success", f"Successfully Unbanned {a} Members"))
                else:
                    await interaction.response.edit_message(view=self.create_cv2_view("Error", "I am missing `ban members` in this Guild."))
            else:
                await interaction.response.send_message("Not your session!", ephemeral=True)

        async def button1_callback(interaction: discord.Interaction):
            if interaction.user == ctx.author:
                await interaction.response.edit_message(view=self.create_cv2_view("Cancelled", "I will not unban anyone."))
            else:
                await interaction.response.send_message("Not your session!", ephemeral=True)

        btn_confirm.callback = button_callback
        btn_cancel.callback = button1_callback
        row.add_item(btn_confirm)
        row.add_item(btn_cancel)
        view.add_item(row)
        await ctx.reply(view=view, mention_author=False)

    @commands.hybrid_command(name="audit")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(view_audit_log=True)
    @commands.bot_has_permissions(view_audit_log=True)
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def auditlog(self, ctx, limit: int):
        if limit >= 31:
            return await ctx.reply(view=self.create_cv2_view("Error", "Action rejected, you are not allowed to fetch more than `30` entries."))
        
        idk = []
        async for entry in ctx.guild.audit_logs(limit=limit):
            idk.append(f"User: `{entry.user}`\nAction: `{entry.action}`\nTarget: `{entry.target}`\nReason: `{entry.reason}`\n")
        
        logs_str = "\n".join(idk).replace("AuditLogAction.", "")
        if not logs_str:
            logs_str = "No recent audit logs found."
            
        await ctx.reply(view=self.create_cv2_view(f"Audit Logs Of {ctx.guild.name}", logs_str), mention_author=False)

async def setup(bot):
    await bot.add_cog(Moderation(bot))