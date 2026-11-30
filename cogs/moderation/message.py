import discord
from discord.ext import commands
import asyncio
import re
from typing import *
from utils.Tools import *
from collections import Counter

# Time regex and converter (Preserved)
time_regex = re.compile(r"(?:(\d{1,5})(h|s|m|d))+?")
time_dict = {"h": 3600, "s": 1, "m": 60, "d": 86400}

def convert(argument):
    args = argument.lower()
    matches = re.findall(time_regex, args)
    time = 0
    for key, value in matches:
        try:
            time += time_dict[value] * float(key)
        except KeyError:
            raise commands.BadArgument(f"{value} is an invalid time key! h|m|s|d are valid arguments")
        except ValueError:
            raise commands.BadArgument(f"{key} is not a number!")
    return round(time)

async def do_removal(ctx, limit, predicate, *, before=None, after=None):
    if limit > 2000:
        return await ctx.reply(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> Too many messages to search (Max 2000).", color=0x2b2d31))

    if before is None:
        before = ctx.message
    else:
        before = discord.Object(id=before)

    if after is not None:
        after = discord.Object(id=after)

    try:
        deleted = await ctx.channel.purge(limit=limit, before=before, after=after, check=predicate)
    except discord.Forbidden:
        return await ctx.reply(embed=discord.Embed(description="<:hedwig_wrong:1575869075660214303> I do not have permissions to delete messages.", color=0x2b2d31))
    except discord.HTTPException as e:
        return await ctx.reply(embed=discord.Embed(description=f"<:hedwig_wrong:1575869075660214303> Error: {e}", color=0x2b2d31))

    count = len(deleted)
    spammers = Counter(m.author.display_name for m in deleted)
    
    # Aesthetic Result Embed
    embed = discord.Embed(color=0x2b2d31)
    embed.set_author(name="Purge Operation Complete", icon_url=ctx.author.display_avatar.url)
    embed.set_thumbnail(url=ctx.author.display_avatar.url)
    
    desc = [
        f"<:Lovebite_Tick:1575858735887159316> **Deleted:** `{count}` messages",
        f"<:MekoChannel:1575877763565625475> **Channel:** {ctx.channel.mention}",
        f"<:MekoRoleYellow:1575877476889006122> **<:features_icons:1575876356200210583> Moderator:** {ctx.author.mention}\n"
    ]
    
    if count > 0:
        desc.append("**Breakdown:**")
        top_spammers = sorted(spammers.items(), key=lambda t: t[1], reverse=True)[:5]
        for name, amount in top_spammers:
            desc.append(f"> {name}: `{amount}`")
    
    embed.description = "\n".join(desc)
    embed.set_footer(text="Auto-deleting in 7s")
    await ctx.send(embed=embed, delete_after=7)

class Message(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    @commands.group(invoke_without_command=True, aliases=["purge"], help="Clears the messages")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True)
    async def clear(self, ctx, Choice: Union[discord.Member, int], Amount: int = None):
        await ctx.message.delete()
        if isinstance(Choice, discord.Member):
            search = Amount or 5
            return await do_removal(ctx, search, lambda e: e.author == Choice)
        elif isinstance(Choice, int):
            return await do_removal(ctx, Choice, lambda e: True)

    @clear.command(help="Clears the messages having embeds")
    async def embeds(self, ctx, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: len(e.embeds))

    @clear.command(help="Clears the messages having files")
    async def files(self, ctx, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: len(e.attachments))

    @clear.command(help="Clears the messages having images")
    async def images(self, ctx, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: len(e.embeds) or len(e.attachments))

    @clear.command(name="all", help="Clears all messages")
    async def _remove_all(self, ctx, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: True)

    @clear.command(help="Clears the messages of a specific user")
    async def user(self, ctx, member: discord.Member, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: e.author == member)

    @clear.command(help="Clears the messages containing a specific string")
    async def contains(self, ctx, *, string: str):
        await ctx.message.delete()
        if len(string) < 3:
            return await ctx.reply("Substring length must be at least 3 characters.", delete_after=5)
        await do_removal(ctx, 100, lambda e: string.lower() in e.content.lower())

    @clear.command(name="bot", aliases=["bots","b"], help="Clears the messages sent by bot")
    async def _bot(self, ctx, prefix=None, search=100):
        await ctx.message.delete()
        def predicate(m):
            return (m.webhook_id is None and m.author.bot) or (prefix and m.content.startswith(prefix))
        await do_removal(ctx, search, predicate)

    @clear.command(name="emoji", aliases=["emojis"], help="Clears the messages having emojis")
    async def _emoji(self, ctx, search=100):
        await ctx.message.delete()
        custom_emoji = re.compile(r"<a?:[a-zA-Z0-9\_]+:([0-9]+)>")
        await do_removal(ctx, search, lambda m: custom_emoji.search(m.content))

    @clear.command(name="reactions", help="Clears the reaction from the messages")
    async def _reactions(self, ctx, search=100):
        await ctx.message.delete()
        if search > 2000:
            return await ctx.send(f"Too many messages to search for ({search}/2000)")

        total_reactions = 0
        async for message in ctx.history(limit=search, before=ctx.message):
            if len(message.reactions):
                total_reactions += sum(r.count for r in message.reactions)
                await message.clear_reactions()

        embed = discord.Embed(color=self.color, description=f"<:Lovebite_Tick:1575858735887159316> Successfully removed `{total_reactions}` reactions.")
        embed.set_author(name="Reaction Cleanup", icon_url=ctx.author.display_avatar.url)
        await ctx.send(embed=embed, delete_after=7)

    @commands.command(name="purgebots", aliases=["cleanup", "pb", "clearbot", "clearbots"])
    @commands.has_permissions(manage_messages=True)
    async def _purgebot_standalone(self, ctx, prefix=None, search=100):
        await ctx.message.delete()
        def predicate(m):
            return (m.webhook_id is None and m.author.bot) or (prefix and m.content.startswith(prefix))
        await do_removal(ctx, search, predicate)

    @commands.command(name="purgeuser", aliases=["pu", "cu", "clearuser"])
    @commands.has_permissions(manage_messages=True)
    async def purguser_standalone(self, ctx, member: discord.Member, search=100):
        await ctx.message.delete()
        await do_removal(ctx, search, lambda e: e.author == member)



