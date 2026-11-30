import discord
from discord.ext import commands
from core.Cog import Cog

class _inviteTracker(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:premium:1225681906851512380>'
        label = "Tracker"
        description = "Commands of Tracker"
        return emoji, label, description

    @commands.group()
    async def __Tracker__(self, ctx: commands.Context):
        """
        All the Tracking related commands.

        `invites`, `inviteleaderboard`, `addinvites`, `invitelogging`
        `removeinvites`, `fakeinvites`, `setfakeinvites`, `resetfakeinvites`
        `setinvites`, `resetmyinvites`, `messages`, `addmessages`, `removemessages`, 
        `lb m`, `lb daily`, `lb monthly`, `lb yearly`, `lb voice`, `lb vdaily`, 
        `lb vmonthly`, `voicestats`, `blacklistchannel`, `unblacklistchannel`,
        `blacklistedchannels`, `clearmsg`, `resetmymessages`, `voicestats`

        """
        pass

