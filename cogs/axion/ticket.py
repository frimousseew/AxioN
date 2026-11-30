import discord
from discord.ext import commands
from core.Cog import Cog

class _ticket(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:leave:1188193876817752164>'
        label = "Ticket"
        description = "Commands of Ticket"
        return emoji, label, description

    @commands.group()
    async def __Ticket__(self, ctx: commands.Context):
        """
        All the Ticket and Support related commands.

        `ticket setup <dropdown/button> (channel)`, `ticket close`, `ticket claim`, 
        `ticket lock`, `ticket unlock`, `ticket transcript`, `ticket logging`, 
        `ticket support add`, `ticket support list`, `ticket support remove`,
        `ticket support reset`, `ticket maxtickets <number> <category>`, `ticket rename`
        `ticket list`, `ticket config`

        """
        pass

