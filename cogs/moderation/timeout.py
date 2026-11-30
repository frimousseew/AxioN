import discord
from discord.ext import commands
from discord import ui
from datetime import timedelta
import re
from utils.Tools import *

class MuteView(ui.LayoutView):
    def __init__(self, ctx, user, color):
        super().__init__(timeout=None)
        self.ctx = ctx
        self.user = user
        self.color = color

    @ui.button(label="Unmute", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
    async def unmute_button(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("<:hedwig_wrong:1575869075660214303> You are not the responsible moderator.", ephemeral=True)

        # Remove timeout
        await self.user.edit(timed_out_until=None, reason=f"Unmuted via button by {interaction.user}")

        # Update to minimal "Restored" state
        new_view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.green())
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Timeout Removed\n{self.user.mention} is no longer muted."),
            accessory=ui.Thumbnail(self.ctx.author.display_avatar.url)
        ))
        new_view.add_item(container)
        await interaction.response.edit_message(view=new_view)

class Mute(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    def parse_time(self, time_str):
        time_pattern = r"(\d+)([mhd])"
        match = re.match(time_pattern, time_str)
        if match:
            time_value = int(match.group(1))
            time_unit = match.group(2)
            if time_unit == 'm' and 0 < time_value <= 10080:
                return timedelta(minutes=time_value), f"{time_value}m"
            elif time_unit == 'h' and 0 < time_value <= 168:
                return timedelta(hours=time_value), f"{time_value}h"
            elif time_unit == 'd' and 0 < time_value <= 28:
                return timedelta(days=time_value), f"{time_value}d"
        return None, None

    @commands.hybrid_command(name="mute", aliases=["timeout", "stfu"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    async def mute_command(self, ctx, user: discord.Member, time: str = "24h", *, reason="No reason provided"):
        
        # --- Hierarchy Checks ---
        error_view = ui.LayoutView()
        err_container = ui.Container(accent_color=discord.Color.red())
        
        if user.id == ctx.author.id:
            err_container.add_item(ui.Section(ui.TextDisplay(content="**Error:** You cannot mute yourself."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)
        
        if user.id == ctx.guild.owner_id:
            err_container.add_item(ui.Section(ui.TextDisplay(content="**Error:** I cannot mute the server owner."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        if ctx.author.id != ctx.guild.owner_id and user.top_role >= ctx.author.top_role:
            err_container.add_item(ui.Section(ui.TextDisplay(content="**Error:** Role hierarchy error (User)."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        if user.top_role >= ctx.guild.me.top_role:
            err_container.add_item(ui.Section(ui.TextDisplay(content="**Error:** Role hierarchy error (Bot)."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        # --- Time Parsing ---
        time_delta, duration_text = self.parse_time(time)
        if not time_delta:
            err_container.add_item(ui.Section(ui.TextDisplay(content="**Error:** Invalid time! Use `10m`, `2h`, or `7d`."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        # --- Execution ---
        try:
            await user.send(f"<a:WARN:1575859117623353424> Muted in **{ctx.guild.name}** for **{duration_text}** | {reason}")
        except:
            pass

        await user.edit(timed_out_until=discord.utils.utcnow() + time_delta, reason=f"Muted by {ctx.author} | {reason}")

        # --- CV2 Style Success Layout ---
        view = MuteView(ctx, user, self.color)
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Muted\n**<:flame_invite:1575875386393497610> Target:** {user.mention}\n**Duration:** `{duration_text}`\n<:MekoModeration:1575883783956070542> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @mute_command.error
    async def mute_command_error(self, ctx, error):
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        msg = "An error occurred."
        if isinstance(error, commands.MissingPermissions):
            msg = "Missing `Moderate Members` permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I lack `Moderate Members` permission."
            
        container.add_item(ui.Section(ui.TextDisplay(content=f"**Denied:** {msg}"), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
        view.add_item(container)
        await ctx.send(view=view, delete_after=10)

