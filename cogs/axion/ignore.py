import discord
from discord.ext import commands
from core.Cog import Cog

class _ignore(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:ignore:1224281352988397630>'
        label = "Ignore"
        description = "Commands of Ignore"
        return emoji, label, description

    @commands.group()
    async def __Ignore__(self, ctx: commands.Context):
        """
        All the Ignore and Exemption related commands.
        
        
        `ignore command add`, `ignore command remove,`, `ignore channel show`,
        `ignore channel add`,`ignore channel remove`, `ignore user add`, 
        `ignore user remove`, `ignore module add`, `ignore module remove`, 
        `ignore module show`, `ignore bypass channel add`, `ignore user show`,
        `ignore bypass channel remove`, `ignore bypass channel show`,
        `ignore bypass user add`, `ignore bypass user remove`,
        `ignore bypass user show`, `ignore command show`

        
        """
        pass
