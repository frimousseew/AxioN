import discord
from discord.ext import commands
from core.Cog import Cog

class _music(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:music:1127607386799083592>'
        label = "Music"
        description = "Commands of Music"
        return emoji, label, description

    @commands.group()
    async def __Music__(self, ctx: commands.Context):
        """
        All the Music and Playback related commands.

        `play`, `playnext`, `stop`, `pause`, `resume`, `skip`, `search`
        `previous`, `seek`, `skipto`, `rewind`, `volume`, `loop`, `replay`,  `seek`
        `queue`, `nowplaying`, `shuffle`, `clearqueue`, `remove`, `join`, `disconnect`
        `247 enable`, `247 disable`, `247 status`, `filters`, `music channel set`,
        `music channel reset`, `music channel show`

        """
        pass

