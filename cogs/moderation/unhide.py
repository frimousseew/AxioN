import discord
from discord.ext import commands
from discord import ui
from utils.Tools import *

def v2_msg(text: str) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    c.add_item(ui.TextDisplay(text))
    view.add_item(c)
    return view

class Unhide(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="unhide", aliases=["unhidechannel"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def unhide_command(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel 
        target_role = ctx.guild.default_role
        overwrites = channel.overwrites_for(target_role)

        # Check if already visible
        if overwrites.view_channel is True or overwrites.view_channel is None:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> Already visible."), mention_author=False)

        # Execution
        overwrites.update(view_channel=True, read_messages=True)
        await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Unhide by {ctx.author}")

        # Success message
        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Unhidden {channel.mention} for @everyone"))

    @unhide_command.error
    async def unhide_command_error(self, ctx, error):
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "You need Manage Roles permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "Bot needs Manage Roles permission."
        await ctx.send(view=v2_msg(f"<:crossx:1531646651163217920> {msg}"), delete_after=10)

    @commands.hybrid_command(name="unhideall", aliases=["unhideguild"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def unhideall_command(self, ctx):
        target_role = ctx.guild.default_role
        
        already_visible = all(
            channel.overwrites_for(target_role).view_channel is not False 
            for channel in ctx.guild.text_channels
        )

        if already_visible:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> All channels already visible."), mention_author=False)

        await ctx.defer() 
        unhidden_count = 0
        
        for channel in ctx.guild.text_channels:
            overwrites = channel.overwrites_for(target_role)
            if overwrites.view_channel is False:
                overwrites.update(view_channel=True)
                try:
                    await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Unhideall by {ctx.author}")
                    unhidden_count += 1
                except discord.Forbidden:
                    continue

        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Unhidden {unhidden_count} channels for @everyone"))

async def setup(bot):
    await bot.add_cog(Unhide(bot))