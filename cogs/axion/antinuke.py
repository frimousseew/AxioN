import discord
from discord.ext import commands
from core.Cog import Cog

class _antinuke(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:anti:1389892187805974558>'
        label = "Security"
        description = "Commands of Antinuke"
        return emoji, label, description

    @commands.group()
    async def __Antinuke__(self, ctx: commands.Context):
        """
        All the Security and Antinuke related commands.

        `antinuke`, `antinuke enable`, `antinuke disable`,`nightmode`, `antinuke logging`,
        `nightmode enable`, `nightmode disable`,`whitelist`, `whitelist reset`, 
        `unwhitelist`, `whitelisted`,`extraowner`, `extraowner set`, `extraowner view`, 
        `extraowner reset`, `emergency`, `emergency enable`, `emergency disable`,
        `emergency role add`, `emergency role remove`, `emergency role list`,
        `emergency authorise add`, `emergency authorise remove`, `emergency authors`,
        `wlrole add`, `wlrole remove`, `wlrole list` `topcheck enable`, `topckeck disable`, 
        `trusted add`, `trusted remove`, `trusted show`,`trusted reset`, `vanityguard enable`, 
        `vanityguard disable`, `vanityguard status`, `vanityguard punishment`,
        `vanityguard whitelist add`, `vanityguard whitelist remove`, `vanityuard logs`,
        `vanityguard whitelist list`


        """
        pass

