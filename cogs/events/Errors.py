import discord
import json
import aiosqlite
from discord.ext import commands
from utils.config import serverLink
from core import axion, Cog, Context
from utils.Tools import get_ignore_data

class Errors(Cog):
    def __init__(self, client: axion):
        self.client = client

    @commands.Cog.listener()
    async def on_command_error(self, ctx: Context, error):
        if ctx.command is None:
            return

        # Simple ignore list
        if isinstance(error, (commands.CommandNotFound, discord.HTTPException, commands.CommandInvokeError)):
            return

        # Helper for a large, consistent aesthetic embed
        def aesthetic_embed(title: str, description: str, color=0x2b2d31):
            embed = discord.Embed(color=color, description=description)
            embed.set_author(name=title, icon_url=self.client.user.display_avatar.url)
            # Large thumbnail on the side makes the embed look taller and cleaner
            embed.set_thumbnail(url=ctx.author.display_avatar.url)
            embed.set_footer(text=f"Requested by {ctx.author}", icon_url=ctx.author.display_avatar.url)
            return embed

        # --- Cooldown (Slow Down) ---
        if isinstance(error, commands.CommandOnCooldown):
            title = "Cooldown Active"
            desc = (
                f"Whoa, **slow down** there, {ctx.author.mention}!\n"
                f"You're using this command a bit too fast.\n\n"
                f"> **Retry In:** `{error.retry_after:.2f} seconds`"
            )
            return await ctx.reply(embed=aesthetic_embed(title, desc), delete_after=10)

        # --- Missing Permissions ---
        if isinstance(error, commands.MissingPermissions):
            missing = [perm.replace("_", " ").title() for perm in error.missing_permissions]
            fmt = ", ".join(missing)
            title = "Permissions Missing"
            desc = (
                f"You don't have enough authority for this.\n\n"
                f"> **Missing:** `{fmt}`\n"
                f"> **Command:** `{ctx.command.name}`"
            )
            ctx.command.reset_cooldown(ctx)
            return await ctx.reply(embed=aesthetic_embed(title, desc), delete_after=7)

        # --- Bot Missing Permissions ---
        if isinstance(error, commands.BotMissingPermissions):
            missing = ", ".join(error.missing_permissions).title()
            title = "Bot Permissions Required"
            desc = (
                f"I need more power to execute this command.\n\n"
                f"> **Required:** `{missing}`"
            )
            return await ctx.reply(embed=aesthetic_embed(title, desc), delete_after=7)

        # --- Command in Progress (Concurrency) ---
        if isinstance(error, commands.MaxConcurrencyReached):
            title = "Task in Progress"
            desc = (
                f"Please wait for the current task to finish.\n\n"
                f"> **Status:** `Busy Processing...`"
            )
            ctx.command.reset_cooldown(ctx)
            return await ctx.reply(embed=aesthetic_embed(title, desc), delete_after=10)

        # --- No Private Message (DMs) ---
        if isinstance(error, commands.NoPrivateMessage):
            title = "Server Only"
            desc = (
                f"Sorry, you can't use my commands in DMs!\n\n"
                f"> **Notice:** `Join a server to use me.`"
            )
            return await ctx.reply(embed=aesthetic_embed(title, desc), delete_after=20)

        # --- Argument Errors (Help Trigger) ---
        if isinstance(error, (commands.MissingRequiredArgument, commands.TooManyArguments, commands.BadArgument)):
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)
            return

        # --- Ignore System (Check Failure) ---
        if isinstance(error, commands.CheckFailure):
            data = await get_ignore_data(ctx.guild.id)
            if str(ctx.author.id) in data.get("bypassuser", []):
                return

            if str(ctx.channel.id) in data.get("channel", []):
                desc = "This **channel** is currently on the **ignored** list."
                return await ctx.reply(embed=aesthetic_embed("Channel Ignored", desc), delete_after=8)

            if str(ctx.author.id) in data.get("user", []):
                desc = "You are currently set as an **ignored user**."
                return await ctx.reply(embed=aesthetic_embed("User Ignored", desc), delete_after=8)

            if ctx.command.name in data.get("command", []) or any(a in data.get("command", []) for a in ctx.command.aliases):
                desc = f"The command `{ctx.command.name}` is **disabled** here."
                return await ctx.reply(embed=aesthetic_embed("Command Ignored", desc), delete_after=8)