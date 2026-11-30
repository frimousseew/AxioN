import random
import discord
from discord.ext import commands, tasks
import datetime
from discord.ui import Button, View, LayoutView, Container, Section, TextDisplay, Separator, Thumbnail, Select, select
import wavelink
from wavelink.enums import TrackSource
from utils import Paginator, DescriptionEmbedPaginator
from .filters import FILTER_OPTIONS
from core import Cog, axion, Context
from PIL import Image, ImageDraw, ImageFont, ImageOps
import io
import aiohttp
from typing import cast
import asyncio
from utils.Tools import *
import sqlite3
import base64
import re

track_histories = {}

TOPGG_API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfdCI6IjgxNTQ3MDg0ODk3ODgyMTEyMCIsImlkIjoiODA1ODEzNDg3NzIxODAzNzc2IiwiaWF0IjoxNzc2NTE1NDY0fQ.fm-V2S117wqVx0p5KHbU-2BbPbenNE4b2_guSX97ujQ"
TOPGG_BOT_ID = "1576153981326069783"

SPOTIFY_TRACK_REGEX    = r"https?://open\.spotify\.com/track/([a-zA-Z0-9]+)"
SPOTIFY_PLAYLIST_REGEX = r"https?://open\.spotify\.com/playlist/([a-zA-Z0-9]+)"
SPOTIFY_ALBUM_REGEX    = r"https?://open\.spotify\.com/album/([a-zA-Z0-9]+)"

PLACEHOLDER = "https://cdn.discordapp.com/embed/avatars/0.png"
BOT_AVATAR_URL = "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"

PLATFORM_ICONS = {
    "ytsearch": "<a:YOUTUBE:1575872238786187328>",
    "jssearch": "<:91744_jiosaavn:1478715822078820494>",
    "scsearch": "<:SoundCloud:1479698799462187110>",
}

PLATFORM_NAMES = {
    "ytsearch": "YouTube",
    "jssearch": "JioSaavn",
    "scsearch": "SoundCloud",
}


# ─────────────────────────── HELPER ─────────────────────────── #

def _cv2(
    content: str,
    footer: str = "-#  AxioN Development ",
    thumbnail_url: str = None
) -> LayoutView:
    section = Section(
        TextDisplay(content),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumbnail_url or PLACEHOLDER),
            description="Thumbnail"
        )
    )
    container = Container(section, Separator(), TextDisplay(footer))
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view


def _idle_music_channel_view(bot_avatar_url: str = None) -> LayoutView:
    section = Section(
        TextDisplay(
            "**Music Channel**\n\n"
            "> Type a song name in this channel to play music automatically.\n"
            "> This message will update to the player card when a track starts."
        ),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=bot_avatar_url or BOT_AVATAR_URL),
            description="Bot Avatar",
        ),
    )
    container = Container(
        section,
        Separator(),
        TextDisplay("-#  AxioN Development "),
    )
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view


def _build_queue_view(queue) -> LayoutView:
    tracks = list(queue)
    total  = len(tracks)

    if total == 0:
        text  = "###  Queue\n\n> The queue is empty."
        thumb = PLACEHOLDER
    else:
        shown = tracks[:10]
        lines = []
        for i, t in enumerate(shown, start=1):
            sec = t.length // 1000
            dur = f"{sec // 60}:{sec % 60:02d}"
            lines.append(f"> **`{i}.`** [{t.title}]({t.uri}) • `{dur}`")
        more = ""
        if total > 10:
            more = f"\n> *...and **{total - 10}** more*"
        text = (
            f"###  Upcoming Queue\n"
            f"-# **{total}** track{'s' if total != 1 else ''} in queue\n\n"
            + "\n".join(lines)
            + more
        )
        thumb = tracks[0].artwork or PLACEHOLDER

    section   = Section(
        TextDisplay(text),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumb),
            description="Queue"
        )
    )
    container = Container(section, Separator(), TextDisplay("-#  AxioN Development "))
    view      = LayoutView(timeout=None)
    view.add_item(container)
    return view


# ─────────────────────────── SPOTIFY API ─────────────────────────── #

class SpotifyAPI:
    BASE_URL = "https://api.spotify.com/v1"

    def __init__(self, client_id, client_secret):
        self.client_id     = client_id
        self.client_secret = client_secret
        self.token         = None

    async def get_token(self):
        auth_url   = "https://accounts.spotify.com/api/token"
        auth_value = base64.b64encode(
            f"{self.client_id}:{self.client_secret}".encode("utf-8")
        ).decode("utf-8")
        headers = {"Authorization": f"Basic {auth_value}"}
        data    = {"grant_type": "client_credentials"}
        async with aiohttp.ClientSession() as session:
            async with session.post(auth_url, headers=headers, data=data) as response:
                text = await response.text()
                if response.status != 200:
                    raise Exception(f"Failed to fetch token: {response.status}, response: {text}")
                self.token = (await response.json()).get("access_token")

    async def get(self, endpoint, params=None):
        retries = 2
        for attempt in range(retries):
            if not self.token or attempt > 0:
                await self.get_token()
            url     = f"{self.BASE_URL}/{endpoint}"
            headers = {"Authorization": f"Bearer {self.token}"}
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, params=params) as response:
                    if response.status == 401 and attempt < retries - 1:
                        continue
                    elif response.status != 200:
                        raise Exception(f"Failed to fetch data from Spotify: {response.status}")
                    return await response.json()
        raise Exception("Exceeded max retries to fetch Spotify data")

    async def get_track(self, track_id):
        return await self.get(f"tracks/{track_id}")

    async def get_playlist(self, playlist_id):
        return await self.get(f"playlists/{playlist_id}")


spotify_api = SpotifyAPI(
    client_id="ac2b614ca5ce46a18dfd1d3475fd6fd9",
    client_secret="df7bec95ae88438e8286db597bac8621"
)


# ─────────────────────────── SEARCH PAGINATED VIEW ─────────────────────────── #

class SearchPaginatedView(discord.ui.LayoutView):
    PER_PAGE = 5

    def __init__(self, ctx, results: list, source: str, query: str, page: int = 0):
        super().__init__(timeout=120)
        self.ctx         = ctx
        self.results     = results
        self.source      = source
        self.query       = query
        self.page        = page
        self.total_pages = max(1, (len(results) + self.PER_PAGE - 1) // self.PER_PAGE)
        self._build()

    def _build(self):
        self.clear_items()

        start       = self.page * self.PER_PAGE
        end         = min(start + self.PER_PAGE, len(self.results))
        page_tracks = self.results[start:end]

        source_name = PLATFORM_NAMES.get(self.source, "Unknown")
        source_icon = PLATFORM_ICONS.get(self.source, "🎵")

        tracks_text = ""
        for i, track in enumerate(page_tracks, start=1):
            raw_sec  = track.length // 1000
            duration = f"{raw_sec // 60}:{raw_sec % 60:02d}"
            global_index = start + i
            tracks_text += (
                f"> **`{global_index}.`** [{track.title}]({track.uri})\n"
                f"> <:user:1479698940277293329> `{track.author}` "
                f"• <:MekoTimer:1575871857880600667> `{duration}` "
                f"• {source_icon} {source_name}\n\n"
            )

        number_buttons = []
        for i in range(len(page_tracks)):
            btn = discord.ui.Button(
                label=str(start + i + 1),
                style=discord.ButtonStyle.primary,
                custom_id=f"sr_track_{start + i}",
            )
            btn.callback = self._make_track_callback(start + i)
            number_buttons.append(btn)

        prev_btn = discord.ui.Button(
            label="◀ Previous",
            style=discord.ButtonStyle.secondary,
            custom_id="sr_prev",
            disabled=(self.page == 0),
        )
        prev_btn.callback = self._prev_page

        next_btn = discord.ui.Button(
            label="Next ▶",
            style=discord.ButtonStyle.secondary,
            custom_id="sr_next",
            disabled=(self.page >= self.total_pages - 1),
        )
        next_btn.callback = self._next_page

        cancel_btn = discord.ui.Button(
            label="✕ Cancel",
            style=discord.ButtonStyle.danger,
            custom_id="sr_cancel",
        )
        cancel_btn.callback = self._cancel

        container = Container(
            Section(
                TextDisplay(
                    f"### <:MekoSearch:1475508333812383849> Search Results\n"
                    f"-# {source_icon} {source_name}  •  Query: `{self.query}`\n\n"
                    f"{tracks_text}"
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=PLACEHOLDER),
                    description="Search Results",
                ),
            ),
            Separator(),
            discord.ui.ActionRow(*number_buttons),
            discord.ui.ActionRow(prev_btn, next_btn, cancel_btn),
            TextDisplay(
                f"-# Page **{self.page + 1}** of **{self.total_pages}**  •  "
                f"{len(self.results)} results found  •  "
                f"AxioN Development"
            ),
        )

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for btn in child.children:
                    cid = btn.custom_id
                    if cid.startswith("sr_track_"):
                        idx = int(cid.split("_")[-1])
                        btn.callback = self._make_track_callback(idx)
                    elif cid == "sr_prev":
                        btn.callback = self._prev_page
                    elif cid == "sr_next":
                        btn.callback = self._next_page
                    elif cid == "sr_cancel":
                        btn.callback = self._cancel

        self.add_item(container)

    async def _auth_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.ctx.author:
            await interaction.response.send_message(
                view=_cv2(
                    "### <:crossout:1575858163004088370> Unauthorized\n\n"
                    "> Only the command author can interact with this search."
                ),
                ephemeral=True,
            )
            return False
        return True

    def _make_track_callback(self, index: int):
        async def callback(interaction: discord.Interaction):
            if not await self._auth_check(interaction):
                return

            await interaction.response.defer()
            track = self.results[index]

            if not self.ctx.voice_client:
                if not self.ctx.author.voice:
                    return await interaction.followup.send(
                        view=_cv2(
                            "### <a:WARN:1575859117623353424> Not in Voice Channel\n\n"
                            "> You need to be in a voice channel to play music."
                        ),
                        ephemeral=True,
                    )
                vc = await self.ctx.author.voice.channel.connect(cls=wavelink.Player)
                # ── Quality: set volume to 100 on fresh connect ──
                await vc.set_volume(100)
            else:
                vc = self.ctx.voice_client

            vc.ctx = self.ctx

            if not vc.playing:
                await vc.play(track)
                await self.ctx.cog.display_player_embed(vc, track, self.ctx)
            else:
                await vc.queue.put_wait(track)
                await interaction.followup.send(
                    view=_cv2(
                        f"### <:yes:1127619660519575612> Added to Queue\n\n"
                        f"> [{track.title}]({track.uri}) — #{len(vc.queue)}",
                        thumbnail_url=track.artwork or None,
                    )
                )

            try:
                await interaction.message.delete()
            except Exception:
                pass

        return callback

    async def _prev_page(self, interaction: discord.Interaction):
        if not await self._auth_check(interaction):
            return
        self.page = max(0, self.page - 1)
        self._build()
        await interaction.response.edit_message(view=self)

    async def _next_page(self, interaction: discord.Interaction):
        if not await self._auth_check(interaction):
            return
        self.page = min(self.total_pages - 1, self.page + 1)
        self._build()
        await interaction.response.edit_message(view=self)

    async def _cancel(self, interaction: discord.Interaction):
        if not await self._auth_check(interaction):
            return
        try:
            await interaction.message.delete()
        except Exception:
            await interaction.response.defer()

    async def on_timeout(self):
        pass


# ─────────────────────────── PLATFORM SELECT VIEW ─────────────────────────── #

class PlatformSelectView(discord.ui.LayoutView):
    def __init__(self, ctx, query: str):
        super().__init__(timeout=60)
        self.ctx   = ctx
        self.query = query
        self._build()

    def _build(self):
        self.clear_items()

        yt_btn = discord.ui.Button(label="🔴  YouTube",    style=discord.ButtonStyle.danger,  custom_id="ps_yt")
        js_btn = discord.ui.Button(label="🟢  JioSaavn",   style=discord.ButtonStyle.success, custom_id="ps_js")
        sc_btn = discord.ui.Button(label="🟣  SoundCloud", style=discord.ButtonStyle.primary, custom_id="ps_sc")

        container = Container(
            Section(
                TextDisplay(
                    f"### <:MekoSearch:1475508333812383849> Choose a Platform\n"
                    f"-# Searching for: `{self.query}`\n\n"
                    f"> Select a music platform below.\n"
                    f"> Results will appear instantly after your selection."
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=PLACEHOLDER),
                    description="Platform Select",
                ),
            ),
            Separator(),
            discord.ui.ActionRow(yt_btn, js_btn, sc_btn),
            TextDisplay("-#  AxioN Development "),
        )

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for btn in child.children:
                    if btn.custom_id == "ps_yt":
                        btn.callback = self._make_platform_callback("ytsearch")
                    elif btn.custom_id == "ps_js":
                        btn.callback = self._make_platform_callback("jssearch")
                    elif btn.custom_id == "ps_sc":
                        btn.callback = self._make_platform_callback("scsearch")

        self.add_item(container)

    def _make_platform_callback(self, source: str):
        async def callback(interaction: discord.Interaction):
            if interaction.user != self.ctx.author:
                return await interaction.response.send_message(
                    view=_cv2(
                        "### <:crossout:1575858163004088370> Unauthorized\n\n"
                        "> Only the command author can select a platform."
                    ),
                    ephemeral=True,
                )
            await interaction.response.defer()
            await self._perform_search(interaction, source)
        return callback

    async def _perform_search(self, interaction: discord.Interaction, source: str):
        results = await wavelink.Playable.search(self.query, source=source)

        if not results:
            return await interaction.followup.send(
                view=_cv2(
                    "### <:crossout:1575858163004088370> No Results\n\n"
                    f"> No results found for `{self.query}` on {PLATFORM_NAMES.get(source, 'Unknown')}."
                )
            )

        results = list(results[:20])

        paginated_view = SearchPaginatedView(
            ctx=self.ctx,
            results=results,
            source=source,
            query=self.query,
            page=0,
        )

        try:
            await interaction.message.delete()
        except Exception:
            pass

        await self.ctx.send(view=paginated_view)


# ─────────────────────────── MUSIC PLAYER LAYOUT VIEW ─────────────────────────── #

class MusicPlayerLayoutView(discord.ui.LayoutView):
    def __init__(self, player, ctx, track, autoplay=False):
        super().__init__(timeout=None)
        self.player   = player
        self.ctx      = ctx
        self.track    = track
        self.autoplay = autoplay
        self._build(track)

    def _fmt_dur(self, ms: int) -> str:
        s = ms // 1000
        return f"{s // 60}:{s % 60:02d}"

    def _build(self, track):
        self.clear_items()

        dur = self._fmt_dur(track.length)

        uri = track.uri or ""
        if   "spotify"    in uri: src = "Spotify"
        elif "youtube"    in uri: src = "YouTube"
        elif "soundcloud" in uri: src = "SoundCloud"
        elif "jiosaavn"   in uri: src = "JioSaavn"
        else:                      src = str(track.source) if hasattr(track, "source") else "Unknown"

        footer = f"-#  Requested by {self.ctx.author.display_name}"
        if self.autoplay:
            footer += " • Autoplay Mode"
        footer += "  AxioN Development "

        autoplay_btn = discord.ui.Button(label="Autoplay",     style=discord.ButtonStyle.secondary, custom_id="np_autoplay")
        prev_btn     = discord.ui.Button(label="Previous",     style=discord.ButtonStyle.secondary, custom_id="np_prev")
        pause_btn    = discord.ui.Button(label="Pause/Resume", style=discord.ButtonStyle.success,   custom_id="np_pause")
        skip_btn     = discord.ui.Button(label="Skip",         style=discord.ButtonStyle.secondary, custom_id="np_skip")
        stop_btn     = discord.ui.Button(label="Stop",         style=discord.ButtonStyle.danger,    custom_id="np_stop")

        loop_btn    = discord.ui.Button(label="Loop",    style=discord.ButtonStyle.secondary, custom_id="np_loop")
        shuffle_btn = discord.ui.Button(label="Shuffle", style=discord.ButtonStyle.secondary, custom_id="np_shuffle")
        rewind_btn  = discord.ui.Button(label="Rewind",  style=discord.ButtonStyle.secondary, custom_id="np_rewind")
        fwd_btn     = discord.ui.Button(label="Forward", style=discord.ButtonStyle.secondary, custom_id="np_fwd")
        replay_btn  = discord.ui.Button(label="Replay",  style=discord.ButtonStyle.secondary, custom_id="np_replay")

        filter_select = discord.ui.Select(
            placeholder="Choose a filter...",
            custom_id="np_filter",
            min_values=1,
            max_values=1,
            options=FILTER_OPTIONS + [
                discord.SelectOption(label="Disable Filter", description="Remove the current audio filter", value="disable")
            ],
        )

        container = Container(
            Section(
                TextDisplay(
                    f"### <a:music:1575879191629529158> Now Playing\n"
                    f"-# {src}\n\n"
                    f"> <a:Delhi__music:1575872099019399260> **[{track.title}]({track.uri})**\n"
                    f"> <:Meko_Role:1575871766985969747> **Artist:** {track.author}\n"
                    f"> <:MekoTimer:1575871857880600667> **Duration:** `{dur}`\n"
                    f"> <:link:1575871980199092244> **Source:** [{src}]({track.uri})"
                ),
                accessory=Thumbnail(
                    media=discord.UnfurledMediaItem(url=track.artwork or PLACEHOLDER),
                    description="Track Artwork",
                ),
            ),
            Separator(),
            discord.ui.ActionRow(autoplay_btn, prev_btn, pause_btn, skip_btn, stop_btn),
            discord.ui.ActionRow(loop_btn, shuffle_btn, rewind_btn, fwd_btn, replay_btn),
            discord.ui.ActionRow(filter_select),
            TextDisplay(footer),
        )

        for child in container.children:
            if isinstance(child, discord.ui.ActionRow):
                for item in child.children:
                    cid = getattr(item, "custom_id", None)
                    if   cid == "np_autoplay": item.callback = self._autoplay
                    elif cid == "np_prev":     item.callback = self._previous
                    elif cid == "np_pause":    item.callback = self._pause
                    elif cid == "np_skip":     item.callback = self._skip
                    elif cid == "np_stop":     item.callback = self._stop
                    elif cid == "np_loop":     item.callback = self._loop
                    elif cid == "np_shuffle":  item.callback = self._shuffle
                    elif cid == "np_rewind":   item.callback = self._rewind
                    elif cid == "np_fwd":      item.callback = self._forward
                    elif cid == "np_replay":   item.callback = self._replay
                    elif cid == "np_filter":   item.callback = self._filter

        self.add_item(container)

    async def _check(self, interaction: discord.Interaction) -> bool:
        vc = self.ctx.voice_client
        if not vc or not self.player.playing:
            await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> I'm not currently playing anything."),
                ephemeral=True
            )
            return False
        if interaction.user not in vc.channel.members:
            await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> Wrong Channel\n\n> Only members in the same voice channel can control the player."),
                ephemeral=True
            )
            return False
        return True

    async def _autoplay(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        self.player.autoplay = (
            wavelink.AutoPlayMode.enabled if self.player.autoplay != wavelink.AutoPlayMode.enabled
            else wavelink.AutoPlayMode.disabled
        )
        status = "enabled" if self.player.autoplay == wavelink.AutoPlayMode.enabled else "disabled"
        await interaction.response.send_message(
            view=_cv2(f"### <:autoplay:1575948088433184829> Autoplay {status.capitalize()}\n\n> Autoplay **{status}** by {interaction.user.mention}."),
            ephemeral=True
        )

    async def _previous(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        guild_id = interaction.guild.id
        if guild_id in track_histories and len(track_histories[guild_id]) > 1:
            track_histories[guild_id].pop()
            previous_track = track_histories[guild_id][-1]
            if self.player.playing:
                await self.player.stop()
            await self.ctx.voice_client.queue.put_wait(previous_track)
            await interaction.response.send_message(
                view=_cv2(f"### ⏮ Previous Track\n\n> Playing: **{previous_track.title}**"),
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> No Previous Track\n\n> No previous track available."),
                ephemeral=True
            )

    async def _pause(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        if self.player.paused:
            await self.player.pause(False)
            try:
                await self.player.channel.edit(status=f"<a:music_2:1474407052892700806> Playing {self.player.current.title}")
            except Exception:
                pass
            await interaction.response.send_message(
                view=_cv2(f"### <:play:1188349488184701018> Resumed\n\n> Resumed by {interaction.user.mention}."),
                ephemeral=True
            )
        elif self.player.playing:
            await self.player.pause(True)
            try:
                await self.player.channel.edit(status=f"Paused: {self.player.current.title}")
            except Exception:
                pass
            await interaction.response.send_message(
                view=_cv2(f"### <:icons_pause:1479699756442849471> Paused\n\n> Paused by {interaction.user.mention}."),
                ephemeral=True
            )

    async def _skip(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        if self.player.autoplay == wavelink.AutoPlayMode.enabled:
            await self.player.stop()
            return await interaction.response.send_message(
                view=_cv2(f"### ⏭ Skipped\n\n> Skipped by {interaction.user.mention}."),
                ephemeral=True
            )
        if self.player.playing and not self.player.queue.is_empty:
            await self.player.stop()
            await interaction.response.send_message(
                view=_cv2(f"### ⏭ Skipped\n\n> Skipped by {interaction.user.mention}."),
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> Cannot Skip\n\n> No song in queue to skip."),
                ephemeral=True
            )

    async def _stop(self, interaction: discord.Interaction):
        if not await self._check(interaction): return

        cog    = self.ctx.cog or interaction.client.get_cog("Music")
        is_247 = cog.is_247_enabled(interaction.guild.id) if cog else False

        try:
            self.player.queue.clear()
        except Exception:
            pass

        try:
            await self.player.stop()
        except Exception:
            pass

        if is_247:
            if cog:
                await cog.delete_queue_embed(interaction.guild.id)
                await cog.reset_music_channel_embed(interaction.guild.id)
            try:
                await self.player.channel.edit(status=None)
            except Exception:
                pass
            await interaction.response.send_message(
                view=_cv2(
                    f"### <:pause:1188185761955188737> Music Stopped\n\n"
                    f"> Music stopped by {interaction.user.mention}.\n"
                    f"> Bot remains connected (24/7 mode enabled)."
                ),
                ephemeral=True
            )
        else:
            try:
                await self.player.channel.edit(status=None)
            except Exception:
                pass
            try:
                await self.player.disconnect()
            except Exception:
                pass
            if cog:
                await cog.delete_queue_embed(interaction.guild.id)
                await cog.reset_music_channel_embed(interaction.guild.id)
            await interaction.response.send_message(
                view=_cv2(f"### <:pause:1188185761955188737> Stopped\n\n> Stopped and disconnected by {interaction.user.mention}."),
                ephemeral=True
            )

    async def _loop(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        self.player.queue.mode = (
            wavelink.QueueMode.loop if self.player.queue.mode != wavelink.QueueMode.loop
            else wavelink.QueueMode.normal
        )
        status = "enabled" if self.player.queue.mode == wavelink.QueueMode.loop else "disabled"
        await interaction.response.send_message(
            view=_cv2(f"### <:loop:1463340638140629034> Loop {status.capitalize()}\n\n> Loop **{status}** by {interaction.user.mention}."),
            ephemeral=True
        )

    async def _shuffle(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        if self.player.queue:
            random.shuffle(self.player.queue)
            await interaction.response.send_message(
                view=_cv2(f"### <:shuffle:1462107108072751174> Shuffled\n\n> Queue shuffled by {interaction.user.mention}."),
                ephemeral=True
            )
            cog = self.ctx.cog or interaction.client.get_cog("Music")
            if cog:
                await cog.update_queue_embed(interaction.guild.id, self.player)
        else:
            await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> Empty Queue\n\n> Queue is empty."),
                ephemeral=True
            )

    async def _rewind(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        await self.player.seek(max(self.player.position - 10000, 0))
        await interaction.response.send_message(
            view=_cv2("### <:rewind:1479698936284582111> Rewind\n\n> Rewinded 10 seconds."),
            ephemeral=True
        )

    async def _forward(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        await self.player.seek(min(self.player.position + 10000, self.player.current.length))
        await interaction.response.send_message(
            view=_cv2("### <:image:1462328242517184532> Forwarded\n\n> Forwarded 10 seconds."),
            ephemeral=True
        )

    async def _replay(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        await self.player.seek(0)
        await interaction.response.send_message(
            view=_cv2("### 🔄 Replaying\n\n> Replaying the current track from the beginning."),
            ephemeral=True
        )

    async def _filter(self, interaction: discord.Interaction):
        if not await self._check(interaction): return
        selected_filter = interaction.data["values"][0]
        filters = wavelink.Filters()

        if selected_filter == "disable":
            await self.player.set_filters(filters)
            return await interaction.response.send_message(
                view=_cv2("### <:crossout:1575858163004088370> Filter Disabled\n\n> Audio filters have been removed."),
                ephemeral=True
            )

        if   selected_filter == "nightcore":   filters.timescale.set(pitch=1.2, speed=1.2, rate=1)
        elif selected_filter == "bassboost":   filters.equalizer.set(bands=[{"band": 0, "gain": 0.5}, {"band": 1, "gain": 0.5}, {"band": 2, "gain": 0.5}])
        elif selected_filter == "vaporwave":   filters.timescale.set(rate=0.85, pitch=0.85)
        elif selected_filter == "karaoke":     filters.karaoke.set(level=1.0, mono_level=1.0, filter_band=220.0, filter_width=100.0)
        elif selected_filter == "tremolo":     filters.tremolo.set(depth=0.5, frequency=14.0)
        elif selected_filter == "vibrato":     filters.vibrato.set(depth=0.5, frequency=14.0)
        elif selected_filter == "rotation":    filters.rotation.set(rotation_hz=5.0)
        elif selected_filter == "distortion":  filters.distortion.set(sin_offset=0.0, sin_scale=1.0, cos_offset=0.0, cos_scale=1.0, tan_offset=0.0, tan_scale=1.0, offset=0.0, scale=1.0)
        elif selected_filter == "channelmix":  filters.channel_mix.set(left_to_left=0.5, left_to_right=0.5, right_to_left=0.5, right_to_right=0.5)

        await self.player.set_filters(filters)
        await interaction.response.send_message(
            view=_cv2(f"### <:Lovebite_Tick:1575858735887159316> Filter Applied\n\n> Applied **{selected_filter}** filter."),
            ephemeral=True
        )


# ─────────────────────────── MUSIC COG ─────────────────────────── #

class Music(commands.Cog):
    def __init__(self, client: axion):
        self.client = client
        self.client.loop.create_task(self.connect_nodes())
        self.client.loop.create_task(self.monitor_inactivity())
        self.db_path = "db/247.db"
        self.init_247_database()
        self.check_247_channels.start()
        self.inactivity_timeout  = 120
        self.player_inactivity   = {}
        self.queue_embed_messages: dict = {}
        self._embed_locks: dict         = {}

    def _bot_avatar(self) -> str:
        return BOT_AVATAR_URL

    def _get_embed_lock(self, guild_id: int) -> asyncio.Lock:
        lock = self._embed_locks.get(guild_id)
        if lock is None:
            lock = asyncio.Lock()
            self._embed_locks[guild_id] = lock
        return lock

    # ─────────────────────────── 24/7 DATABASE ─────────────────────────── #

    def init_247_database(self):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS twentyfourseven (
                    guild_id   INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    enabled    INTEGER DEFAULT 1
                )
            ''')
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS music_channels (
                    guild_id          INTEGER PRIMARY KEY,
                    channel_id        INTEGER NOT NULL,
                    prompt_message_id INTEGER
                )
            ''')
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error initializing 24/7 database: {e}")

    def get_247_channel(self, guild_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('SELECT channel_id, enabled FROM twentyfourseven WHERE guild_id = ?', (guild_id,))
            result = cursor.fetchone()
            conn.close()
            return result
        except:
            return None

    def set_247_channel(self, guild_id: int, channel_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO twentyfourseven (guild_id, channel_id, enabled)
                VALUES (?, ?, 1)
            ''', (guild_id, channel_id))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error setting 24/7 channel: {e}")

    def remove_247_channel(self, guild_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM twentyfourseven WHERE guild_id = ?', (guild_id,))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error removing 24/7 channel: {e}")

    def get_music_channel(self, guild_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('SELECT channel_id, prompt_message_id FROM music_channels WHERE guild_id = ?', (guild_id,))
            result = cursor.fetchone()
            conn.close()
            return result
        except Exception:
            return None

    def set_music_channel(self, guild_id: int, channel_id: int, prompt_message_id: int = None):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO music_channels (guild_id, channel_id, prompt_message_id)
                VALUES (?, ?, ?)
            ''', (guild_id, channel_id, prompt_message_id))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error setting music channel: {e}")

    def update_music_channel_message(self, guild_id: int, prompt_message_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE music_channels SET prompt_message_id = ? WHERE guild_id = ?
            ''', (prompt_message_id, guild_id))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error updating music channel message: {e}")

    def remove_music_channel(self, guild_id: int):
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM music_channels WHERE guild_id = ?', (guild_id,))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error removing music channel: {e}")

    def is_247_enabled(self, guild_id: int) -> bool:
        result = self.get_247_channel(guild_id)
        return result is not None and result[1] == 1

    async def check_user_voted(self, user_id: int) -> bool:
        url     = f"https://top.gg/api/bots/{TOPGG_BOT_ID}/check"
        headers = {"Authorization": TOPGG_API_KEY}
        params  = {"userId": str(user_id)}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get("voted", 0) == 1
                    return False
        except Exception as e:
            print(f"Error checking vote status: {e}")
            return False

    @tasks.loop(minutes=5)
    async def check_247_channels(self):
        await self.client.wait_until_ready()
        try:
            conn   = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('SELECT guild_id, channel_id FROM twentyfourseven WHERE enabled = 1')
            channels = cursor.fetchall()
            conn.close()
            for guild_id, channel_id in channels:
                guild   = self.client.get_guild(guild_id)
                if not guild: continue
                channel = guild.get_channel(channel_id)
                if not channel or not isinstance(channel, discord.VoiceChannel): continue
                voice_client = guild.voice_client
                if voice_client and voice_client.channel.id == channel_id: continue
                try:
                    if voice_client:
                        await voice_client.disconnect(force=True)
                    player = await channel.connect(cls=wavelink.Player)
                    # ── Quality: restore volume on 24/7 reconnect ──
                    await player.set_volume(100)
                except Exception as e:
                    print(f"[24/7] Error reconnecting: {e}")
        except Exception as e:
            print(f"[24/7] Error in check loop: {e}")

    # ─────────────────────────── INACTIVITY ─────────────────────────── #

    async def monitor_inactivity(self):
        await self.client.wait_until_ready()
        while True:
            for guild in self.client.guilds:
                if self.is_247_enabled(guild.id): continue
                await self.check_inactivity(guild.id)
            await asyncio.sleep(60)

    async def check_inactivity(self, guild_id):
        guild = self.client.get_guild(guild_id)
        if not guild or self.is_247_enabled(guild_id): return
        player = None
        for vc in self.client.voice_clients:
            if isinstance(vc, wavelink.Player) and vc.guild.id == guild.id:
                player = vc
                break
        if player and player.playing and len(player.channel.members) == 1:
            await self.inactivity_timer(guild)

    async def inactivity_timer(self, guild):
        if self.is_247_enabled(guild.id): return
        await asyncio.sleep(self.inactivity_timeout)
        if len(guild.voice_channels[0].members) == 1:
            player = None
            for vc in self.client.voice_clients:
                if isinstance(vc, wavelink.Player) and vc.guild.id == guild.id:
                    player = vc
                    break
            if player:
                await player.disconnect(force=True)
                await self.delete_queue_embed(guild.id)
                await self.reset_music_channel_embed(guild.id)
                # ── CHANGED: small auto-deleting inactivity message ──
                try:
                    msg = await player.ctx.channel.send(view=_cv2(
                        "### <:MekoTimer:1575871857880600667> Inactive Timeout\n\n"
                        "> Disconnected due to inactivity (idle for 2+ minutes)."
                    ))
                    await asyncio.sleep(5)
                    await msg.delete()
                except Exception:
                    pass

    async def connect_nodes(self) -> None:
        nodes = [wavelink.Node(uri="http://lavalink.jirayu.net:13592", password="youshallnotpass")]
        await wavelink.Pool.connect(nodes=nodes, client=self.client, cache_capacity=None)

    # ─────────────────────────── MUSIC CHANNEL HELPERS ─────────────────────────── #

    def _is_music_channel_ctx(self, ctx) -> bool:
        config = self.get_music_channel(ctx.guild.id)
        if not config: return False
        return ctx.channel.id == config[0]

    async def update_music_channel_embed_by_guild(self, guild_id: int, player, track, ctx=None, autoplay=False):
        config = self.get_music_channel(guild_id)
        if not config: return

        channel_id, prompt_message_id = config
        channel = self.client.get_channel(channel_id)
        if not channel or not isinstance(channel, discord.TextChannel): return

        use_ctx = ctx
        if use_ctx is None and hasattr(player, "ctx") and player.ctx:
            use_ctx = player.ctx
        if use_ctx is None: return

        view = MusicPlayerLayoutView(player, use_ctx, track, autoplay=autoplay)

        async with self._get_embed_lock(guild_id):
            config = self.get_music_channel(guild_id)
            if not config: return
            _, prompt_message_id = config

            if prompt_message_id:
                try:
                    prompt_message = await channel.fetch_message(prompt_message_id)
                    await prompt_message.edit(view=view)
                    return
                except discord.NotFound:
                    pass
                except Exception as e:
                    print(f"Error editing music channel embed: {e}")
                    return

            try:
                new_message = await channel.send(view=view)
                self.update_music_channel_message(guild_id, new_message.id)
            except Exception as e:
                print(f"Error sending music channel embed: {e}")

    async def update_music_channel_embed(self, ctx, player, track, autoplay=False):
        await self.update_music_channel_embed_by_guild(ctx.guild.id, player, track, ctx=ctx, autoplay=autoplay)

    async def reset_music_channel_embed(self, guild_id: int):
        config = self.get_music_channel(guild_id)
        if not config: return

        channel_id, prompt_message_id = config
        channel = self.client.get_channel(channel_id)
        if not channel or not isinstance(channel, discord.TextChannel): return

        idle_view = _idle_music_channel_view(bot_avatar_url=self._bot_avatar())

        async with self._get_embed_lock(guild_id):
            config = self.get_music_channel(guild_id)
            if not config: return
            _, prompt_message_id = config

            if prompt_message_id:
                try:
                    prompt_message = await channel.fetch_message(prompt_message_id)
                    await prompt_message.edit(view=idle_view)
                    return
                except discord.NotFound:
                    pass
                except Exception as e:
                    print(f"Error resetting music channel embed: {e}")
                    return

            try:
                new_message = await channel.send(view=idle_view)
                self.update_music_channel_message(guild_id, new_message.id)
            except Exception as e:
                print(f"Error sending idle music channel embed: {e}")

    async def update_queue_embed(self, guild_id: int, player):
        config = self.get_music_channel(guild_id)
        if not config: return

        channel_id, _ = config
        channel = self.client.get_channel(channel_id)
        if not channel or not isinstance(channel, discord.TextChannel): return

        if not player or not player.queue or player.queue.is_empty:
            await self.delete_queue_embed(guild_id)
            return

        view            = _build_queue_view(player.queue)
        existing_msg_id = self.queue_embed_messages.get(guild_id)

        if existing_msg_id:
            try:
                msg = await channel.fetch_message(existing_msg_id)
                await msg.edit(view=view)
                return
            except discord.NotFound:
                self.queue_embed_messages.pop(guild_id, None)
            except Exception as e:
                print(f"Error editing queue embed: {e}")
                return

        try:
            new_msg = await channel.send(view=view)
            self.queue_embed_messages[guild_id] = new_msg.id
        except Exception as e:
            print(f"Error sending queue embed: {e}")

    async def delete_queue_embed(self, guild_id: int):
        msg_id = self.queue_embed_messages.pop(guild_id, None)
        if not msg_id: return
        config  = self.get_music_channel(guild_id)
        if not config: return
        channel = self.client.get_channel(config[0])
        if not channel: return
        try:
            msg = await channel.fetch_message(msg_id)
            await msg.delete()
        except Exception:
            pass

    # ─────────────────────────── PLAYER EMBED (normal play command) ─────────────────────────── #

    async def display_player_embed(self, player, track, ctx, autoplay=False):
        view = MusicPlayerLayoutView(player, ctx, track, autoplay=autoplay)
        await ctx.send(view=view)

    # ─────────────────────────── TRACK END ─────────────────────────── #

    async def on_track_end(self, payload: wavelink.TrackEndEventPayload):
        player   = payload.player
        guild_id = player.guild.id

        if player.queue.is_empty:
            if player.queue.mode == wavelink.QueueMode.loop:
                await player.play(payload.track)
            elif player.autoplay == wavelink.AutoPlayMode.enabled:
                await asyncio.sleep(5)
                if player.current:
                    pass
            else:
                if not self.is_247_enabled(guild_id):
                    await player.disconnect()
                    await self.delete_queue_embed(guild_id)
                    await self.reset_music_channel_embed(guild_id)
                    # ── CHANGED: small auto-deleting "Queue Ended" message ──
                    try:
                        msg = await player.ctx.channel.send(view=_cv2(
                            "### <:pause:1188185761955188737> Queue Ended\n\n"
                            "> All tracks have been played. Leaving the voice channel."
                        ))
                        await asyncio.sleep(5)
                        await msg.delete()
                    except Exception:
                        pass
                else:
                    await self.delete_queue_embed(guild_id)
                    await self.reset_music_channel_embed(guild_id)
        else:
            next_track = await player.queue.get_wait()
            await player.play(next_track)
            await self.update_queue_embed(guild_id, player)

    async def play_source(self, ctx, query):
        if not ctx.author.voice:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Not in Voice Channel\n\n"
                "> You need to be in a voice channel to use this command."
            ))
        is_new = not ctx.voice_client
        vc      = ctx.voice_client or await ctx.author.voice.channel.connect(cls=wavelink.Player)
        # ── Quality: ensure volume is maxed on every new connection ──
        if is_new:
            await vc.set_volume(100)
        vc.ctx  = ctx
        if vc.playing and ctx.voice_client and ctx.voice_client.channel != ctx.author.voice.channel:
            return await ctx.send(view=_cv2(
                f"### <a:WARN:1575859117623353424> Wrong Channel\n\n"
                f"> You must be connected to {ctx.voice_client.channel.mention} to play."
            ))
        vc.autoplay = wavelink.AutoPlayMode.disabled
        tracks      = await wavelink.Playable.search(query)
        if not tracks:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> No Results\n\n> No results found."))
        if isinstance(tracks, wavelink.Playlist):
            await vc.queue.put_wait(tracks.tracks)
            await ctx.send(view=_cv2(
                f"### <:yes:1127619660519575612> Playlist Added\n\n"
                f"> Added **{tracks.name}** with **{len(tracks.tracks)} songs** to the queue."
            ))
            if not vc.playing:
                track = await vc.queue.get_wait()
                await vc.play(track)
                await self.display_player_embed(vc, track, ctx)
        else:
            track = tracks[0]
            await vc.queue.put_wait(track)
            await ctx.send(view=_cv2(
                f"### <:yes:1127619660519575612> Added to Queue\n\n"
                f"> [{track.title}]({track.uri}) added to the queue.",
                thumbnail_url=track.artwork or None
            ))
            if not vc.playing:
                await vc.play(await vc.queue.get_wait())
                await self.display_player_embed(vc, track, ctx)
            if not self.is_247_enabled(ctx.guild.id):
                self.client.loop.create_task(self.check_inactivity(ctx.guild.id))

    async def handle_spotify_link(self, ctx, vc, link, type_):
        try:
            if type_ == "track":
                track_id     = re.search(SPOTIFY_TRACK_REGEX, link).group(1)
                track_info   = await spotify_api.get_track(track_id)
                title        = track_info['name']
                author       = ', '.join(artist['name'] for artist in track_info['artists'])
                search_results = await wavelink.Playable.search(f"{title} by {author}", source=wavelink.enums.TrackSource.YouTube)
                if not search_results:
                    return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Found\n\n> Can't play this track from Spotify."))
                track = search_results[0]
                await vc.queue.put_wait(track)
                await ctx.send(view=_cv2(
                    f"### <:yes:1127619660519575612> Added to Queue\n\n"
                    f"> [{track.title}]({track.uri})",
                    thumbnail_url=track.artwork or None
                ))
                if not vc.playing:
                    await vc.play(track)
                    await self.display_player_embed(vc, track, ctx)

            elif type_ == "playlist":
                lmao          = await ctx.send(view=_cv2("### <a:MekoLoading:1575872448988192768> Processing Playlist\n\n> Adding tracks, this may take a while..."))
                playlist_id   = re.search(SPOTIFY_PLAYLIST_REGEX, link).group(1)
                playlist_info = await spotify_api.get(f"playlists/{playlist_id}")
                tracks        = playlist_info.get("tracks", {}).get("items", [])
                playlist_length = len(tracks)
                if not tracks:
                    return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Empty Playlist\n\n> No tracks found."))
                c = 0
                for track in tracks:
                    title  = track['track']['name']
                    author = ', '.join(artist['name'] for artist in track['track']['artists'])
                    track_results = await wavelink.Playable.search(f"{title} {author}", source=wavelink.enums.TrackSource.YouTube)
                    if track_results:
                        await vc.queue.put_wait(track_results[0])
                        c += 1
                        await ctx.message.add_reaction("<:Lovebite_Tick:1575858735887159316>")
                await ctx.send(view=_cv2(
                    f"### <:yes:1127619660519575612> Playlist Added\n\n"
                    f"> Added **{c}** of **{playlist_length}** tracks from **{playlist_info['name']}**."
                ))
                await lmao.delete()
                if not vc.playing:
                    next_track = await vc.queue.get_wait()
                    await vc.play(next_track)
                    await self.display_player_embed(vc, next_track, ctx)

            elif type_ == "album":
                await ctx.message.add_reaction("⌛")
                album_id   = re.search(SPOTIFY_ALBUM_REGEX, link).group(1)
                album_info = await spotify_api.get(f"albums/{album_id}")
                tracks     = album_info.get("tracks", {}).get("items", [])
                if not tracks:
                    return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Empty Album\n\n> No tracks found."))
                for track in tracks:
                    title  = track['name']
                    author = ', '.join(artist['name'] for artist in track['artists'])
                    track_results = await wavelink.Playable.search(f"{title} {author}", source=wavelink.enums.TrackSource.YouTube)
                    if track_results:
                        await vc.queue.put_wait(track_results[0])
                await ctx.send(view=_cv2(f"### <:yes:1127619660519575612> Album Added\n\n> Added all tracks from **{album_info['name']}**."))
                if not vc.playing:
                    next_track = await vc.queue.get_wait()
                    await vc.play(next_track)
                    await self.display_player_embed(vc, next_track, ctx)
        except Exception as e:
            await ctx.send(view=_cv2(f"### <:crossout:1575858163004088370> Error\n\n> An error occurred: `{e}`"))

    def create_progress_bar(self, completed, total, length=10):
        filled_length = int(length * (completed / total))
        return '█' * filled_length + '░' * (length - filled_length)

    # ─────────────────────────── 24/7 COMMANDS ─────────────────────────── #

    @commands.hybrid_group(name="247", aliases=["24/7", "twentyfourseven"], invoke_without_command=True, help="Manage 24/7 mode.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def twentyfourseven(self, ctx: Context):
        if ctx.invoked_subcommand is None:
            await ctx.send(view=_cv2(
                "### <:online:1575941986991739053> 24/7 Mode Commands\n"
                "-# Keep the bot in a voice channel 24/7\n\n"
                "> **247 enable [channel]** — Enable 24/7 mode\n"
                "> **247 disable** — Disable 24/7 mode\n"
                "> **247 status** — Check 24/7 status"
            ))

    @twentyfourseven.command(name="enable", help="Enable 24/7 mode in a voice channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def enable_247(self, ctx: Context, channel: discord.VoiceChannel = None):
        if channel is None:
            if ctx.author.voice and ctx.author.voice.channel:
                channel = ctx.author.voice.channel
            else:
                return await ctx.send(view=_cv2(
                    "### <a:WARN:1575859117623353424> No Channel\n\n"
                    "> You need to be in a voice channel or specify a channel."
                ))
        permissions = channel.permissions_for(ctx.guild.me)
        if not permissions.connect or not permissions.speak:
            return await ctx.send(view=_cv2(
                f"### <a:WARN:1575859117623353424> Missing Permissions\n\n"
                f"> I don't have permission to connect or speak in {channel.mention}."
            ))
        self.set_247_channel(ctx.guild.id, channel.id)
        try:
            if ctx.voice_client:
                if ctx.voice_client.channel.id != channel.id:
                    await ctx.voice_client.move_to(channel)
                vc = ctx.voice_client
            else:
                vc = await channel.connect(cls=wavelink.Player)
            # ── Quality: set volume after 24/7 enable ──
            await vc.set_volume(100)
        except Exception as e:
            return await ctx.send(view=_cv2(
                f"### <a:WARN:1575859117623353424> Connection Failed\n\n"
                f"> Failed to connect to {channel.mention}: `{str(e)}`"
            ))
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> 24/7 Mode Enabled\n"
            f"-# Enabled by {ctx.author.display_name}\n\n"
            f"> The bot will now stay in {channel.mention} continuously.",
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @twentyfourseven.command(name="disable", help="Disable 24/7 mode.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def disable_247(self, ctx: Context):
        result = self.get_247_channel(ctx.guild.id)
        if not result:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Not Enabled\n\n"
                "> 24/7 mode is not enabled in this server."
            ))
        self.remove_247_channel(ctx.guild.id)
        if ctx.voice_client:
            await ctx.voice_client.disconnect(force=True)
        await ctx.send(view=_cv2(
            f"### <:Lovebite_Tick:1575858735887159316> 24/7 Mode Disabled\n"
            f"-# Disabled by {ctx.author.display_name}\n\n"
            f"> 24/7 mode has been disabled.",
            thumbnail_url=ctx.author.display_avatar.url
        ))

    @twentyfourseven.command(name="status", help="Check 24/7 mode status.")
    @blacklist_check()
    @ignore_check()
    async def status_247(self, ctx: Context):
        result = self.get_247_channel(ctx.guild.id)
        if not result:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Not Active\n\n"
                "> 24/7 mode is not enabled in this server."
            ))
        channel_id, enabled = result
        channel = ctx.guild.get_channel(channel_id)
        if channel:
            status    = "<:Lovebite_Tick:1575858735887159316> Active" if enabled else "<:icons_pause:1479699756442849471> Paused"
            connected = (
                "<:Lovebite_Tick:1575858735887159316> Connected"
                if ctx.voice_client and ctx.voice_client.channel.id == channel_id
                else "<:crossout:1575858163004088370> Disconnected"
            )
            await ctx.send(view=_cv2(
                f"### <:online:1575941986991739053> 24/7 Mode Status\n"
                f"-# Server: {ctx.guild.name}\n\n"
                f"> <:icon_status:1575868859343183952> **Status:** {status}\n"
                f"> <:MekoChannel:1575877763565625475> **Channel:** {channel.mention}\n"
                f"> <:k_connect:1501232239273447564> **Connection:** {connected}"
            ))
        else:
            await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Channel Missing\n\n"
                "> The configured 24/7 channel no longer exists."
            ))

    # ─────────────────────────── MUSIC COMMANDS ─────────────────────────── #

    @commands.hybrid_command(name="play", aliases=['p'], usage="play <query>", help="Plays a song or playlist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def play(self, ctx: commands.Context, *, query: str):
        await self.play_source(ctx, query)

    @commands.hybrid_command(name="search", usage="search <query>", help="Searches music from multiple platforms with paginated results.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def search2(self, ctx: commands.Context, *, query: str):
        if not ctx.author.voice:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Not in Voice Channel\n\n"
                "> You need to be in a voice channel to use this command."
            ))
        await ctx.send(view=PlatformSelectView(ctx, query))

    @commands.hybrid_group(name="music", invoke_without_command=True, help="Manage the music channel and other music settings.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def music(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    @music.group(name="channel", invoke_without_command=True, help="Manage the auto music text channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def music_channel(self, ctx: commands.Context):
        if ctx.invoked_subcommand is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    @music_channel.command(name="set", help="Set a music channel for plain song-name playback.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def music_channel_set(self, ctx: commands.Context, channel: discord.TextChannel):
        if channel.guild.id != ctx.guild.id:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Invalid Channel\n\n"
                "> Please provide a channel from this server."
            ))
        permissions = channel.permissions_for(ctx.guild.me)
        if not permissions.send_messages or not permissions.embed_links:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Missing Permissions\n\n"
                "> I need permission to send messages and embed links in that channel."
            ))

        existing = self.get_music_channel(ctx.guild.id)

        if existing and existing[0] != channel.id and existing[1]:
            old_channel = self.client.get_channel(existing[0])
            if old_channel:
                try:
                    old_msg = await old_channel.fetch_message(existing[1])
                    await old_msg.delete()
                except Exception:
                    pass

        prompt_message = await channel.send(view=_idle_music_channel_view(bot_avatar_url=self._bot_avatar()))
        self.set_music_channel(ctx.guild.id, channel.id, prompt_message.id)

        if existing and existing[0] != channel.id:
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Music Channel Updated\n\n"
                f"> {channel.mention} is now the music channel."
            ))
        else:
            await ctx.send(view=_cv2(
                f"### <:Lovebite_Tick:1575858735887159316> Music Channel Set\n\n"
                f"> {channel.mention} is now the music channel. Users can type song names here to play music automatically."
            ))

    @music_channel.command(name="show", help="Show the currently configured music channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def music_channel_show(self, ctx: commands.Context):
        existing = self.get_music_channel(ctx.guild.id)
        if not existing:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Not Configured\n\n"
                "> No music channel has been set for this server.\n"
                "> Use `music channel set #channel` to configure one."
            ))
        channel_id, prompt_message_id = existing
        channel = ctx.guild.get_channel(channel_id)
        if not channel:
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Channel Missing\n\n"
                "> The configured music channel no longer exists.\n"
                "> Use `music channel set #channel` to set a new one."
            ))
        jump_url = f"https://discord.com/channels/{ctx.guild.id}/{channel_id}"
        if prompt_message_id:
            jump_url = f"https://discord.com/channels/{ctx.guild.id}/{channel_id}/{prompt_message_id}"
        await ctx.send(view=_cv2(
            f"### <:MekoChannel:1575877763565625475> Music Channel\n"
            f"-# Server: {ctx.guild.name}\n\n"
            f"> <:MekoChannel:1575877763565625475> **Channel:** {channel.mention}\n"
            f"> <:link:1575871980199092244> **Jump:** [Click here]({jump_url})\n"
            f"> <:Lovebite_Tick:1575858735887159316> **Status:** Active",
            thumbnail_url=ctx.guild.icon.url if ctx.guild.icon else None
        ))

    @music_channel.command(name="remove", aliases=["reset"], help="Remove or reset the configured music channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    async def music_channel_remove(self, ctx: commands.Context, channel: discord.TextChannel = None):
        existing = self.get_music_channel(ctx.guild.id)
        if not existing:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Not Configured\n\n"
                "> No music channel is currently configured for this server."
            ))
        configured_id, prompt_message_id = existing
        if channel and channel.id != configured_id:
            return await ctx.send(view=_cv2(
                "### <:crossout:1575858163004088370> Wrong Channel\n\n"
                "> That channel is not the configured music channel."
            ))
        configured_channel = ctx.guild.get_channel(configured_id)
        if configured_channel and prompt_message_id:
            try:
                prompt_msg = await configured_channel.fetch_message(prompt_message_id)
                await prompt_msg.delete()
            except Exception:
                pass
        await self.delete_queue_embed(ctx.guild.id)
        self.remove_music_channel(ctx.guild.id)
        await ctx.send(view=_cv2(
            "### <:Lovebite_Tick:1575858735887159316> Music Channel Removed\n\n"
            "> The music channel has been reset."
        ))

    @commands.hybrid_command(name="nowplaying", aliases=["nop"], usage="nowplaying", help="Shows the current playing song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def nowplaying(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel as me."))
        track        = vc.current
        position     = vc.position / 1000
        length       = track.length / 1000
        progress_bar = self.create_progress_bar(position, length, length=10)
        position_str = f"{int(position // 60)}:{int(position % 60):02}"
        length_str   = f"{int(length // 60)}:{int(length % 60):02}"
        queue_length = len(vc.queue) if vc.queue else 0
        if   "spotify"    in track.uri: source_name = "Spotify"
        elif "youtube"    in track.uri: source_name = "YouTube"
        elif "soundcloud" in track.uri: source_name = "SoundCloud"
        elif "jiosaavn"   in track.uri: source_name = "JioSaavn"
        else:                            source_name = "Unknown"
        await ctx.send(view=_cv2(
            f"### <a:music:1575879191629529158> Now Playing\n"
            f"-# {source_name}\n\n"
            f"> <a:Delhi__music:1575872099019399260> **[{track.title}]({track.uri})**\n"
            f"> <:user:1479698940277293329> **Artist:** {track.author}\n"
            f"> <:MekoTimer:1575871857880600667> **Progress:** `{position_str}` `[{progress_bar}]` `{length_str}`\n"
            f">  **Queue:** `{queue_length}` tracks\n"
            f"> <:link:1575871980199092244> **Source:** [{source_name}]({track.uri})",
            thumbnail_url=track.artwork or None
        ))

    @commands.hybrid_command(name="autoplay", usage="autoplay", help="Toggles autoplay mode.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def autoplay(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        vc.autoplay = (
            wavelink.AutoPlayMode.enabled if vc.autoplay != wavelink.AutoPlayMode.enabled
            else wavelink.AutoPlayMode.disabled
        )
        status = "enabled" if vc.autoplay == wavelink.AutoPlayMode.enabled else "disabled"
        await ctx.send(view=_cv2(f"### <:autoplay:1575948088433184829> Autoplay {status.capitalize()}\n\n> Autoplay **{status}** by {ctx.author.mention}."))

    @commands.hybrid_command(name="loop", usage="loop", help="Toggles loop mode.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def loop(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        vc.queue.mode = wavelink.QueueMode.loop if vc.queue.mode != wavelink.QueueMode.loop else wavelink.QueueMode.normal
        status = "enabled" if vc.queue.mode == wavelink.QueueMode.loop else "disabled"
        await ctx.send(view=_cv2(f"### <:loop:1463340638140629034> Loop {status.capitalize()}\n\n> Loop **{status}** by {ctx.author.mention}."))

    @commands.hybrid_command(name="pause", usage="pause", help="Pauses the current song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def pause(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if vc.playing and not vc.paused:
            await vc.pause(True)
            try:
                await vc.channel.edit(status=f"Paused: {vc.current.title}")
            except Exception:
                pass
            await ctx.send(view=_cv2(f"### <:icons_pause:1479699756442849471> Paused\n\n> Paused by {ctx.author.mention}."))
        else:
            await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Already Paused\n\n> Nothing is playing or already paused."))

    @commands.hybrid_command(name="resume", usage="resume", help="Resumes the paused song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def resume(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if vc.paused:
            await vc.pause(False)
            try:
                await vc.channel.edit(status=f"<a:music_2:1474407052892700806> Playing {vc.current.title}")
            except Exception:
                pass
            await ctx.send(view=_cv2(f"### <:play:1188349488184701018> Resumed\n\n> Resumed by {ctx.author.mention}."))
        else:
            await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Not Paused\n\n> Player is not paused."))

    @commands.hybrid_command(name="skip", usage="skip", help="Skips the current song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def skip(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if vc.autoplay == wavelink.AutoPlayMode.enabled:
            await vc.stop()
            return await ctx.send(view=_cv2(f"### ⏭ Skipped\n\n> Skipped by {ctx.author.mention}."))
        if vc.playing and not vc.queue.is_empty:
            await vc.stop()
            await ctx.send(view=_cv2(f"### ⏭ Skipped\n\n> Skipped by {ctx.author.mention}."))
        else:
            await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Cannot Skip\n\n> No song in queue to skip."))

    @commands.hybrid_command(name="shuffle", usage="shuffle", help="Shuffles the queue.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def shuffle(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if vc.queue:
            random.shuffle(vc.queue)
            await ctx.send(view=_cv2(f"### <:shuffle:1462107108072751174> Shuffled\n\n> Queue shuffled by {ctx.author.mention}."))
            await self.update_queue_embed(ctx.guild.id, vc)
        else:
            await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Empty Queue\n\n> Queue is empty."))

    @commands.hybrid_command(name="stop", usage="stop", help="Stops the current song and clears the queue.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def stop(self, ctx: commands.Context):
        player: wavelink.Player = cast(wavelink.Player, ctx.voice_client)
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if self.is_247_enabled(ctx.guild.id):
            try: vc.queue.clear()
            except Exception: pass
            try: await vc.stop()
            except Exception: pass
            try: await vc.channel.edit(status=None)
            except Exception: pass
            await self.delete_queue_embed(ctx.guild.id)
            await self.reset_music_channel_embed(ctx.guild.id)
            return await ctx.send(view=_cv2(
                f"### <:pause:1188185761955188737> Music Stopped\n\n"
                f"> Music stopped by {ctx.author.mention}.\n"
                f"> Bot remains connected (24/7 mode enabled)."
            ))
        if vc and player:
            try: await vc.channel.edit(status=None)
            except Exception: pass
            vc.queue.clear()
            await vc.disconnect(force=True)
            await self.delete_queue_embed(ctx.guild.id)
            await self.reset_music_channel_embed(ctx.guild.id)
            await ctx.send(view=_cv2(f"### <:pause:1188185761955188737> Stopped\n\n> Stopped and queue cleared by {ctx.author.mention}."))
        else:
            await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Nothing Playing\n\n> Nothing is playing to stop."))

    @commands.hybrid_command(name="volume", aliases=["vol"], usage="volume <level>", help="Sets the volume of the player.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def volume(self, ctx: commands.Context, level: int):
        vc = ctx.voice_client
        if not vc:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Connected\n\n> I'm not connected to a voice channel."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if 1 <= level <= 150:
            await vc.set_volume(level)
            await ctx.send(view=_cv2(f"### 🔊 Volume Set\n\n> Volume set to **{level}%** by {ctx.author.mention}."))
        else:
            await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Invalid Volume\n\n> Volume must be between **1** and **150**."))

    @commands.hybrid_command(name="queue", usage="queue", help="Shows the current queue.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def queue(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.queue or vc.queue.is_empty:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Empty Queue\n\n> The queue is currently empty."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        entries   = [f"{index + 1}. [{track.title} - {track.author}]({track.uri})" for index, track in enumerate(vc.queue)]
        paginator = Paginator(source=DescriptionEmbedPaginator(
            entries=entries,
            title=" Current Queue",
            description="List of upcoming songs.",
            per_page=10,
            color=0x1DB954),
            ctx=ctx)
        await paginator.paginate()

    @commands.hybrid_command(name="clearqueue", usage="clearqueue", help="Clears the queue.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def clearqueue(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.queue or vc.queue.is_empty:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Empty Queue\n\n> No queue to clear."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        vc.queue.clear()
        await self.delete_queue_embed(ctx.guild.id)
        await ctx.send(view=_cv2(f"### <:delete:1462107077370708108> Queue Cleared\n\n> Queue cleared by {ctx.author.mention}."))

    @commands.hybrid_command(name="replay", usage="replay", help="Replays the current song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def replay(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No track is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        await vc.seek(0)
        await ctx.send(view=_cv2(f"### 🔄 Replaying\n\n> Replaying the current track."))

    @commands.hybrid_command(name="join", aliases=["connect"], usage="join", help="Joins the voice channel.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def join(self, ctx: commands.Context):
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect(cls=wavelink.Player)
            # ── Quality: set volume on join ──
            await vc.set_volume(100)
            await ctx.send(view=_cv2(f"### 🔊 Joined\n\n> Joined {ctx.author.voice.channel.mention}."))
        else:
            await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not in Channel\n\n> You need to join a voice channel first."))

    @commands.hybrid_command(name="disconnect", aliases=["dc"], usage="disconnect", help="Disconnects the bot from the voice channel.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def disconnect(self, ctx: commands.Context):
        vc = ctx.voice_client
        if not vc:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Connected\n\n> I'm not connected to any voice channel."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        if self.is_247_enabled(ctx.guild.id):
            return await ctx.send(view=_cv2(
                "### <a:WARN:1575859117623353424> 24/7 Active\n\n"
                "> Cannot disconnect when 24/7 mode is enabled. Use `247 disable` first."
            ))
        await vc.disconnect()
        await self.delete_queue_embed(ctx.guild.id)
        await self.reset_music_channel_embed(ctx.guild.id)
        await ctx.send(view=_cv2(f"###  Disconnected\n\n> Disconnected from the voice channel."))

    @commands.hybrid_command(name="seek", usage="seek <percentage>", help="Seeks to a specific percentage of the song.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def seek(self, ctx: commands.Context, percentage: int):
        if not 1 <= percentage <= 100:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Invalid Percentage\n\n> Please provide a percentage between **1** and **100**."))
        vc = ctx.voice_client
        if not vc or not vc.playing:
            return await ctx.send(view=_cv2("### <:crossout:1575858163004088370> Not Playing\n\n> No song is currently playing."))
        if not ctx.author.voice or ctx.author.voice.channel.id != vc.channel.id:
            return await ctx.send(view=_cv2("### <a:WARN:1575859117623353424> Wrong Channel\n\n> You need to be in the same voice channel."))
        target_position = int(vc.current.length * (percentage / 100))
        await vc.seek(target_position)
        await ctx.send(view=_cv2(f"### <:image:1462328242517184532> Seeked\n\n> Seeked to **{percentage}%** of the current track."))

    # ─────────────────────────── EVENTS ─────────────────────────── #

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not isinstance(message.channel, discord.TextChannel):
            return

        config = self.get_music_channel(message.guild.id)
        if not config or message.channel.id != config[0]:
            return

        try:
            await message.delete()
        except Exception:
            pass

        content = message.content.strip()
        if not content:
            return

        ctx = await self.client.get_context(message)
        if getattr(ctx, 'command', None) is not None:
            return

        if not message.author.voice or not message.author.voice.channel:
            err = await message.channel.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Join Voice First\n\n"
                "> Join a voice channel to play music from this channel."
            ))
            await asyncio.sleep(5)
            try: await err.delete()
            except Exception: pass
            return

        author_channel = message.author.voice.channel
        permissions    = author_channel.permissions_for(message.guild.me)
        if not permissions.connect or not permissions.speak:
            err = await message.channel.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Missing Permissions\n\n"
                "> I need permission to connect and speak in your voice channel."
            ))
            await asyncio.sleep(5)
            try: await err.delete()
            except Exception: pass
            return

        is_new_connection = not message.guild.voice_client
        vc      = message.guild.voice_client or await author_channel.connect(cls=wavelink.Player)
        vc.ctx  = ctx
        # ── Quality: set volume on music channel auto-connect ──
        if is_new_connection:
            await vc.set_volume(100)

        if vc.playing and vc.channel != author_channel:
            err = await message.channel.send(view=_cv2(
                "### <a:WARN:1575859117623353424> Wrong Voice Channel\n\n"
                f"> I am already connected to {vc.channel.mention}. Join that channel first."
            ))
            await asyncio.sleep(5)
            try: await err.delete()
            except Exception: pass
            return

        vc.autoplay = wavelink.AutoPlayMode.disabled
        tracks      = await wavelink.Playable.search(content)
        if not tracks:
            err = await message.channel.send(view=_cv2(
                "### <:crossout:1575858163004088370> No Results\n\n"
                f"> No results were found for `{content}`."
            ))
            await asyncio.sleep(5)
            try: await err.delete()
            except Exception: pass
            return

        if isinstance(tracks, wavelink.Playlist):
            await vc.queue.put_wait(tracks.tracks)
            if not vc.playing:
                track = await vc.queue.get_wait()
                await vc.play(track)
            await self.update_queue_embed(message.guild.id, vc)
        else:
            track = tracks[0]
            if vc.playing:
                await vc.queue.put_wait(track)
                await self.update_queue_embed(message.guild.id, vc)
            else:
                await vc.queue.put_wait(track)
                await vc.play(await vc.queue.get_wait())
                await self.update_queue_embed(message.guild.id, vc)

        if not self.is_247_enabled(message.guild.id) and vc and not vc.playing:
            self.client.loop.create_task(self.check_inactivity(message.guild.id))

    @commands.Cog.listener()
    async def on_wavelink_track_start(self, payload: wavelink.TrackStartEventPayload):
        player   = payload.player
        track    = player.current
        guild_id = player.guild.id

        if player.channel:
            try:
                await player.channel.edit(status=f"<a:music_2:1474407052892700806> Playing {track.title}")
            except Exception:
                pass

        if guild_id not in track_histories:
            track_histories[guild_id] = []
        if not track_histories[guild_id] or track_histories[guild_id][-1] != track:
            track_histories[guild_id].append(track)
            if len(track_histories[guild_id]) > 10:
                track_histories[guild_id].pop(0)

        try:
            config = self.get_music_channel(guild_id)
            if config:
                ctx_channel_id = None
                if hasattr(player, 'ctx') and player.ctx and player.ctx.channel:
                    ctx_channel_id = player.ctx.channel.id
                if ctx_channel_id == config[0] or ctx_channel_id is None:
                    await self.update_music_channel_embed_by_guild(
                        guild_id, player, track,
                        ctx=player.ctx if hasattr(player, 'ctx') else None,
                        autoplay=(player.autoplay == wavelink.AutoPlayMode.enabled)
                    )
            await self.update_queue_embed(guild_id, player)
        except Exception as e:
            print(f"Error in on_wavelink_track_start: {e}")

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload: wavelink.TrackEndEventPayload):
        player = payload.player
        if player is None:
            return
        if player.channel:
            try:
                await player.channel.edit(status=None)
            except Exception:
                pass
        await self.on_track_end(payload)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.id != self.client.user.id:
            return
        if before.channel and not after.channel:
            if not self.is_247_enabled(member.guild.id):
                await self.delete_queue_embed(member.guild.id)
                await self.reset_music_channel_embed(member.guild.id)
            result = self.get_247_channel(member.guild.id)
            if result:
                channel_id, enabled = result
                if before.channel.id == channel_id and enabled:
                    await asyncio.sleep(3)
                    try:
                        channel = member.guild.get_channel(channel_id)
                        if channel and isinstance(channel, discord.VoiceChannel):
                            player = await channel.connect(cls=wavelink.Player)
                            # ── Quality: restore volume after 24/7 voice state reconnect ──
                            await player.set_volume(100)
                    except Exception as e:
                        print(f"[24/7] Error reconnecting: {e}")

    def cog_unload(self):
        self.check_247_channels.cancel()


async def setup(client):
    await client.add_cog(Music(client))