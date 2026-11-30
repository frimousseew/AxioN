import discord
from discord.ext import commands
from core.Cog import Cog

class _voice(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:filter:1188187546321158184>'
        label = "Voice"
        description = "Command Of Voice"
        return emoji, label, description

    @commands.group()
    async def __Voice__(self, ctx: commands.Context):
        """
        All the Voice Moderation and Channel Management related commands.

        `voice mute`, `voice unmute`, `voice deafen`, 
        `voice undeafen`, `voice kick`, `voice move`, 
        `voice pull`, `voice lock`, `voice unlock`, 
        `voice private`, `voice unprivate`, `vcrole add`
        `vcrole remove`, `vcrole config`
        """
        pass

