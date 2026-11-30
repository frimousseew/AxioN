import discord
from discord.ext import commands
from discord import ui
from utils.Tools import *

class Kick(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    @commands.hybrid_command(name="kick", aliases=["kickmember"])
    @blacklist_check()
    @ignore_check()
    @top_check()
    @commands.has_permissions(kick_members=True)
    @commands.bot_has_permissions(kick_members=True)
    @commands.guild_only()
    async def kick_command(self, ctx, member: discord.Member, *, reason: str = "No reason provided"):
        
        # --- V2 Error Helper ---
        async def send_error(text):
            view = ui.LayoutView()
            container = ui.Container(accent_color=discord.Color.red())
            container.add_item(ui.Section(
                ui.TextDisplay(content=f"**Error:** {text}"),
                accessory=ui.Thumbnail(ctx.author.display_avatar.url)
            ))
            view.add_item(container)
            return await ctx.send(view=view, delete_after=10)

        # --- Hierarchy Checks ---
        if member == ctx.author:
            return await send_error("You cannot kick yourself.")
        if member == ctx.bot.user:
            return await send_error("You cannot kick me.")
        if ctx.author.id != ctx.guild.owner_id:
            if member.id == ctx.guild.owner_id:
                return await send_error("I cannot kick the server owner.")
            if ctx.author.top_role <= member.top_role:
                return await send_error("Role hierarchy error (User).")
        if ctx.guild.me.top_role <= member.top_role:
            return await send_error("Role hierarchy error (Bot).")

        # --- Execution ---
        try:
            await member.send(f"<a:WARN:1575859117623353424> You have been kicked from **{ctx.guild.name}** | {reason}")
        except:
            pass

        await member.kick(reason=f"Kicked by {ctx.author} | {reason}")

        # --- Short CV2 Style Success Layout ---
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Kicked\n**<:flame_invite:1575875386393497610> Target:** {member.mention}\n**<:features_icons:1575876356200210583> Moderator:** {ctx.author.mention}\n<:MekoPrefix:1575878564044214402> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        # Dismiss button in a new section to keep it clean
        container.add_item(ui.Section(
            ui.TextDisplay(content="*Action recorded in logs.*"),
            accessory=ui.Button(label="Dismiss", style=discord.ButtonStyle.gray, custom_id="dismiss_kick")
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @kick_command.error
    async def kick_command_error(self, ctx, error):
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "Missing `Kick Members` permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I lack `Kick Members` permission."
            
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"**Denied:** {msg}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        view.add_item(container)
        await ctx.send(view=view, delete_after=10)
