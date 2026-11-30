import discord
from discord.ext import commands
from core.Cog import Cog

class _metrics(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:autoplay:1188188713428209777>'
        label = "Metrics"
        description = "Commands of Metrics"
        return emoji, label, description

    @commands.group()
    async def __Metrics__(self, ctx: commands.Context):
        """
        All the Metrics and Requirement related commands.


      `vanityroles setup`, `vanityroles show`, `vanityroles reset`, 
      `vanityroles edit`, `vanityroles add`, `vanityroles channel`,
      `customize`, `customizeavatar`, `customizebanner`, `customizebio`, 
      `customizereset`, `tagrole test`, `tagrole setup`, `tagrole config`, 
      `tagrole disable`, `tagrole channel`, `backup create`, `backup list`,
      `backup delete`, `backup info`, `backup transfer`, `backup preview`, 
      `backup export`, `backup import`, `backup verify`, `backup stats`,
      `backup load`, `level`, `level stats`, `level rank`, `level lb`,
      `level channel`, `level edit`, `level rewards add`, `level rewards list`,
      `level setxp`, `level add`, `level revoke`, `level blacklist add`,
      `level blacklist remove`, `level blacklist list`, `level config`,
      `level test`, `level rewards reset`, `level rewards remove`,
      `level reset`, `level boost`, `level boost reset`, `ai activate`,
      `ai deactivate`, `ai config`, `ai fact`, `ai code`, `ai ask`

        """
        pass

