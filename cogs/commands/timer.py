import discord
from discord.ext import commands
import asyncio
from utils.Tools import *
from datetime import datetime, timedelta

MAX_TIMER_SECONDS = 86400


def parse_timer_value(value: str) -> int:
    value = value.strip()
    if not value:
        raise ValueError("No time provided")
    if value.isdigit():
        return int(value)
    amount = value[:-1]
    unit = value[-1].lower()
    if not amount.isdigit():
        raise ValueError("Invalid time format")
    amount = int(amount)
    units = {
        's': 1,
        'm': 60,
        'h': 3600,
        'd': 86400
    }
    if unit not in units:
        raise ValueError("Invalid time unit")
    return amount * units[unit]


def format_duration(seconds: int) -> str:
    seconds = max(0, seconds)
    parts = []
    hours = seconds // 3600
    if hours:
        parts.append(f"{hours}h")
    minutes = (seconds % 3600) // 60
    if minutes:
        parts.append(f"{minutes}m")
    secs = seconds % 60
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def create_progress_bar(remaining: int, total: int, size: int = 12) -> str:
    if total <= 0:
        return "▁" * size
    filled = int((total - remaining) / total * size)
    filled = min(max(filled, 0), size)
    return "█" * filled + "▁" * (size - filled)


def build_timer_embed(title: str, remaining: int, total: int, author: discord.abc.Messageable) -> discord.Embed:
    embed = discord.Embed(
        title=f"<:MekoTimer:1575871857880600667> {title}",
        description=(
            f"{create_progress_bar(remaining, total)}\n"
            f"**Time Remaining:** {format_duration(remaining)}"
        ),
        color=0x1A1818,
        timestamp=datetime.utcnow()
    )
    embed.set_footer(text=f"Requested by {author.display_name}")
    return embed


class TimerCancelView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=None)
        self.author_id = author_id
        self.cancelled = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the timer creator can stop this timer.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Stop Timer", style=discord.ButtonStyle.danger, emoji="⏹️")
    async def stop_timer(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.cancelled = True
        button.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()


class Timer(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="timer", aliases=['tstart'], description="Starts a timer")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 30, commands.BucketType.user)
    async def _timer(self, ctx, times, *, title: str = None):
        if title is None:
            title = 'Timer'

        try:
            try:
                time = int(times)
            except:
                convertTimeList = {'s':1, 'm':60, 'h':3600, 'd':86400, 'S':1, 'M':60, 'H':3600, 'D':86400}
                time = int(times[:-1]) * convertTimeList[times[-1]]
            if time > 86400:
                await ctx.send("Timers should not exceed a day in duration.")
                return
            if time <= 0:
                await ctx.send("Timers do not go into negatives.")
                return
            if time >= 3600:
                embed = discord.Embed(
                    title=f'{title}',
                    description=f"**{time//3600}** hours, **{time%3600//60}** minutes, **{time%60}** seconds",
                    color=0x1A1818
                )
                embed.set_footer(text=f'Requested by {ctx.author.name}')
                message = await ctx.send(embed=embed)
                await message.add_reaction('<:MekoTimer:1575871857880600667>')
            elif time >= 60:
                embed = discord.Embed(
                    title=f'{title}',
                    description=f"**{time//60}** minutes, **{time%60}** seconds",
                    color=0x1A1818
                )
                embed.set_footer(text=f'Requested by {ctx.author.name}')
                message = await ctx.send(embed=embed)
                await message.add_reaction('<:MekoTimer:1575871857880600667>')
            elif time < 60:
                embed = discord.Embed(
                    title=f'{title}',
                    description=f'**{time}** seconds',
                    color=0x1A1818
                )
                embed.set_footer(text=f'Requested by {ctx.author.name}')
                message = await ctx.send(embed=embed)
                await message.add_reaction('<:MekoTimer:1575871857880600667>')
            while True:
                try:
                    await asyncio.sleep(6)
                    time -= 6
                    if time >= 3600:
                        embed = discord.Embed(
                            title=f'{title}',
                            description=f"**{time//3600}** hours, **{time%3600//60}** minutes, **{time%60}** seconds",
                            color=0x1A1818
                        )
                        embed.set_footer(text=f'Requested by {ctx.author.name}')
                        await message.edit(embed=embed)
                    elif time >= 60:
                        embed = discord.Embed(
                            title=f'{title}',
                            description=f"**{time//60}** minutes, **{time%60}** seconds",
                            color=0x1A1818
                        )
                        embed.set_footer(text=f'Requested by {ctx.author.name}')
                        await message.edit(embed=embed)
                    elif time < 60:
                        embed = discord.Embed(
                            title=f'{title}',
                            description=f"**{time}** seconds",
                            color=0x1A1818
                        )
                        embed.set_footer(text=f'Requested by {ctx.author.name}')
                        await message.edit(embed=embed)
                    if time <= 0:
                        embed = discord.Embed(
                            title=f'{title}',
                            description='Time is up!',
                            color=0x1A1818
                        )
                        content= ctx.author.mention
                        await message.edit(content=content, embed=embed)
                        m = await ctx.channel.get_message(message.id)
                        list_thingy = []
                        output_list_thingy = []
                        reactants = await m.reactions[0].users().flatten()
                        reactants.pop(reactants.index(self.client.user))
                        for user in reactants:
                            list_thingy.append(user.id)
                            x = '<@!' + str(user.id) + '>' 
                            output_list_thingy.append(x)
                        if output_list_thingy != []:
                            final = ', '.join(map(str, output_list_thingy))
                            return await ctx.send(f'The timer for **{title}** has ended!\n{final}')
                        else:
                            return await ctx.send(f'The timer for **{title}** has ended!')
                except:
                    break
        except ValueError:
            await ctx.send(f"Invalid time input.", delete_after=5)

"""
@Author: Aarav
    + Discord: user_aarav
    + Community: AxioN 
    + for any queries reach out Community or DM me.
"""