import discord
from discord.ext import commands
from core.Cog import Cog

class _verification(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:web:1227202453309751298>'
        label = "Verification"
        description = "Commands of Verification"
        return emoji, label, description

    @commands.group()
    async def __Verification__(self, ctx: commands.Context):
        """
        All the Verification and System related commands.

        `verification setup`, `verification reset`, `verification enable`, 
        `verification disable`, `verification logs`, `verification status`, 
        `verification verify`, `verification role set`, `verification role remove`,
        `verification role reset`, `verification role show`, `verification edit
        """
        pass

