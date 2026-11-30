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

class Lock(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="lock", aliases=["lockchannel"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def lock_command(self, ctx, channel: discord.TextChannel = None):
        channel = channel or ctx.channel 
        target_role = ctx.guild.default_role
        overwrites = channel.overwrites_for(target_role)

        # Check if already locked
        if overwrites.send_messages is False:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> Already locked."), mention_author=False)

        # Execution
        overwrites.update(send_messages=False)
        await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Lock by {ctx.author}")

        # Success message
        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Locked {channel.mention} for @everyone"))

    @lock_command.error
    async def lock_command_error(self, ctx, error):
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "You need Manage Roles permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "Bot needs Manage Roles permission."
        await ctx.send(view=v2_msg(f"<:crossx:1531646651163217920> {msg}"), delete_after=10)

    @commands.hybrid_command(name="lockall", aliases=["lockguild"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.guild_only()
    async def lockall_command(self, ctx):
        target_role = ctx.guild.default_role
        
        already_locked = all(
            channel.overwrites_for(target_role).send_messages is False 
            for channel in ctx.guild.text_channels
        )

        if already_locked:
            return await ctx.reply(view=v2_msg("<:crossx:1531646651163217920> All channels already locked."), mention_author=False)

        await ctx.defer() 
        locked_count = 0
        
        for channel in ctx.guild.text_channels:
            overwrites = channel.overwrites_for(target_role)
            if overwrites.send_messages is not False:
                overwrites.update(send_messages=False)
                try:
                    await channel.set_permissions(target_role, overwrite=overwrites, reason=f"Lockall by {ctx.author}")
                    locked_count += 1
                except discord.Forbidden:
                    continue

        await ctx.send(view=v2_msg(f"<:Lovebite_Tick:1575858735887159316> Locked {locked_count} channels for @everyone"))

async def setup(bot):
    await bot.add_cog(Lock(bot))