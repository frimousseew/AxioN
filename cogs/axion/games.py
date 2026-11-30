import discord
from discord.ext import commands
from core.Cog import Cog

class _games(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:profile:1224281268934414427>'
        label = "Games"
        description = "Commands of Games"
        return emoji, label, description

    @commands.group()
    async def __Games__(self, ctx: commands.Context):
        """
        All the Game and Puzzle related commands.

        `chess`, `battleship`, `connect-four`, `tic-tac-toe`, 
        `rps`, `blackjack`, `slots`, `wordle`, `2048`, 
        `memory-game`, `number-slider`, `lights-out`, 
        `country-guesser`

        """
        pass

