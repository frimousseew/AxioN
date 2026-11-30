import discord
from discord.ext import commands
from core.Cog import Cog

class _customrole(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:utility:1232983033871728651>'
        label = "Role"
        description = "Commands of Role"
        return emoji, label, description

    @commands.group()
    async def __Customrole__(self, ctx: commands.Context):
        """
        All the Role and Setup related commands.

        `autorole`, `autorole config`, `autorole reset all`, 
        `autorole humans`, `autorole bots`, `role`, `role create`, 
        `role delete`, `role rename`, `role temp`, `roleicon`, `removerole`, 
        `setup`, `setup create`, `setup delete`, `setup list`, 
        `setup config`, `setup reset`, `staff`, `girl`, 
        `friend`, `vip`, `guest`

        """
        pass

