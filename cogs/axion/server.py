import discord
from discord.ext import commands
from core.Cog import Cog

class _server(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:sponsor:1222100909769883698>'
        label = "Server"
        description = "Commands of Server"
        return emoji, label, description

    @commands.group()
    async def __Setup__(self, ctx: commands.Context):
        """
        All the Server Setup and Automation related commands.

        `autoresponder`,  `autoresponder config`, `autoresponder create`, 
        `autoresponder edit`, `autoresponder delete`, `react`, 
        `react add`, `react remove`, `react list`, `react reset`, 
        `jail`, `jailsetup channel`, `jailsetup role`, `unjail`, `jailhistory`,
        `role bots`, `role humans`, `set icon`, `set banner`, `set name`,
        `stickymessage setup`, `stickymessage remove`, `channel rename`,
        `stickymessage edit`, `stickymessage toggle`, `channel delete`,
        `stickymessage list`, `stickymessage config` `channel create`,
        `maintenance enable`, `maintenance disable` `embed create`, 
        `embed edit`, `embed list`, `embed delete`


        """
        pass

