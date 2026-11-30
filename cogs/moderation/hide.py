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

class Hide(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="hide", aliases=["hidechannel"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def hide_command(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel 
        target_role = ctx.guild.default_role
        overwrites = channel.overwrites_for(target_role)

        # Check if already hidden
        if overwrites.view_channel is False:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> Already hidden."), mention_author=False)

        # Execution
        overwrites.update(view_channel=False, read_messages=False)
        await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Hide by {ctx.author}")

        # Success message
        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Hidden {channel.mention} for @everyone"))

    @hide_command.error
    async def hide_command_error(self, ctx, error):
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "You need Manage Roles permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "Bot needs Manage Roles permission."
        await ctx.send(view=v2_msg(f"<:crossx:1531646651163217920> {msg}"), delete_after=10)

    @commands.hybrid_command(name="hideall", aliases=["hideguild"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def hideall_command(self, ctx):
        target_role = ctx.guild.default_role
        
        already_hidden = all(
            channel.overwrites_for(target_role).view_channel is False 
            for channel in ctx.guild.text_channels
        )

        if already_hidden:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> All channels already hidden."), mention_author=False)

        await ctx.defer() 
        hidden_count = 0
        
        for channel in ctx.guild.text_channels:
            overwrites = channel.overwrites_for(target_role)
            if overwrites.view_channel is not False:
                overwrites.update(view_channel=False)
                try:
                    await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Hideall by {ctx.author}")
                    hidden_count += 1
                except discord.Forbidden:
                    continue

        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Hidden {hidden_count} channels for @everyone"))

async def setup(bot):
    await bot.add_cog(Hide(bot))