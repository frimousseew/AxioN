import discord
from discord.ext import commands
from core.Cog import Cog

class _fun(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        """Attributes for the Select Menu Dropdown"""
        emoji = '<:roles:1389892180402765844>'
        label = "Fun"
        description = "Commands of Fun"
        return emoji, label, description

    @commands.group()
    async def __Fun__(self, ctx: commands.Context):
        """
        All the Fun and Entertainment related commands.

        `/imagine`, `chat`, `translate`, `gif`, `weather`, `iplookup`, `rpsl`, 
        `8ball`, `truth`, `dare`, `ship`, `bhai`, `mydog`, `cute`, `tod`, `explode`, 
        `intelligence`, `howgay`, `lesbian`, `chutiya`, `horny`, `ship`, `drool`, 
        `tharki`, `counting`, `counting enable`, `counting disable`, `dih`, `cool`, 
        `counting channel`, `counting stats`, `counting config continue`, `math`, `confused`, 
        `counting config reset`, `github`, `urban`, `define`, `poll`, `suggest`, `rps`, 
        `kiss`, `slap`, `spank`, `punch`, `cuddle`, `poke`, `feed`, `stare`, `nod`, `sleep`, 
        `pat`, `blush`, `yeet`, `handhold`, `wave`, `peck`, `bite`, `shoot`, `smug`, `dange`, 
        `yawn`, `nom`, `tickle`, `highfive`, `wink`, `simp`, `hug`, `cry`, `dance`, `laugh`, 
        `lick`, `angry`, `pout`, `bored`, `clap`, `cringe`, `facepalm`, `jump`, `kill`, `nervous`, 
        `panic`, `party`, `run`, `sad`, `scream`, `smile`, `smirk`, `tease`, `tired`, `triggered`, 
        `vomit`, `whistle`, `worship`, `zzz`, `boop`, `bonk`, `brofist`, `cheer`, `comfort`,
        `axinator start`, `axinator stop`, `axinator` 
        

        """
        pass

