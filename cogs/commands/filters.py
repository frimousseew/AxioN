import discord
from discord.ext import commands
from typing import Union
import wavelink
from utils.Tools import *

FILTER_OPTIONS = [
    discord.SelectOption(label="Vaporwave", description="Apply vaporwave effect", value="vaporwave"),
    discord.SelectOption(label="Nightcore", description="Apply nightcore effect", value="nightcore"),
    discord.SelectOption(label="Vibrato", description="Apply vibrato effect", value="vibrato"),
    discord.SelectOption(label="Tremolo", description="Apply tremolo effect", value="tremolo"),
    discord.SelectOption(label="Bassboost", description="Apply bass boost effect", value="bassboost"),
    discord.SelectOption(label="Karaoke", description="Apply karaoke effect", value="karaoke"),
    discord.SelectOption(label="Rotation", description="Apply rotation effect", value="rotation"),
    discord.SelectOption(label="Distortion", description="Apply distortion effect", value="distortion"),
    discord.SelectOption(label="Channelmix", description="Apply channel mix effect", value="channelmix"),
]

class FilterCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.active_filters = {}

    async def apply_filter(self, ctx: commands.Context, filter_name: str):
        player: Union[wavelink.Player, None] = ctx.voice_client
        if not player or not player.playing:
            await ctx.send("I'm not playing anything.")
            return

        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send("You need to be in the same voice channel as me.")
            return

        filters = wavelink.Filters()

        if filter_name == "nightcore":
            filters.timescale.set(pitch=1.2, speed=1.2, rate=1)
        elif filter_name == "bassboost":
            filters.equalizer.set(bands=[{"band": 0, "gain": 0.5}, {"band": 1, "gain": 0.5}, {"band": 2, "gain": 0.5}])
        elif filter_name == "vaporwave":
            filters.timescale.set(rate=0.85, pitch=0.85)
        elif filter_name == "karaoke":
            filters.karaoke.set(level=1.0, mono_level=1.0, filter_band=220.0, filter_width=100.0)
        elif filter_name == "tremolo":
            filters.tremolo.set(depth=0.5, frequency=14.0)
        elif filter_name == "vibrato":
            filters.vibrato.set(depth=0.5, frequency=14.0)
        elif filter_name == "rotation":
            filters.rotation.set(rotation_hz=5.0)
        elif filter_name == "distortion":
            filters.distortion.set(
                sin_offset=0.0,
                sin_scale=1.0,
                cos_offset=0.0,
                cos_scale=1.0,
                tan_offset=0.0,
                tan_scale=1.0,
                offset=0.0,
                scale=1.0
            )
        elif filter_name == "channelmix":
            filters.channel_mix.set(left_to_left=0.5, left_to_right=0.5, right_to_left=0.5, right_to_right=0.5)

        await player.set_filters(filters)
        self.active_filters[ctx.guild.id] = filter_name
        await ctx.send(embed=discord.Embed(description=f"Filter set to **{filter_name}**.", color=discord.Color.green()))

    @commands.hybrid_group(invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def filter(self, ctx: commands.Context):
        await ctx.send("Use `filter enable` to enable a filter or `filter disable` to disable the current filter.")

    class FilterSelect(discord.ui.Select):
        def __init__(self, cog, ctx):
            options = [
                discord.SelectOption(label=opt.label, description=opt.description, value=opt.value)
                for opt in FILTER_OPTIONS
            ]
            options.append(discord.SelectOption(label="Disable Filter", description="Remove the current audio filter", value="disable"))
            super().__init__(placeholder="Choose a filter...", min_values=1, max_values=1, options=options)
            self.cog = cog
            self.ctx = ctx

        async def callback(self, interaction: discord.Interaction):
            await interaction.response.defer(ephemeral=True)
            selected_filter = self.values[0].lower()
            if selected_filter == "disable":
                await self.cog.disable(self.ctx)
            else:
                await self.cog.apply_filter(self.ctx, selected_filter)
            self.view.stop()

    class FilterCancelButton(discord.ui.Button):
        def __init__(self):
            super().__init__(label="Cancel", style=discord.ButtonStyle.red, custom_id="filter_cancel")

        async def callback(self, interaction: discord.Interaction):
            await interaction.message.delete()
            self.view.stop()

    class FilterView(discord.ui.View):
        def __init__(self, cog, ctx):
            super().__init__(timeout=None)
            self.add_item(FilterSelect(cog, ctx))
            self.add_item(FilterCancelButton())

    async def _send_filter_view(self, ctx: commands.Context):
        player: Union[wavelink.Player, None] = ctx.voice_client
        if not player or not player.playing:
            await ctx.send("I'm not connected to a voice channel.")
            return

        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send("You need to be in the same voice channel as me.")
            return

        view = FilterView(self, ctx)
        current_filter = self.active_filters.get(ctx.guild.id, "None")
        embed = discord.Embed(title="Enable Filter", description="Choose a filter to apply:", color=discord.Color.blue())
        embed.add_field(name="Current Filter", value=current_filter, inline=False)
        await ctx.send(embed=embed, view=view)

    @filter.command(help="Enable a filter.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def enable(self, ctx: commands.Context):
        await self._send_filter_view(ctx)

    @filter.command(help="Disable the current filter.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def disable(self, ctx: commands.Context):
        player: Union[wavelink.Player, None] = ctx.voice_client
        if not player or not player.playing:
            await ctx.send("I'm not connected to a voice channel.")
            return

        if ctx.author.voice is None or ctx.author.voice.channel != player.channel:
            await ctx.send("You need to be in the same voice channel as me.")
            return

        filters = wavelink.Filters()
        await player.set_filters(filters)
        self.active_filters.pop(ctx.guild.id, None)
        await ctx.send(embed=discord.Embed(description="Filter disabled.", color=discord.Color.red()))


