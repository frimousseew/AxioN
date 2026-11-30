import discord
from discord.ext import commands
from core.Cog import Cog

class _extra(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:Mods:1199282520114593884>'
        label = "Utility"
        description = "Commands of Utility"
        return emoji, label, description

    @commands.group()
    async def __Utility__(self, ctx: commands.Context):
        """
        All the Utility and Information related commands.

        `botinfo`, `stats`, `ping`, `invite`, `github`, `serverinfo`, 
        `userinfo`, `roleinfo`, `vcinfo`, `channelinfo`, `joined-at`, 
        `badges`, `permissions`, `banner`, `boostcount`, `reminder`, 
        `timer`, `unbanall`, `media`, `media setup`, `media remove`, 
        `media config`, `media bypass`

        """
        pass

