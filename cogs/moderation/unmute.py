import discord
from discord.ext import commands
from discord import ui
from datetime import timedelta
from utils.Tools import *

class UnmuteView(ui.LayoutView):
    def __init__(self, ctx, user, color):
        super().__init__(timeout=None)
        self.ctx = ctx
        self.user = user
        self.color = color

    @ui.button(label="Re-Mute (24h)", style=discord.ButtonStyle.danger, emoji="<:hedwig_wrong:1575869075660214303>")
    async def remute_button(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("<:hedwig_wrong:1575869075660214303> This session belongs to another moderator.", ephemeral=True)

        # Apply 24h timeout
        duration = discord.utils.utcnow() + timedelta(hours=24)
        await self.user.edit(timed_out_until=duration, reason=f"Re-muted via button by {interaction.user}")

        # Update UI to "Muted" state
        new_view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Re-Muted\n{self.user.mention} has been timed out again for **24h**."),
            accessory=ui.Thumbnail(self.ctx.author.display_avatar.url)
        ))
        new_view.add_item(container)
        await interaction.response.edit_message(view=new_view)

class Unmute(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    @commands.hybrid_command(name="unmute", aliases=["untimeout"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(moderate_members=True)
    @commands.bot_has_permissions(moderate_members=True)
    @commands.guild_only()
    async def unmute_command(self, ctx, user: discord.Member, *, reason: str = "No reason provided"):
        
        # --- Hierarchy/State Checks ---
        error_view = ui.LayoutView()
        err_container = ui.Container(accent_color=discord.Color.red())

        if not user.is_timed_out():
            err_container.add_item(ui.Section(ui.TextDisplay(content=f"**Error:** {user.mention} is not currently muted."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        if user.top_role >= ctx.guild.me.top_role:
            err_container.add_item(ui.Section(ui.TextDisplay(content=f"**Error:** Hierarchy issue. I cannot unmute {user.mention}."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        # --- Execution ---
        try:
            await user.edit(timed_out_until=None, reason=f"Unmuted by {ctx.author} | {reason}")
            try: await user.send(f"<:Lovebite_Tick:1575858735887159316> You have been unmuted in **{ctx.guild.name}**.")
            except: pass
        except discord.Forbidden:
            err_container.add_item(ui.Section(ui.TextDisplay(content=f"**Error:** I lack permissions to unmute {user.mention}."), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
            error_view.add_item(err_container)
            return await ctx.send(view=error_view, delete_after=10)

        # --- CV2 Style Success Layout ---
        view = UnmuteView(ctx, user, self.color)
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Timeout Removed\n**<:flame_invite:1575875386393497610> Target:** {user.mention}\n**<:features_icons:1575876356200210583> Moderator:** {ctx.author.mention}\n<:MekoModeration:1575883783956070542> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @unmute_command.error
    async def unmute_command_error(self, ctx, error):
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "Missing `Moderate Members` permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I lack `Moderate Members` permission."
            
        container.add_item(ui.Section(ui.TextDisplay(content=f"**Denied:** {msg}"), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
        view.add_item(container)
        await ctx.send(view=view, delete_after=10)

async def setup(bot):
    await bot.add_cog(Unmute(bot))