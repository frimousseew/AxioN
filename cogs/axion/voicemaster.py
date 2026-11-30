import discord
from discord.ext import commands
from core.Cog import Cog

class _voicemaster(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:volumehigh:1188203004646666320>'
        label = "Voicemaster"
        description = "Command Of Voicemaster"
        return emoji, label, description

    @commands.group()
    async def __Voicemaster__(self, ctx: commands.Context):
        """
        All the Voicemaster related commands.

        `voicemaster setup`, `voicemaster reset`, `voicemaster button`, 
        `voicemaster vc <channel>`, `voicemaster interface <channel>`
        `voicemaster status`, `voicemaster sync <categoryid>`

        """
        pass

