import discord
from discord.ext import commands
from core.Cog import Cog

class Loggingdrop(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:extra:1389892183401824287>'
        label = "Logging"
        description = "Advance Logging Command"
        return emoji, label, description

    @commands.group()
    async def __Logging__(self, ctx: commands.Context):
        """
        All the Logging and Audit related commands.

        `logging setup`, `logging remove`, `logging avatar <url>`, `logging enable`, `logging disable`,
        `logging ignore channel add`, `logging ignore channel remove`, `logging status`,
        `logging ignore user add`, `logging ignore user remove`,
        `logging ignored channels list`, `logging ignored users list`

        """
        pass

