import discord
from discord.ext import commands
import re
import asyncio

class Brotherhood(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="calculate", aliases=["calc", "math"])
    @commands.cooldown(1, 20, commands.BucketType.user) # 1 use every 20 seconds
    async def calculate(self, ctx, *, expression: str = None):
        if expression is None:
            return await ctx.reply("<:hedwig_wrong:1575869075660214303> Please provide an expression! Usage: `!calculate 5 + (2 * 10)`")

        # Basic Sanitization
        sanitized_expression = re.sub(r'[^0-9+\-*/().\s]', '', expression)

        if not sanitized_expression.strip():
            return await ctx.reply("<:hedwig_wrong:1575869075660214303> Invalid characters detected. Use numbers and `+ - * / ( )` only.")

        try:
            # Restricted eval for basic math
            result = eval(sanitized_expression, {"__builtins__": None}, {})
            
            if isinstance(result, float) and result.is_integer():
                result = int(result)
            elif isinstance(result, float):
                result = round(result, 4)

            response_text = (
                f"<:dots:1450825414044815440> **Math Analysis Results**\n\n"
                f"**__Calculation Assessment__**\n"
                f"<:black_dot:1451489058223161365> Processing input: `{expression}`\n\n"
                f"**__Result Details__**\n"
                f"> <a:Lovebite_pink_arrow:1575879733705572493> Expression: `{sanitized_expression}`\n"
                f"> <a:Lovebite_pink_arrow:1575879733705572493> Final Output: **{result}**\n\n"
                f"**__Math Facts__**\n"
                f"> <:dots:1450825414044815440> Complexity: **{'High' if len(expression) > 10 else 'Simple'}**\n"
                f"> <:dots:1450825414044815440> Status: **Success <:Lovebite_Tick:1575858735887159316>**"
            )

            embed = discord.Embed(description=response_text, color=0x2f3136)
            embed.set_footer(text=f"Calculated for {ctx.author.name}", icon_url=ctx.author.display_avatar.url)
            
            await ctx.reply(embed=embed)

        except ZeroDivisionError:
            await ctx.reply("<:hedwig_wrong:1575869075660214303> Error: You cannot divide by zero!")
        except Exception:
            await ctx.reply("<:hedwig_wrong:1575869075660214303> Error: That expression is too complex or invalid.")

    # Error handler to tell users they are on cooldown
    @calculate.error
    async def calculate_error(self, ctx, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.reply(f"<:hedwig_wrong:1575869075660214303> **Slow down!** Try again in **{error.retry_after:.1f}s**.")
        else:
            # For any other errors, let the bot owner know in console
            print(f"Error in calculate command: {error}")

    @commands.group(name="channel", invoke_without_command=True)
    @commands.has_permissions(manage_channels=True)
    async def channel(self, ctx):
        await ctx.send("Use `channel rename` or `channel delete/remove`.")

    @channel.command(name="rename")
    @commands.has_permissions(manage_channels=True)
    async def channel_rename(self, ctx, first: str = None, *, rest: str = None):
        """Rename a channel. Usage:
        `channel rename <#channel|id> <new name>` or `channel rename <new name>` (runs on current channel)
        """
        # Try to resolve first argument as a channel mention or id
        target = None
        new_name = None
        if first:
            m = re.match(r'<#(\d+)>', first)
            if m:
                cid = int(m.group(1))
                target = ctx.guild.get_channel(cid)
            elif first.isdigit():
                target = ctx.guild.get_channel(int(first))
            else:
                # treat `first` as part of name
                target = ctx.channel
                new_name = (first + (" " + rest if rest else "")).strip()
        else:
            target = ctx.channel
            new_name = rest

        if not new_name and target == ctx.channel and rest:
            new_name = rest

        if not new_name:
            return await ctx.reply("Please provide a new name for the channel.")

        if not target:
            return await ctx.reply("Could not find the specified channel.")

        try:
            await target.edit(name=new_name)
            await ctx.reply(f"<:Lovebite_Tick:1575858735887159316> Renamed channel {target.mention} to `{new_name}`")
        except Exception as e:
            await ctx.reply(f"<:crossout:1575858163004088370> Failed to rename channel: {e}")

    @channel.command(name="delete", aliases=["remove"]) 
    @commands.has_permissions(manage_channels=True)
    async def channel_delete(self, ctx, target_arg: str = None):
        """Delete a channel. Usage:
        `channel delete <#channel|id>` or `channel delete` to delete current channel.
        If the argument isn't a valid mention or id, nothing will be done.
        """
        # safeguard: if user passed non-resolvable text like "karna hoga", do nothing
        target = None
        if not target_arg:
            target = ctx.channel
        else:
            m = re.match(r'<#(\d+)>', target_arg)
            if m:
                cid = int(m.group(1))
                target = ctx.guild.get_channel(cid)
            elif target_arg.isdigit():
                target = ctx.guild.get_channel(int(target_arg))
            else:
                return await ctx.reply("Invalid channel identifier provided; nothing done.")

        if not target:
            return await ctx.reply("Channel not found; nothing done.")

        try:
            await target.delete()
            await ctx.reply(f"<:Lovebite_Tick:1575858735887159316> Channel {target.name} deleted.")
        except Exception as e:
            await ctx.reply(f"<:crossout:1575858163004088370> Failed to delete channel: {e}")

async def setup(bot):
    await bot.add_cog(Brotherhood(bot))