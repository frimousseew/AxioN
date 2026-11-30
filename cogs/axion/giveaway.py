import discord
from discord.ext import commands
from core.Cog import Cog

class _giveaway(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:special:1199284052046389329>'
        label = "Giveaway"
        description = "Commands of Giveaway"
        return emoji, label, description

    @commands.group()
    async def __Giveaway__(self, ctx: commands.Context):
        """
        All the Giveaway management related commands.
        
        
        `gstart`, `gend`, `greroll`, `glist`
        
        """
        pass

