import discord
from discord.ext import commands
from discord import ui
from utils.Tools import *

class BanView(ui.LayoutView):
    def __init__(self, ctx, user, color):
        super().__init__(timeout=None)
        self.ctx = ctx
        self.user = user
        self.color = color

    @ui.button(label="Unban", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
    async def unban_button(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("<:hedwig_wrong:1575869075660214303> You aren't the moderator who issued this ban.", ephemeral=True)

        try:
            await interaction.guild.unban(self.user, reason=f"Unbanned via button by {interaction.user}")
            
            # Update UI to "Restored" state
            new_view = ui.LayoutView()
            container = ui.Container(accent_color=discord.Color.green())
            container.add_item(ui.Section(
                ui.TextDisplay(content=f"### Ban Revoked\n{self.user.mention} has been unbanned from the server."),
                accessory=ui.Thumbnail(self.ctx.author.display_avatar.url)
            ))
            new_view.add_item(container)
            await interaction.response.edit_message(view=new_view)
        except Exception as e:
            await interaction.response.send_message(f"Error: {e}", ephemeral=True)

class Ban(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    @commands.hybrid_command(name="ban", aliases=["hackban", "fuckban"])
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def ban_command(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        member = ctx.guild.get_member(user.id)

        # --- Hierarchy Checks (V2 Style) ---
        async def send_error(text):
            view = ui.LayoutView()
            container = ui.Container(accent_color=discord.Color.red())
            container.add_item(ui.Section(
                ui.TextDisplay(content=f"**Error:** {text}"),
                accessory=ui.Thumbnail(ctx.author.display_avatar.url)
            ))
            view.add_item(container)
            return await ctx.send(view=view, delete_after=10)

        if user.id == ctx.author.id: return await send_error("You cannot ban yourself.")
        if user.id == self.bot.user.id: return await send_error("You cannot ban me.")

        if member:
            if member.id == ctx.guild.owner_id:
                return await send_error("I cannot ban the owner.")
            if ctx.author.id != ctx.guild.owner_id and member.top_role >= ctx.author.top_role:
                return await send_error("Role hierarchy error (User).")
            if member.top_role >= ctx.guild.me.top_role:
                return await send_error("Role hierarchy error (Bot).")

        # --- Execution ---
        try:
            await ctx.guild.fetch_ban(user)
            return await send_error(f"{user} is already banned.")
        except discord.NotFound:
            try: await user.send(f"<a:WARN:1575859117623353424> Banned from **{ctx.guild.name}** | {reason}")
            except: pass
            await ctx.guild.ban(user, reason=f"Banned by {ctx.author} | {reason}")

        # --- Short CV2 Success Layout ---
        view = BanView(ctx, user, self.color)
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Banned\n**<:flame_invite:1575875386393497610> Target:** {user.mention}\n**<:features_icons:1575876356200210583> Moderator:** {ctx.author.mention}\n<:MekoModeration:1575883783956070542> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @ban_command.error
    async def ban_command_error(self, ctx, error):
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "Missing `Ban Members` permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I lack `Ban Members` permission."
            
        container.add_item(ui.Section(ui.TextDisplay(content=f"**Denied:** {msg}"), accessory=ui.Thumbnail(ctx.author.display_avatar.url)))
        view.add_item(container)
        await ctx.send(view=view, delete_after=10)

async def setup(bot):
    await bot.add_cog(Ban(bot))