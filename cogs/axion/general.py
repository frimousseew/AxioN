import discord
from discord.ext import commands
from core.Cog import Cog

class _general(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:Partners:1199282537357381762>'
        label = "General"
        description = "Commands of General"
        return emoji, label, description

    @commands.group()
    async def __General__(self, ctx: commands.Context):
        """
        All the General and Social related commands.

        `status`, `afk`, `poll`, `snipe`, `avatar`, `banner`, 
        `servericon`, `membercount`, `urban`, `users`, `list boosters`, 
        `list inrole`, `list emojis`, `list bots`, `list admins`, 
        `list invoice`, `list mods`, `list roles`, `list createpos`, 
        `list early`, `list activedeveloper`, `hack`, `token`, 
        `wizz`, `hash`, `rickroll`, `encode hex`, `encode ascii85`, 
        `decode base32`, `decode base64`, `decode rot13`, `decode hex`, 
        `decode base85`, `decode ascii85`, `password`, `encode base32`, 
        `encode base64`, `encode rot13`, `base85`, `np enable`, `np disable`
        `np status`, `np redeem`, `serverbanner`

        """
        pass

