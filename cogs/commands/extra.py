import os 
import discord
from discord.ext import commands
import datetime
import sys
from discord.ui import Button, View
from discord import ui
import psutil
import time
from utils.Tools import *
from discord.ext import commands, menus
from discord.ext.commands import BucketType, cooldown
import requests
from typing import *
from utils import *
from utils.config import BotName, serverLink
from utils import Paginator, DescriptionEmbedPaginator, FieldPagePaginator, TextPaginator
from core import Cog, axion, Context
from typing import Optional
import aiosqlite 
import asyncio
import aiohttp


start_time = time.time()


def datetime_to_seconds(thing: datetime.datetime):
  current_time = datetime.datetime.fromtimestamp(time.time())
  return round(
    round(time.time()) +
    (current_time - thing.replace(tzinfo=None)).total_seconds())

tick = "<:Lovebite_Tick:1575858735887159316>"
cross = "<:hedwig_wrong:1575869075660214303>"

# ─── Configuration ───────────────────────────────────────────────────────────
BUG_WEBHOOK_URL = "https://discord.com/api/webhooks/1507188028546744571/2OS9_PKxaj3iYyiEDywp08GzPDKh0rSXDHuOO250Ii49M6gVC-wTnI_17tEPXJxNlHzm"
SUGGESTION_WEBHOOK_URL = "https://discord.com/api/webhooks/1507188135358890054/jJYy5i_RRezXCe0e3GkCXikGKjSOvvMoiDGRPO6bW0QSQgNBiCJ4yurehdAI8xAChW2z"

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    
    if content:
        text += f"{content}\n\n"
    if title:
        text += f"### {title}\n"
    text += description
    
    c.add_item(ui.TextDisplay(text))
    
    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))
        
    view.add_item(c)
    return view


# ─── V2 Paginator for List Commands ─────────────────────────────────────────
class V2Paginator(ui.LayoutView):
    def __init__(self, entries: list[str], title: str, author: discord.User):
        super().__init__(timeout=120)
        self.entries = entries
        self.title = title
        self.author = author
        self.per_page = 10
        self.current_page = 1
        self.max_pages = max(1, (len(entries) + self.per_page - 1) // self.per_page)
        self.build_view()

    def get_page_content(self):
        start = (self.current_page - 1) * self.per_page
        page_entries = self.entries[start:start + self.per_page]
        return f"### {self.title}\n**Page {self.current_page}/{self.max_pages}**\n\n" + "\n".join(page_entries)

    def build_view(self):
        """Rebuild the entire view with updated state"""
        # Clear existing items
        self.clear_items()
        
        # Create container
        container = ui.Container()
        
        # Add text display
        text_display = ui.TextDisplay(self.get_page_content())
        container.add_item(text_display)
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        
        # Create buttons
        prev_btn = ui.Button(label="Previous", style=discord.ButtonStyle.secondary, disabled=self.current_page == 1)
        next_btn = ui.Button(label="Next", style=discord.ButtonStyle.secondary, disabled=self.current_page >= self.max_pages)
        
        # Assign callbacks
        prev_btn.callback = self.go_prev
        next_btn.callback = self.go_next
        
        # Add buttons
        container.add_item(ui.ActionRow(prev_btn, next_btn))
        
        # Add container to view
        self.add_item(container)

    async def go_prev(self, interaction: discord.Interaction):
        if interaction.user != self.author:
            return await interaction.response.send_message("This menu is not for you.", ephemeral=True)
        
        self.current_page = max(1, self.current_page - 1)
        self.build_view()
        
        await interaction.response.defer()
        await interaction.edit_original_response(view=self)

    async def go_next(self, interaction: discord.Interaction):
        if interaction.user != self.author:
            return await interaction.response.send_message("This menu is not for you.", ephemeral=True)
        
        self.current_page = min(self.max_pages, self.current_page + 1)
        self.build_view()
        
        await interaction.response.defer()
        await interaction.edit_original_response(view=self)


class RoleInfoView(View):
  def __init__(self, role: discord.Role, author_id):
    super().__init__(timeout=180)
    self.role = role
    self.author_id = author_id

  @discord.ui.button(label='Show Permissions',  emoji="<:Commands:1462107056290140286>", style=discord.ButtonStyle.secondary)
  async def show_permissions(self, interaction: discord.Interaction, button: Button):
    if interaction.user.id != self.author_id:
          await interaction.response.send_message("Uh oh! That message doesn't belong to you. You must run this command to interact with it.", ephemeral=True)
          return

    permissions = [perm.replace("_", " ").title() for perm, value in self.role.permissions if value]
    permission_text = ", ".join(permissions) if permissions else "None"
    embed = discord.Embed(title=f"Permissions for {self.role.name}", description=permission_text or "No permissions.", color=self.role.color)
    await interaction.response.send_message(embed=embed, ephemeral=True)

    
class OverwritesView(View):
  def __init__(self, channel, author_id):
      super().__init__(timeout=180)
      self.channel = channel
      self.author_id = author_id

  @discord.ui.button(label='Show Overwrites', style=discord.ButtonStyle.primary)
  async def show_overwrites(self, interaction: discord.Interaction, button: Button):
      if interaction.user.id != self.author_id:
          await interaction.response.send_message("Uh oh! That message doesn't belong to you. You must run this command to interact with it.", ephemeral=True)
          return

      overwrites = []
      for target, perms in self.channel.overwrites.items():
          permissions = {
              "View Channel": perms.view_channel,
              "Send Messages": perms.send_messages,
              "Read Message History": perms.read_message_history,
              "Manage Messages": perms.manage_messages,
              "Embed Links": perms.embed_links,
              "Attach Files": perms.attach_files,
              "Manage Channels": perms.manage_channels,
              "Manage Permissions": perms.manage_permissions,
              "Manage Webhooks": perms.manage_webhooks,
              "Create Instant Invite": perms.create_instant_invite,
              "Add Reactions": perms.add_reactions,
              "Mention Everyone": perms.mention_everyone,
              "Kick Members": perms.kick_members,
              "Ban Members": perms.ban_members,
              "Moderate Members": perms.moderate_members,
              "Send TTS Messages": perms.send_tts_messages,
              "Use External Emojis": perms.external_emojis,
              "Use External Stickers": perms.external_stickers,
              "View Audit Log": perms.view_audit_log,
              "Voice Mute Members": perms.mute_members,
              "Voice Deafen Members": perms.deafen_members,
              "Administrator": perms.administrator
          }

          overwrites.append(f"**For {target.name}**\n" +
                            "\n".join(f"  * **{perm}:** {'<:Lovebite_Tick:1575858735887159316>' if value else '<:hedwig_wrong:1575869075660214303>' if value is False else '⛔'}" for perm, value in permissions.items()))

      embed = discord.Embed(title=f"Overwrites for {self.channel.name}", color=discord.Color.blurple())
      embed.description = "\n".join(overwrites) if overwrites else "No overwrites for this channel."
      embed.set_footer(text="<:Lovebite_Tick:1575858735887159316> = Allowed, <:hedwig_wrong:1575869075660214303> = Denied, ⛔ = None")
      await interaction.response.send_message(embed=embed, ephemeral=True)




class Extra(commands.Cog):

  def __init__(self, bot):
    self.bot = bot
    self.color = 0x1A1818
    self.start_time = datetime.datetime.now()


  
  

  @commands.command(name="uptime", description="Shows the Bot's Uptime.")
  @blacklist_check() 
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def uptime(self, ctx):
      uptime_seconds = int(round(time.time() - start_time))
      uptime_timedelta = datetime.timedelta(seconds=uptime_seconds)

      uptime_string = f"Up since {datetime.datetime.utcfromtimestamp(start_time).strftime('%Y-%m-%d %H:%M:%S')} UTC"
      uptime_duration_string = f"{uptime_timedelta.days} days, {uptime_timedelta.seconds // 3600} hours, {(uptime_timedelta.seconds // 60) % 60} minutes, {uptime_timedelta.seconds % 60} seconds"

      content = f"<a:WARN:1575859117623353424> {uptime_string}\n\n<:MekoTimer:1575871857880600667> {uptime_duration_string}"
      view = v2_msg(title="AxioN Manager Uptime", description=content, author=ctx.author)
      await ctx.send(view=view)
        



  @commands.hybrid_command(name='roleinfo', aliases=["ri"], help="Displays information about a specified role.")
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def roleinfo(self, ctx, role: discord.Role):
    members = role.members
    created_at = role.created_at.strftime("%Y-%m-%d %H:%M:%S")
    total_roles = len(ctx.guild.roles) - 0
    role_position = total_roles - role.position

    description = f"**ID:** {role.id}\n**Name:** {role.name}\n**Mention:** <@&{role.id}>\n**Color:** {str(role.color)}\n**Total Members:** {len(role.members)}\n**Position:** {role_position}\n**Mentionable:** {role.mentionable}\n**Hoisted:** {role.hoist}\n**Managed:** {role.managed}\n**Created At:** {created_at}"
    
    view = ui.LayoutView(timeout=180)
    container = ui.Container()
    container.add_item(ui.TextDisplay(f"### Role Information - {role.name}\n{description}"))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    
    async def show_perms(interaction: discord.Interaction):
      if interaction.user.id != ctx.author.id:
        await interaction.response.send_message("Uh oh! That message doesn't belong to you. You must run this command to interact with it.", ephemeral=True)
        return
      permissions = [perm.replace("_", " ").title() for perm, value in role.permissions if value]
      permission_text = ", ".join(permissions) if permissions else "None"
      perm_display = f"### Permissions for {role.name}\n{permission_text or 'No permissions.'}"
      await interaction.response.send_message(view=v2_msg(f"Permissions for {role.name}", permission_text or "No permissions.", ctx.author), ephemeral=True)
    
    perm_btn = ui.Button(label="Show Permissions", emoji="<:Commands:1462107056290140286>", style=discord.ButtonStyle.secondary)
    perm_btn.callback = show_perms
    container.add_item(ui.ActionRow(perm_btn))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    container.add_item(ui.TextDisplay(f"-#  Requested by {ctx.author.display_name} "))
    
    view.add_item(container)
    await ctx.send(view=view)





  @commands.command(name="boostcount",
                    help="Shows boosts count",
                    usage="boosts",
                    aliases=["bc"],
                    with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def boosts(self, ctx):
    await ctx.send(
      embed=discord.Embed(title=f"<:MekoBoost:1575868512097018000> Boosts Count Of {ctx.guild.name}",
                          description="**Total `%s` boosts**" %
                          (ctx.guild.premium_subscription_count),
                          color=self.color))

  @commands.hybrid_group(name="list",
                         invoke_without_command=True,
                         with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def __list_(self, ctx: commands.Context):
    if ctx.subcommand_passed is None:
      await ctx.send_help(ctx.command)
      ctx.command.reset_cooldown(ctx)

  @__list_.command(name="boosters",
                   aliases=["boost", "booster"],
                   usage="List boosters",
                   help="List of boosters in the Guild",
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_boost(self, ctx):
    guild = ctx.guild
    if not guild.premium_subscribers:
      return await ctx.reply(view=v2_msg("Boosters", f"There are no boosters in **{guild.name}**."))
    
    entries = [
      f"`#{no}.` {mem.mention} - <t:{round(mem.premium_since.timestamp())}:R>"
      for no, mem in enumerate(guild.premium_subscribers, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Boosters in {guild.name} - {len(guild.premium_subscribers)}", ctx.author), mention_author=False)

  @__list_.command(name="bans", help= "List of all banned members in Guild", aliases=["ban"], with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  @commands.has_permissions(view_audit_log=True)
  @commands.bot_has_permissions(view_audit_log=True)
  async def list_ban(self, ctx):
    bans = [member async for member in ctx.guild.bans()]
    if len(bans) == 0:
      return await ctx.reply(view=v2_msg("Banned Users", f"There are no banned users in **{ctx.guild.name}**."), mention_author=False)
    
    entries = [
      f"`#{no}.` {mem.user.mention} - Reason: {mem.reason or 'No reason provided'}"
      for no, mem in enumerate(bans, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Banned Users in {ctx.guild.name} - {len(bans)}", ctx.author), mention_author=False)

  @__list_.command(
    name="inrole",
    aliases=["inside-role"],
    help="List of members that are in the specified role",
    with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_inrole(self, ctx, role: discord.Role):
    if not role.members:
      return await ctx.reply(view=v2_msg("Members in Role", f"There are no members in {role.mention}."), mention_author=False)
    
    entries = [
      f"`#{no}.` {mem.mention} - Created: <t:{int(mem.created_at.timestamp())}:D>"
      for no, mem in enumerate(role.members, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Members in {role.name} - {len(role.members)}", ctx.author), mention_author=False)

  @__list_.command(name="emojis",
                   aliases=["emoji"],
                   help="List of emojis in the Guild with ids",
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_emojis(self, ctx):
    if not ctx.guild.emojis:
      return await ctx.reply(view=v2_msg("Emojis", f"There are no custom emojis in **{ctx.guild.name}**."), mention_author=False)
    
    entries = [
      f"`#{no}.` {e} - `{e.id}`"
      for no, e in enumerate(ctx.guild.emojis, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Emojis in {ctx.guild.name} - {len(ctx.guild.emojis)}", ctx.author), mention_author=False)

  @__list_.command(name="roles",
                   aliases=["role"],
                   help="List of all roles in the server with ids",
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  @commands.has_permissions(manage_roles=True)
  async def list_roles(self, ctx):
    guild = ctx.guild
    roles = sorted(guild.roles, key=lambda r: r.position, reverse=True)
    
    entries = [
      f"`{no}.` {role.mention} - ID: `{role.id}`"
      for no, role in enumerate(roles, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Roles in {guild.name} - {len(guild.roles)}", ctx.author), mention_author=False)

  @__list_.command(name="bots",
                   aliases=["bot"],
                   help="List of All Bots in a server",
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_bots(self, ctx):
    guild = ctx.guild
    bots = [member for member in guild.members if member.bot]
    if not bots:
      return await ctx.reply(view=v2_msg("Bots", f"There are no bots in **{guild.name}**."), mention_author=False)
    
    bots = sorted(bots, key=lambda member: member.joined_at)
    entries = [
      f"`#{no}.` {mem.mention} - Joined: <t:{int(mem.joined_at.timestamp())}:D>"
      for no, mem in enumerate(bots, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Bots in {guild.name} - {len(bots)}", ctx.author), mention_author=False)

  @__list_.command(name="admins",
                   aliases=["admin"],
                   help="List of all Admins of the Guild",
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_admin(self, ctx):
    admins = [mem for mem in ctx.guild.members if mem.guild_permissions.administrator]
    if not admins:
      return await ctx.reply(view=v2_msg("Admins", f"There are no admins in **{ctx.guild.name}**."), mention_author=False)
    
    admins = sorted(admins, key=lambda mem: not mem.bot)
    entries = [
      f"`#{no}.` {mem.mention} - Created: <t:{int(mem.created_at.timestamp())}:D>"
      for no, mem in enumerate(admins, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Admins in {ctx.guild.name} - {len(admins)}", ctx.author), mention_author=False)

  @__list_.command(name="invoice", help="List of all users in a voice channel", aliases=["invc"], with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def listusers(self, ctx):
    if not ctx.author.voice:
      return await ctx.reply(view=v2_msg("Voice List", "You are not connected to a voice channel."), mention_author=False)
    
    members = ctx.author.voice.channel.members
    if not members:
      return await ctx.reply(view=v2_msg("Voice List", f"There are no users in **{ctx.author.voice.channel.name}**."), mention_author=False)
    
    entries = [
      f"`[{n}]` {member.mention}"
      for n, member in enumerate(members, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Voice List - {ctx.author.voice.channel.name} - {len(members)}", ctx.author), mention_author=False)

  @__list_.command(name="moderators", help= "List of All Admins of a server", aliases=["mods"], with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_mod(self, ctx):
    mods = [
      mem for mem in ctx.guild.members
      if mem.guild_permissions.ban_members or mem.guild_permissions.kick_members
    ]
    if not mods:
      return await ctx.reply(view=v2_msg("Moderators", f"There are no moderators in **{ctx.guild.name}**."), mention_author=False)
    
    mods = sorted(mods, key=lambda mem: mem.joined_at)
    entries = [
      f"`#{no}.` {mem.mention} - Joined: <t:{int(mem.joined_at.timestamp())}:D>"
      for no, mem in enumerate(mods, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Moderators in {ctx.guild.name} - {len(mods)}", ctx.author), mention_author=False)

  @__list_.command(name="early", aliases=["sup"], help= "List of members that have Early Supporter badge.", with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_early(self, ctx):
    early_supporters = [
      memb for memb in ctx.guild.members
      if memb.public_flags.early_supporter
    ]
    if not early_supporters:
      return await ctx.reply(view=v2_msg("Early Supporters", f"There are no early supporters in **{ctx.guild.name}**."), mention_author=False)
    
    early_supporters = sorted(early_supporters, key=lambda memb: memb.created_at)
    entries = [
      f"`#{no}.` {mem.mention} - Created: <t:{int(mem.created_at.timestamp())}:D>"
      for no, mem in enumerate(early_supporters, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Early Supporters in {ctx.guild.name} - {len(early_supporters)}", ctx.author), mention_author=False)

  @__list_.command(name="activedeveloper", help= "List of members that have Active Developer badge.",
                   aliases=["activedev"],
                   with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_activedeveloper(self, ctx):
    active_devs = [
      memb for memb in ctx.guild.members
      if memb.public_flags.active_developer
    ]
    if not active_devs:
      return await ctx.reply(view=v2_msg("Active Developers", f"There are no active developers in **{ctx.guild.name}**."), mention_author=False)
    
    active_devs = sorted(active_devs, key=lambda memb: memb.created_at)
    entries = [
      f"`#{no}.` {mem.mention} - Created: <t:{int(mem.created_at.timestamp())}:D>"
      for no, mem in enumerate(active_devs, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Active Developers in {ctx.guild.name} - {len(active_devs)}", ctx.author), mention_author=False)

  @__list_.command(name="createdat", help= "List of Account Creation Date of all Users", with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_cpos(self, ctx):
    members = sorted(ctx.guild.members, key=lambda memb: memb.created_at)
    entries = [
      f"`#{no}.` {mem.mention} - Created: <t:{int(mem.created_at.timestamp())}:D>"
      for no, mem in enumerate(members, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Account Creation Dates in {ctx.guild.name} - {len(members)}", ctx.author), mention_author=False)

  @__list_.command(name="joinedat", help= "List of Guild Joined date of all Users", with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def list_joinpos(self, ctx):
    members = sorted(ctx.guild.members, key=lambda memb: memb.joined_at)
    entries = [
      f"`#{no}.` {mem.mention} - Joined: <t:{int(mem.joined_at.timestamp())}:D>"
      for no, mem in enumerate(members, start=1)
    ]
    await ctx.reply(view=V2Paginator(entries, f"Join Dates in {ctx.guild.name} - {len(members)}", ctx.author), mention_author=False)




  @commands.command(name="joined-at",
                    help="Shows when a user joined",
                    usage="joined-at [user]",
                    with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def joined_at(self, ctx):
    joined = ctx.author.joined_at.strftime("%a, %d %b %Y %I:%M %p")
    await ctx.send(embed=discord.Embed(
      title="joined-at", description="**`%s`**" % (joined), color=self.color))

  @commands.command(name="github", usage="github [search]")
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def github(self, ctx, *, search_query):
    json = requests.get(
      f"https://api.github.com/search/repositories?q={search_query}").json()

    if json["total_count"] == 0:
      await ctx.send(f"No matching repositories found with the name: {search_query}")
    else:
      await ctx.send(
        f"Found result for '{search_query}':\n{json['items'][0]['html_url']}")

  @commands.hybrid_command(name="vcinfo",
                           description="View information about a voice channel.",
                           help="View information about a voice channel.", 
                           usage="<VoiceChannel>",
                           with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def vcinfo(self, ctx, channel: discord.VoiceChannel = None):
    if channel is None:
      await ctx.reply(f"{cross} Please provide a valid voice channel.")
      return
    
    user_limit_text = f"\n**User Limit:** {channel.user_limit}" if channel.user_limit else ""
    overwrites_text = ""
    if channel.overwrites:
      overwrites = []
      for role, permissions in channel.overwrites.items():
        overwrites.append(f"**{role}**: {permissions}")
      overwrites_text = f"\n\n**Overwrites:**\n" + "\n".join(overwrites)
    
    description = f"**ID:** {channel.id}\n**Members:** {len(channel.members)}\n**Bitrate:** {channel.bitrate/1000} kbps\n**Created At:** {channel.created_at.strftime('%Y-%m-%d %H:%M:%S')}\n**Category:** {channel.category.name if channel.category else 'None'}\n**Region:** {channel.rtc_region}{user_limit_text}{overwrites_text}"
    
    view = ui.LayoutView(timeout=180)
    container = ui.Container()
    container.add_item(ui.TextDisplay(f"### Voice Channel Info - {channel.name}\n{description}"))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    
    join_btn = ui.Button(label="Join", style=discord.ButtonStyle.green, url=f"https://discord.com/channels/{ctx.guild.id}/{channel.id}")
    invite_btn = ui.Button(label="Invite", style=discord.ButtonStyle.secondary, url=f"https://discord.com/channels/{ctx.guild.id}/{channel.id}/invite")
    container.add_item(ui.ActionRow(join_btn, invite_btn))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    container.add_item(ui.TextDisplay(f"-#  Requested by {ctx.author.display_name} "))
    
    view.add_item(container)
    await ctx.send(view=view)


  @commands.hybrid_command(name="channelinfo",
     aliases=['cinfo', 'ci'],
     description='Get information about a channel.',
     help='Get information about a channel.',
     usage="<Channel>",
     with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def channelinfo(self, ctx, channel: discord.TextChannel = None):
    if channel is None:
      channel = ctx.channel
    
    slowmode_text = f"{channel.slowmode_delay} seconds" if channel.slowmode_delay else "None"
    description = f"**ID:** {channel.id}\n**Created At:** {channel.created_at.strftime('%Y-%m-%d %H:%M:%S')}\n**Category:** {channel.category.name if channel.category else 'None'}\n**Topic:** {channel.topic if channel.topic else 'None'}\n**Slowmode:** {slowmode_text}\n**NSFW:** {channel.is_nsfw()}"
    
    view = ui.LayoutView(timeout=180)
    container = ui.Container()
    container.add_item(ui.TextDisplay(f"### Channel Info - {channel.name}\n{description}"))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    
    async def show_overwrites(interaction: discord.Interaction):
      if interaction.user.id != ctx.author.id:
        await interaction.response.send_message("Uh oh! That message doesn't belong to you. You must run this command to interact with it.", ephemeral=True)
        return
      
      overwrites = []
      for target, perms in channel.overwrites.items():
        permissions = {
          "View Channel": perms.view_channel,
          "Send Messages": perms.send_messages,
          "Read Message History": perms.read_message_history,
          "Manage Messages": perms.manage_messages,
          "Embed Links": perms.embed_links,
          "Attach Files": perms.attach_files,
          "Manage Channels": perms.manage_channels,
          "Manage Permissions": perms.manage_permissions,
          "Manage Webhooks": perms.manage_webhooks,
          "Create Instant Invite": perms.create_instant_invite,
          "Add Reactions": perms.add_reactions,
          "Mention Everyone": perms.mention_everyone,
          "Kick Members": perms.kick_members,
          "Ban Members": perms.ban_members,
          "Moderate Members": perms.moderate_members,
          "Send TTS Messages": perms.send_tts_messages,
          "Use External Emojis": perms.external_emojis,
          "Use External Stickers": perms.external_stickers,
          "View Audit Log": perms.view_audit_log,
          "Voice Mute Members": perms.mute_members,
          "Voice Deafen Members": perms.deafen_members,
          "Administrator": perms.administrator
        }
        overwrites.append(f"**For {target.name}**\n" +
                          "\n".join(f"  * **{perm}:** {'<:Lovebite_Tick:1575858735887159316>' if value else '<:hedwig_wrong:1575869075660214303>' if value is False else '⛔'}" for perm, value in permissions.items()))
      
      overwrite_content = "\n".join(overwrites) if overwrites else "No overwrites for this channel."
      await interaction.response.send_message(view=v2_msg(f"Overwrites for {channel.name}", overwrite_content, ctx.author), ephemeral=True)
    
    overwrite_btn = ui.Button(label="Show Overwrites", style=discord.ButtonStyle.primary)
    overwrite_btn.callback = show_overwrites
    redirect_btn = ui.Button(label="Redirect Channel", style=discord.ButtonStyle.green, url=f"https://discord.com/channels/{ctx.guild.id}/{channel.id}")
    container.add_item(ui.ActionRow(overwrite_btn, redirect_btn))
    container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
    container.add_item(ui.TextDisplay(f"-#  Requested by {ctx.author.display_name} "))
    
    view.add_item(container)
    await ctx.send(view=view)


    
    
    



  
  @commands.command(name="permissions", aliases= ["perms"],
                           help="Check and list the key permissions of a specific user",
                           usage="perms <user>",
                           with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 3, commands.BucketType.user)
  async def keyperms(self, ctx, member: discord.Member):
    key_permissions = []

    if member.guild_permissions.administrator:
      key_permissions.append("Administrator")
    if member.guild_permissions.manage_guild:
      key_permissions.append("Manage Server")
    if member.guild_permissions.manage_roles:
      key_permissions.append("Manage Roles")
    if member.guild_permissions.manage_channels:
      key_permissions.append("Manage Channels")
    if member.guild_permissions.manage_webhooks:
      key_permissions.append("Manage Webhooks")
    if member.guild_permissions.manage_messages:
      key_permissions.append("Manage Messages")
    if member.guild_permissions.manage_threads:
      key_permissions.append("Manage Threads")
    if member.guild_permissions.manage_events:
      key_permissions.append("Manage Events")
    if member.guild_permissions.manage_permissions:
      key_permissions.append("Manage Permissions")
    if member.guild_permissions.manage_nicknames:
      key_permissions.append("Manage Nicknames")
    if member.guild_permissions.manage_emojis:
      key_permissions.append("Manage Emojis")
    if member.guild_permissions.manage_emojis_and_stickers:
      key_permissions.append("Manage Emojis and Stickers")
    if member.guild_permissions.kick_members:
      key_permissions.append("Kick Members")
    if member.guild_permissions.ban_members:
      key_permissions.append("Ban Members")
    if member.guild_permissions.moderate_members:
      key_permissions.append("Moderate Members")
    if member.guild_permissions.mute_members:
      key_permissions.append("Mute Members (VC)")
    if member.guild_permissions.deafen_members:
      key_permissions.append("Deafen Members")
    if member.guild_permissions.move_members:
      key_permissions.append("Move Members")
    if member.guild_permissions.priority_speaker:
      key_permissions.append("Priority Speaker")
    if member.guild_permissions.send_messages:
      key_permissions.append("Send Messages")
    if member.guild_permissions.create_instant_invite:
      key_permissions.append("Create Instant Invite")
    if member.guild_permissions.add_reactions:
      key_permissions.append("Add Reactions")
    if member.guild_permissions.mention_everyone:
      key_permissions.append("Mention Everyone")
    if member.guild_permissions.embed_links:
      key_permissions.append("Embed Links")
    if member.guild_permissions.attach_files:
      key_permissions.append("Attach Files")
    if member.guild_permissions.read_message_history:
      key_permissions.append("Read Message History")
    if member.guild_permissions.external_emojis:
      key_permissions.append("Use External Emojis")
    if member.guild_permissions.external_stickers:
      key_permissions.append("Use External Stickers")
    if member.guild_permissions.send_tts_messages:
      key_permissions.append("Send TTS Messages")
    if member.guild_permissions.view_audit_log:
      key_permissions.append("View Audit Log")
    if member.guild_permissions.stream:
      key_permissions.append("Stream")
    if member.guild_permissions.connect:
      key_permissions.append("Connect (Voice)")
    if member.guild_permissions.speak:
      key_permissions.append("Speak (Voice)")
    if member.guild_permissions.use_voice_activation:
      key_permissions.append("Use Voice Activation")
    if member.guild_permissions.use_soundboard:
      key_permissions.append("Use Soundboard")
    if member.guild_permissions.use_application_commands:
      key_permissions.append("Use Application Commands")
    if member.guild_permissions.request_to_speak:
      key_permissions.append("Request to Speak")
    if member.guild_permissions.create_public_threads:
      key_permissions.append("Create Public Threads")
    if member.guild_permissions.create_private_threads:
      key_permissions.append("Create Private Threads")
    if member.guild_permissions.send_messages_in_threads:
      key_permissions.append("Send Messages in Threads")
    if member.guild_permissions.use_embedded_activities:
      key_permissions.append("Use Embedded Activities")
    
    if key_permissions:
      permissions_list = ", ".join([f"`{perm}`" for perm in key_permissions])
    else:
      permissions_list = "None"

    view = v2_msg(
        title=f"Key Permissions of {member}",
        description=permissions_list,
        author=ctx.author
    )
    await ctx.reply(view=view, mention_author=False)

  




  @commands.hybrid_command(name="report",
                           aliases=["bug"],
                           usage='Report <bug>',
                           description='Report a bug to the Development team.',
                           help='Report a bug to the Development team.',
                           with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 30, commands.BucketType.channel)
  async def report(self, ctx, *, bug):
    # Prepare embed for channel/webhook
    embed = discord.Embed(title='Bug Reported',
                          color=0x1A1818)
    embed.set_author(name=ctx.author.name, icon_url=ctx.author.avatar.url if ctx.author.avatar else ctx.author.default_avatar.url)
    embed.add_field(name='Reported By',
                    value=f'<@{ctx.author.id}> - `{ctx.author.name}`',
                    inline=False)
    embed.add_field(name='User Id',
                    value=f'`{ctx.author.id}`',
                    inline=False)
    embed.add_field(name='Bug',
                    value=bug,
                    inline=False)
    embed.add_field(name="Server", value=ctx.guild.name, inline=False)
    embed.add_field(name="Channel", value=ctx.channel.name, inline=False)
    embed.add_field(name="Guild ID", value=ctx.guild.id, inline=True)
    embed.add_field(name="Channel ID", value=ctx.channel.id, inline=True)
    
    # Send to webhook if configured, otherwise send to channel
    sent = False
    if BUG_WEBHOOK_URL and not BUG_WEBHOOK_URL.startswith("https://discord.com/api/webhooks/YOUR_WEBHOOK"):
      try:
        async with aiohttp.ClientSession() as session:
          webhook = discord.Webhook.from_url(BUG_WEBHOOK_URL, session=session)
          await webhook.send(embed=embed)
        sent = True
      except Exception as e:
        print(f"Failed to send bug report to webhook: {e}")
    
    # If webhook failed, fallback to channel
    if not sent:
      channel = self.bot.get_channel(1463340526341324992)
      if channel:
        await channel.send(embed=embed)
    
    # Send confirmation using v2 components
    description = f"**Bug Report:**\n{bug}\n\n**Server:** {ctx.guild.name}\n**Channel:** {ctx.channel.mention}"
    view = v2_msg(
        title=f"{tick} Bug Reported",
        description="Thank you for reporting the bug. We will look into it shortly.",
        content=description,
        author=ctx.author
    )
    await ctx.reply(view=view, mention_author=False)

  @commands.hybrid_command(name="suggestion",
                           aliases=["suggest"],
                           usage='suggestion <suggestion>',
                           description='Send a suggestion to the Development team.',
                           help='Send a suggestion to the Development team.',
                           with_app_command=True)
  @blacklist_check()
  @ignore_check()
  @commands.cooldown(1, 30, commands.BucketType.channel)
  async def suggestion(self, ctx, *, suggestion_text):
    # Prepare embed for webhook
    embed = discord.Embed(title='Suggestion Received',
                          color=0x1A1818)
    embed.set_author(name=ctx.author.name, icon_url=ctx.author.avatar.url if ctx.author.avatar else ctx.author.default_avatar.url)
    embed.add_field(name='Reported By',
                    value=f'<@{ctx.author.id}> - `{ctx.author.name}`',
                    inline=False)
    embed.add_field(name='User Id',
                    value=f'`{ctx.author.id}`',
                    inline=False)
    embed.add_field(name='Suggestion',
                    value=suggestion_text,
                    inline=False)
    embed.add_field(name="Server", value=ctx.guild.name, inline=False)
    embed.add_field(name="Channel", value=ctx.channel.name, inline=False)
    embed.add_field(name="Guild ID", value=ctx.guild.id, inline=True)
    embed.add_field(name="Channel ID", value=ctx.channel.id, inline=True)
    
    # Send to webhook if configured, otherwise send to channel
    sent = False
    if SUGGESTION_WEBHOOK_URL and not SUGGESTION_WEBHOOK_URL.startswith("https://discord.com/api/webhooks/YOUR_SUGGESTION"):
      try:
        async with aiohttp.ClientSession() as session:
          webhook = discord.Webhook.from_url(SUGGESTION_WEBHOOK_URL, session=session)
          await webhook.send(embed=embed)
        sent = True
      except Exception as e:
        print(f"Failed to send suggestion to webhook: {e}")
    
    # If webhook failed, fallback to channel
    if not sent:
      channel = self.bot.get_channel(1463340526341324992)
      if channel:
        await channel.send(embed=embed)
    
    # Send confirmation using v2 components
    description = f"**Suggestion:**\n{suggestion_text}\n\n**Server:** {ctx.guild.name}\n**Channel:** {ctx.channel.mention}"
    view = v2_msg(
        title=f"{tick} Suggestion Received",
        description="Thank you for your suggestion. We will review it shortly.",
        content=description,
        author=ctx.author
    )
    await ctx.reply(view=view, mention_author=False)

