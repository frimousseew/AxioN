import discord
import psutil
import platform
import time
import os
import datetime
import aiosqlite
import importlib.metadata

# To get a package version now, use this clean syntax:
version = importlib.metadata.version('discord.py')
import asyncio
from discord.ext import commands
from discord import ui
from utils.Tools import *


class StatsView(ui.LayoutView):
    def __init__(
        self,
        bot: commands.Bot,
        start_time: float,
        total_songs: int,
        codebase_stats: tuple,
        current_page: str = "system",
        author: discord.User | None = None,
    ):
        super().__init__(timeout=60)

        self.bot = bot
        self.start_time = start_time
        self.total_songs = total_songs
        self.codebase = codebase_stats
        self.current_page = current_page
        self.author = author
        self.message: discord.Message | None = None

        container = ui.Container()

        if current_page == "system":
            self._build_system(container)
        elif current_page == "general":
            self._build_general(container)
        elif current_page == "team":
            self._build_team(container)

        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        container.add_item(self._build_buttons())

        self.add_item(container)

    # ─────────────────────────── BUTTONS ─────────────────────────── #

    def _build_buttons(self) -> ui.ActionRow:
        def style(page: str):
            return discord.ButtonStyle.blurple if self.current_page == page else discord.ButtonStyle.gray

        system_btn = ui.Button(label="System", style=style("system"))
        general_btn = ui.Button(label="General", style=style("general"))
        team_btn = ui.Button(label="Team Info", style=style("team"))
        partner_btn = ui.Button(label="Partner Servers", style=discord.ButtonStyle.gray)

        system_btn.callback = lambda i: self._switch(i, "system")
        general_btn.callback = lambda i: self._switch(i, "general")
        team_btn.callback = lambda i: self._switch(i, "team")
        partner_btn.callback = self._partners

        return ui.ActionRow(system_btn, general_btn, team_btn, partner_btn)

    async def _switch(self, interaction: discord.Interaction, page: str):
        view = StatsView(
            self.bot,
            self.start_time,
            self.total_songs,
            self.codebase,
            page,
            self.author,
        )
        await interaction.response.edit_message(view=view)
        view.message = interaction.message

    async def _partners(self, interaction: discord.Interaction):
        await interaction.response.send_message("Partners coming soon.", ephemeral=True)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.author and interaction.user.id != self.author.id:
            await interaction.response.send_message(
                "<:hedwig_wrong:1575869075660214303> This menu is not for you.",
                ephemeral=True,
            )
            return False
        return True

    # ─────────────────────────── HEADER ─────────────────────────── #

    def _header(self, title: str, subtitle: str) -> ui.Section:
        return ui.Section(
            ui.TextDisplay(f"# {title}\n-# {subtitle}"),
            accessory=ui.Thumbnail(
                media=discord.UnfurledMediaItem(url=self.bot.user.display_avatar.url)
            ),
        )

    def _footer(self, c: ui.Container):
        if self.author:
            c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
            c.add_item(ui.TextDisplay(
                f"-#  Requested by {self.author.display_name} "
                f"• {datetime.datetime.now().strftime('%I:%M %p')} "
            ))

    # ─────────────────────────── SYSTEM PAGE ─────────────────────────── #

    def _build_system(self, c: ui.Container):
        cpu_usage = psutil.cpu_percent()
        mem = psutil.virtual_memory()
        uptime_seconds = int(time.time() - self.start_time)
        days = uptime_seconds // 86400
        hours = (uptime_seconds // 3600) % 24
        minutes = (uptime_seconds // 60) % 60

        c.add_item(self._header(
            f"{self.bot.user.name} — System",
            "Live hardware & performance metrics"
        ))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.large))

        c.add_item(ui.TextDisplay(
            f"### <:ExoticOS:1575872927671517214> Hardware\n"
            f"```ini\n"
            f"[CPU Cores]   {psutil.cpu_count(logical=False)}P / {psutil.cpu_count(logical=True)}L\n"
            f"[Frequency]   {psutil.cpu_freq().current:.2f} MHz\n"
            f"[CPU Usage]   {cpu_usage}%\n"
            f"[Arch]        {platform.machine()}\n"
            f"[Processor]   AMD EPYC\n"
            f"```"
        ))

        c.add_item(ui.TextDisplay(
            f"### <:ExoticRam:1575917360131473530> Memory & Storage\n"
            f"```ini\n"
            f"[Total RAM]   {mem.total / (1024**3):.2f} GB\n"
            f"[Available]   {mem.available / (1024**3):.2f} GB\n"
            f"[RAM Usage]   {mem.percent}%\n"
            f"[Disk Usage]  {psutil.disk_usage('/').percent}%\n"
            f"[Process ID]  {os.getpid()}\n"
            f"```"
        ))

        c.add_item(ui.TextDisplay(
            f"### <:icon_status:1575868859343183952> Network & Uptime\n"
            f"```ini\n"
            f"[Ping]        {round(self.bot.latency * 1000)}ms\n"
            f"[Shards]      {self.bot.shard_count or 1}\n"
            f"[Uptime]      {days}d {hours}h {minutes}m\n"
            f"[OS]          {platform.system()} {platform.release()[:10]}\n"
            f"[Python]      {platform.python_version()}\n"
            f"```"
        ))

        self._footer(c)

    # ─────────────────────────── GENERAL PAGE ─────────────────────────── #

    def _build_general(self, c: ui.Container):
        c.add_item(self._header(
            f"{self.bot.user.name} — General",
            "Bot details, features & infrastructure"
        ))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.large))

        c.add_item(ui.TextDisplay(
            f"### <:1145botv2:1575878242504548478> Bot Core\n"
            f"```yaml\n"
            f"Name:          {self.bot.user.name}\n"
            f"ID:            {self.bot.user.id}\n"
            f"Created:       August 6, 2025\n"
            f"Verified:      Yes\n"
            f"Status:        Online 24/7\n"
            f"```"
        ))

        c.add_item(ui.TextDisplay(
            f"### <:CodeXFolder:1575917864769163435> Codebase\n"
            f"```yaml\n"
            f"Python Files:  {self.codebase[0]}\n"
            f"Total Lines:   {self.codebase[1]:,}\n"
            f"Total Words:   {self.codebase[2]:,}\n"
            f"Framework:     discord.py {discord.__version__}\n"
            f"Prefix Cmds:   961\n"
            f"Slash Cmds:    {len(self.bot.tree.get_commands())}\n"
            f"Loaded Cogs:   {len(self.bot.cogs)}\n"
            f"Songs Played:  {self.total_songs}\n"
            f"```"
        ))

        c.add_item(ui.TextDisplay(
            f"### <:NexusStarboard:1575877630350336000> Features\n"
            f"```yaml\n"
            f"Moderation:    Enabled\n"
            f"Music System:  Active\n"
            f"Auto-Mod:      Advanced\n"
            f"Logging:       Complete\n"
            f"Security:      Unbypassable\n"
            f"Hosting:       Dedicated NVMe\n"
            f"```"
        ))

        self._footer(c)

    # ─────────────────────────── TEAM PAGE ─────────────────────────── #

    def _build_team(self, c: ui.Container):
        c.add_item(self._header(
            f"{self.bot.user.name} — Team",
            "The people behind the bot"
        ))
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.large))

        c.add_item(ui.TextDisplay(
            f"### <:MekoOwner:1575881536572629092> Owners\n"
            f"> **1.** [ken](https://discord.com/users/1465650123320066182) — `byownwill`"
        ))

        self._footer(c)


# ─────────────────────────── COG ─────────────────────────── #

class Stats(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.start_time = time.time()
        self.db_path = "db/stats.db"

    def gather_code_stats(self):
        files, lines, words = 0, 0, 0
        for root, _, filenames in os.walk('.'):
            if any(x in root for x in [".git", "__pycache__", ".venv"]):
                continue
            for f in filenames:
                if f.endswith('.py'):
                    files += 1
                    try:
                        with open(os.path.join(root, f), 'r', encoding='utf-8') as file:
                            content = file.readlines()
                            lines += len(content)
                            words += sum(len(line.split()) for line in content)
                    except Exception:
                        continue
        return files, lines, words

    async def get_total_songs(self) -> int:
        try:
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "CREATE TABLE IF NOT EXISTS stats (key TEXT PRIMARY KEY, value INTEGER DEFAULT 0)"
                )
                await db.commit()
                async with db.execute(
                    "SELECT value FROM stats WHERE key = 'total_songs_played'"
                ) as cursor:
                    row = await cursor.fetchone()
                    return row[0] if row else 0
        except Exception:
            return 0

    @commands.hybrid_command(name="stats", aliases=["botinfo", "bi"])
    @blacklist_check()
    @ignore_check()
    async def stats(self, ctx):
        loading_embed = discord.Embed(
            description="<a:MekoLoading:1575872448988192768> **Gathering system and database statistics...**",
            color=0x2b2d31
        )
        msg = await ctx.reply(embed=loading_embed)

        try:
            codebase = await asyncio.get_event_loop().run_in_executor(
                None, self.gather_code_stats
            )
            total_songs = await self.get_total_songs()

            view = StatsView(
                self.bot,
                self.start_time,
                total_songs,
                codebase,
                author=ctx.author
            )
            await msg.edit(embed=None, view=view)
            view.message = msg

        except Exception as exc:
            await msg.edit(embed=discord.Embed(
                description=f"<:crossx:1531646651163217920> **Error:** `{exc}`",
                color=0xff4545
            ))


async def setup(bot):
    await bot.add_cog(Stats(bot))