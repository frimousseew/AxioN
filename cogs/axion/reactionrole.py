import discord
from discord.ext import commands
from core.Cog import Cog

class _reactionn(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:Homies:1199282532852699198>'
        label = "ReactionRole"
        description = "Commands of ReactionRole"
        return emoji, label, description

    @commands.group()
    async def __Reactionrole__(self, ctx: commands.Context):
        """
        All the Reaction Role management related commands.

        `reactionrole add`, `reactionrole remove`, `reactionrole list`, `reactionrole reset`

        """
        pass

