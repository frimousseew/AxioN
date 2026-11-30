import discord
from discord.ext import commands
from core.Cog import Cog

class _owner(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:Owners:1199282508269879346>'
        label = "Owner"
        description = "Commands for Bot Owners"
        return emoji, label, description

    @commands.group()
    async def __Owner__(self, ctx: commands.Context):
        """
        All the Bot Owner Commands.
        
        `staff_add`, `staff_remove`, `staff_list`, `slist`, `mutuals`, `getinvite`, 
        `a.reload`, `sync`, `owners`, `dm`, `change nickname`, `ownerban`, `ownerunban`, 
        `globalunban`, `guildban`, `guildunban`, `leaveguild`, `guildinfo`, `servertour`, 
        `bdg add`, `bdg remove`, `forcepurgebots`, `forcepurgeuser`, `badges`, `bdg list`
        `global ban`, `global kick`, `global timeout`, `global nick`, `global clearnick`, 
        `global freezenick`, `global unfreezenick`, `freezenick`, `unfreezenick`,
        `blacklist user add`, `blacklist user remove`, `blacklist user show`,
        `blacklist guild add`, `blacklist guild remove`, `blacklsist guild show`
        `backupdatabase`
        """
        pass

