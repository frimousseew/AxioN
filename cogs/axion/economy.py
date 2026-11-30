import discord
from discord.ext import commands
from core.Cog import Cog

class _economy(Cog):
    def __init__(self, bot):
        self.bot = bot

    def help_custom(self):
        # Premium quality labels for the Select Menu
        emoji = '<:Voters:1202910625269948497>'
        label = "Economy"
        description = "Economy related commands"
        return emoji, label, description

    @commands.group()
    async def __Economy__(self, ctx: commands.Context):
        """
        All the Economy related commands.

        `balance`, `zgive`, `level`, `zprofile`, `invest portfolio`, `zgive`, `beg`, `trade`, `bank extend <amount>`
        `daily`, `crime`, `mines`, `slots`, `blackjack`, `invest buy <GOLD/DISC/ZNOX/TECH/CRPT> <amount>`, 
        `invest buy <GOLD/DISC/ZNOX/TECH/CRPT> <amount>`, `bj`, `roulette`, `crash`, `highlow`, `towers`
        `rob`, `bank deposit`, `bank withdraw`, `zleaderboard server`, `zleaderboard global`, `pump`, `moles`
        `lottery buy`, `lottery draw`, `ecogive`, `ecorevoke`, `horse`, `casino`, `shop`, `buy <number>`,
        `animaltrade <member <animal_index> <payment>`, `jobs`, `jobs apply <job>`, `job status`, `job work`
        `tickers`, `inventory`, `coinflip`, `level`, `challenge_dice`, `challenge_cf`, `challenge_rps`, `quest`
        `spin`, `challenge_chess`, `challenge_ttt`, `challenge_battleship`, `challenge_cf`, `casino`, `rps`, `dice`
        `plinko <higl/medium/low>`, `wheel`, `scratch <amount>`, `snakeeyes <amount>`, `keno <amount> <num1> <num2>..` 
        `war <amount>`, `heist`, `tax`, `taxwithdraw`, `bounty`, `pay`, `leaderboard`, `economy`, `weekly`, `bank intrest`
        `top xp`, `numberguess`, `trivia`, `jackpot`, `flip`, `blackmarket`, `fishy`, `fish`, `hunt`, `dig`, `bet`, `sell`
        """
        pass
