import discord
from discord.ext import commands
from core.Cog import Cog

class _welcome(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:welc:1188198497120423957>'
        label = "Welcomer"
        description = "Command Of Welcomer"
        return emoji, label, description

    @commands.group()
    async def __Welcomer__(self, ctx: commands.Context):
        """
        All the Greeting and Welcome management related commands.

        `greet setup`, `greet reset`, `greet channel`, 
        `greet config`, `greet autodelete`, `greet edit`, 
        `greet test`, `leave setup`, `leave reset`, `leave channel`,
        `leave test`, `leave autodelete`, `leave edit`
        `fastgreet add`, `fastgreet remove`, `fastgreet list`,

        """
        pass

