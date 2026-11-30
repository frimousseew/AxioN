import discord
from discord.ext import commands
from core.Cog import Cog

class _boost(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        # Premium quality labels for the Select Menu
        emoji = '<:love:1222100917206388766>'
        label = "Booster"
        description = "Advanced Booster"
        return emoji, label, description

    @commands.group()
    async def __Boost__(self, ctx: commands.Context):
        """
        All the Booster related commands.

        `boost channel add`, `boost channel remove`, `boost message`, 
        `boost image`, `boost thumbnail`, `boost autodel`, `boost embed`, 
        `boost ping`, `boost test`, `boost config`, `boost reset`, `boost setup`

        """
        pass

