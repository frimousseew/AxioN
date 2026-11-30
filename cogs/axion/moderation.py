import discord
from discord.ext import commands
from core.Cog import Cog

class _moderation(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:admin:1222100914203263006>'
        label = "Moderation"
        description = "Commands of Moderation"
        return emoji, label, description

    @commands.group()
    async def __Moderation__(self, ctx: commands.Context):
        """
        All the Moderation and Server Management related commands.

        `ban`, `unban`, `kick`, `mute`, `warn`, `clearwarns`, `nick`, 
        `slowmode`, `unslowmode`, `audit`, `kickrole`, `banrole`, 
        `kickrole wl`, `banrole wl`, `topcheck`, `lock`, `unlock`, 
        `lockall`, `unlockall`, `hide`, `unhide`, `hideall`, `unhideall`, 
        `clear`, `nuke`, `snipe`, `steal`, `enlarge`, `clone`, `deleteemoji`, `deletesticker`

        """
        pass

