import discord
from discord.ext import commands
from core.Cog import Cog

class _automod(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:devs:1199284736032514120>'
        label = "Automod"
        description = "Commands of automod"
        return emoji, label, description

    @commands.group()
    async def __Automod__(self, ctx: commands.Context):
        """
        All the Automod related commands.

        `automod`, `automod enable`, `automod disable`, `automod punishment`, 
        `automod config`, `automod logging`, `automod ignore`, `automod unignore`, 
        `automod ignore channel`, `automod ignore role`, `automod ignore show`, 
        `automod ignore reset`, `automod unignore channel`, `automod unignore role`, 
        `blacklistword`, `blacklistword add`, `blacklistword remove`, 
        `blacklistword reset`, `blacklistword config`, `blacklistword bypass`
        `automod ignore user`, `automod unignore user`, `automod ignre user show`

        """
        pass

