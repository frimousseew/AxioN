import asyncio
import datetime
import shutil
import tempfile
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import discord
from discord import ui
from discord.ext import commands, voice_recv

from utils.Tools import *  # blacklist_check, ignore_check

# ── Optional helpers ─────────────────────────────────────────────────────────
# numpy / audioop : mixes the speakers together (one of them is needed)
# voice_recv_dave : lets the bot decode Discord's end-to-end encrypted (DAVE) voice

try:
    import numpy as np
except ImportError:
    np = None

try:
    import audioop  # removed in Python 3.13
except ImportError:
    audioop = None

DAVE_ERROR = ""
try:
    import voice_recv_dave
    HAS_DAVE = bool(voice_recv_dave.install())
    if not HAS_DAVE:
        DAVE_ERROR = "install() returned False (davey missing, or discord.py older than 2.7)"
except Exception as e:
    voice_recv_dave = None
    HAS_DAVE = False
    DAVE_ERROR = f"{type(e).__name__}: {e}"


# ── Settings ──────────────────────────────────────────────────────────────────

MAX_MINUTES = 60           # auto-stop after this long
SAMPLE_RATE = 48000        # Discord voice PCM
CHANNELS = 2               # what voice_recv gives us
SAMPLE_WIDTH = 2           # 16-bit
FRAME_BYTES = CHANNELS * SAMPLE_WIDTH
BYTES_PER_SEC = SAMPLE_RATE * FRAME_BYTES
ACCENT = 0x0BA7FF
SILENCE_20MS = b"\x00" * (SAMPLE_RATE // 50 * FRAME_BYTES)
SILENT_PEAK = 200          # below this the recording counts as silent

DAVE_HELP = (
    "Discord now end-to-end encrypts voice, so this bot can't hear anyone yet.\n"
    "Install the DAVE support, then restart the bot:\n"
    "`pip install -U \"discord.py[voice]\" davey voice-recv-dave`"
)


def notice_view(title: str, body: str, accent: int | None = None) -> ui.LayoutView:
    lv = ui.LayoutView()
    c = ui.Container(accent_color=accent)
    c.add_item(ui.TextDisplay(f"# {title}"))
    c.add_item(ui.Separator())
    c.add_item(ui.TextDisplay(body))
    lv.add_item(c)
    return lv


# ── Opus guard ────────────────────────────────────────────────────────────────
# A single undecodable packet raises OpusError inside voice_recv's router thread,
# which kills the thread and silently ends the recording. This turns a bad
# packet into 20 ms of silence so the recording keeps going.

OPUS_BAD = 0


def _install_opus_guard():
    global OPUS_BAD
    try:
        from discord.ext.voice_recv import opus as vr_opus
        from discord.opus import OpusError
    except Exception as e:
        print(f"[Recorder] Opus guard not installed: {e}")
        return

    cls = vr_opus.PacketDecoder
    if getattr(cls, "_recorder_guard", False):
        return
    original = cls._decode_packet

    def guarded(self, packet):
        global OPUS_BAD
        try:
            return original(self, packet)
        except OpusError:
            OPUS_BAD += 1
            return packet, SILENCE_20MS

    cls._decode_packet = guarded
    cls._recorder_guard = True


# ── Audio mixing / encoding (blocking, run in a thread) ──────────────────────

_CHUNK = BYTES_PER_SEC * 10  # 10 s of stereo PCM per read


def _to_samples(chunk: bytes):
    if np is not None:
        return np.frombuffer(chunk, dtype="<i2").astype(np.int32)
    return chunk


def _add(x, y):
    if np is not None:
        return x + y
    return audioop.add(x, y, SAMPLE_WIDTH)


def _scale(x, gain: float):
    if gain == 1.0:
        return x
    if np is not None:
        return x * gain
    return audioop.mul(x, SAMPLE_WIDTH, gain)


def _finish(x) -> bytes:
    if np is not None:
        return np.clip(x, -32768, 32767).astype("<i2").tobytes()
    return x


def _peak(b: bytes) -> int:
    if not b:
        return 0
    if np is not None:
        return int(np.abs(np.frombuffer(b, dtype="<i2").astype(np.int32)).max())
    return audioop.max(b, SAMPLE_WIDTH)


def iter_mixed_stereo(raws: list[Path], stats: dict, gain: float = 1.0):
    """Yields stereo 48 kHz s16le chunks with every speaker mixed together."""
    handles = [open(p, "rb") for p in raws]
    try:
        while True:
            chunks = [h.read(_CHUNK) for h in handles]
            chunks = [c[: len(c) // FRAME_BYTES * FRAME_BYTES] for c in chunks]
            longest = max(len(c) for c in chunks)
            if longest == 0:
                break
            mixed = None
            for c in chunks:
                if len(c) < longest:
                    c += b"\x00" * (longest - len(c))
                samples = _scale(_to_samples(c), gain)
                mixed = samples if mixed is None else _add(mixed, samples)
            if np is not None:  # peak before clipping, used to pick a gain
                stats["raw_peak"] = max(stats.get("raw_peak", 0), int(np.abs(mixed).max()))
            out = _finish(mixed)
            stats["peak"] = max(stats["peak"], _peak(out))
            stats["bytes"] += len(out)
            yield out
    finally:
        for h in handles:
            h.close()


def _encode_wav(chunks, out: Path):
    with wave.open(str(out), "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(SAMPLE_WIDTH)
        w.setframerate(SAMPLE_RATE)
        for c in chunks:
            w.writeframes(c)


def build_audio_file(raws: list[Path], tmpdir: Path):
    """Returns (path | None, format, stats)."""
    stats = {"peak": 0, "bytes": 0}
    if np is None and audioop is None:
        return None, "", stats

    stem = "recording-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    # Pass 1: find the loudest point of the mix. If it would clip, turn it down.
    probe = {"peak": 0, "bytes": 0}
    for _ in iter_mixed_stereo(raws, probe):
        pass
    loudest = probe.get("raw_peak", probe["peak"])
    gain = 29000 / loudest if loudest > 29000 else 1.0
    stats["gain"] = gain

    out = tmpdir / f"{stem}.wav"
    _encode_wav(iter_mixed_stereo(raws, stats, gain), out)
    return out, "wav", stats


# ── Session ───────────────────────────────────────────────────────────────────

@dataclass
class Session:
    vc: voice_recv.VoiceRecvClient
    text_channel: discord.abc.Messageable
    starter_id: int
    tmpdir: Path
    channel_name: str
    bad_at_start: int = 0
    started: float = field(default_factory=time.monotonic)
    files: dict = field(default_factory=dict)      # key -> open raw file
    names: dict = field(default_factory=dict)      # key -> display name
    first_timestamps: dict = field(default_factory=dict)
    first_offsets: dict = field(default_factory=dict)
    written_samples: dict = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    timer: asyncio.Task | None = None
    stopping: bool = False

    def write_pcm(self, key: str, name: str, pcm: bytes, timestamp: int | None):
        """Store decoded PCM at its RTP sample position, not callback arrival time."""
        pcm = pcm[: len(pcm) // FRAME_BYTES * FRAME_BYTES]
        frame_count = len(pcm) // FRAME_BYTES
        if not frame_count:
            return

        elapsed_samples = max(0, int((time.monotonic() - self.started) * SAMPLE_RATE))
        timestamp = timestamp & 0xFFFFFFFF if timestamp is not None else None

        with self.lock:
            if self.stopping:
                return

            if key not in self.files:
                self.files[key] = open(self.tmpdir / f"{key}.raw", "wb")
                self.names[key] = name
                self.first_timestamps[key] = timestamp
                self.first_offsets[key] = max(0, elapsed_samples - frame_count)
                self.written_samples[key] = 0
                start_sample = self.first_offsets[key]
            elif timestamp is not None and self.first_timestamps[key] is not None:
                delta = (timestamp - self.first_timestamps[key]) & 0xFFFFFFFF
                start_sample = self.first_offsets[key] + delta
                if delta > MAX_MINUTES * 60 * SAMPLE_RATE:
                    start_sample = self.written_samples[key]
            else:
                start_sample = self.written_samples[key]

            written = self.written_samples[key]
            gap = start_sample - written
            if gap > 0:
                self.files[key].write(b"\x00" * (gap * FRAME_BYTES))
                written += gap
            elif gap < 0:
                overlap = -gap
                if overlap >= frame_count:
                    return
                pcm = pcm[overlap * FRAME_BYTES:]
                frame_count -= overlap

            self.files[key].write(pcm)
            self.written_samples[key] = written + frame_count

    def close_files(self):
        with self.lock:
            for f in list(self.files.values()):
                try:
                    f.close()
                except OSError as e:
                    print(f"[Recorder] Failed to close track: {e}")


# ── Cog ───────────────────────────────────────────────────────────────────────

class Recorder(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sessions: dict[int, Session] = {}

    async def cog_load(self):
        if HAS_DAVE:
            print("[Recorder] DAVE support is ON.")
        else:
            print(f"[Recorder] DAVE support is OFF: {DAVE_ERROR}")
            _install_opus_guard()

    async def cog_unload(self):
        for gid in list(self.sessions):
            await self._finish(gid, announce=False)

    # ── helpers ───────────────────────────────────────────────────────────

    def _make_callback(self, session: Session):
        def callback(user, data: voice_recv.VoiceData):
            try:
                if not data.pcm:
                    return
                if user is not None:
                    key = str(user.id)
                    name = getattr(user, "display_name", None) or user.name
                else:
                    ssrc = getattr(getattr(data, "packet", None), "ssrc", "unknown")
                    key, name = f"ssrc{ssrc}", f"unknown_{ssrc}"
                packet = getattr(data, "packet", None)
                timestamp = getattr(packet, "timestamp", None)
                session.write_pcm(key, name, data.pcm, timestamp)
            except Exception as e:
                print(f"[Recorder] callback error: {e}")
        return callback

    async def _start_listening(self, vc, session: Session):
        sink = voice_recv.BasicSink(self._make_callback(session))
        if HAS_DAVE:
            await voice_recv_dave.listen(vc, sink)
        else:
            vc.listen(sink)

    def _log_dave_summary(self, session: Session):
        """Prints voice_recv_dave's frame counters (how many frames decrypted / failed)."""
        if not HAS_DAVE:
            return
        reader = getattr(session.vc, "_reader", None)
        for args in ((session.vc,), (), (reader,)):
            try:
                print(f"[Recorder] DAVE summary: {voice_recv_dave.summary(*args)}")
                return
            except TypeError:
                continue
            except Exception as e:
                print(f"[Recorder] DAVE summary failed: {e}")
                return

    async def _finish(self, guild_id: int, announce: bool = True, reason: str = "Recording stopped."):
        session = self.sessions.pop(guild_id, None)
        if not session or session.stopping:
            return
        session.stopping = True
        self._log_dave_summary(session)

        if session.timer and session.timer is not asyncio.current_task():
            session.timer.cancel()

        try:
            session.vc.stop_listening()
        except Exception:
            pass
        try:
            await session.vc.disconnect(force=True)
        except Exception:
            pass
        session.close_files()

        try:
            if announce:
                await self._send_result(session, reason)
        except Exception as e:
            print(f"[Recorder] Failed to send recording: {e}")
            try:
                await session.text_channel.send(view=notice_view(
                    "Recording Failed", f"Something went wrong while sending the recording:\n`{e}`"
                ))
            except Exception:
                pass
        finally:
            shutil.rmtree(session.tmpdir, ignore_errors=True)

    async def _send_result(self, session: Session, reason: str):
        channel = session.text_channel
        minutes = (time.monotonic() - session.started) / 60
        bad = OPUS_BAD - session.bad_at_start
        head = f"{reason}\nDuration: **{minutes:.1f} min**"

        raws = sorted(p for p in session.tmpdir.glob("*.raw") if p.stat().st_size > 0)
        if not raws:
            body = head + "\n\nNo audio was captured."
            if not HAS_DAVE:
                body += "\n\n" + DAVE_HELP
            return await channel.send(view=notice_view("Recording Finished", body, ACCENT))

        if np is None and audioop is None:
            return await channel.send(view=notice_view(
                "Recording Failed",
                head + "\n\nNo audio mixer is available. Run `pip install numpy` and restart the bot.",
            ))

        limit = getattr(session.vc.guild, "filesize_limit", 10 * 1024 * 1024)
        expected_size = max(path.stat().st_size for path in raws) + 44
        if expected_size > limit:
            return await channel.send(view=notice_view(
                "Recording Too Large",
                f"{head}\n\nThe lossless WAV will be about {expected_size / 1_048_576:.1f} MB, "
                f"over this server's {limit / 1_048_576:.0f} MB upload limit. "
                "This recorder only sends WAV and will not convert it to MP3.",
                ACCENT,
            ))

        path, fmt, stats = await asyncio.to_thread(build_audio_file, raws, session.tmpdir)

        if path is None or stats["peak"] < SILENT_PEAK:
            body = head + "\n\nThe recording is silent."
            if not HAS_DAVE:
                body += "\n\n" + DAVE_HELP
            elif bad:
                body += f"\n\n{bad} audio packets could not be decoded."
            return await channel.send(view=notice_view("Recording Finished", body, ACCENT))

        size = path.stat().st_size
        if size > limit:
            return await channel.send(view=notice_view(
                "Recording Too Large",
                f"{head}\n\nThe file is {size / 1_048_576:.1f} MB, over this server's "
                f"{limit / 1_048_576:.0f} MB upload limit. This recorder only sends WAV files.",
                ACCENT,
            ))

        speakers = ", ".join(sorted({session.names[p.stem] for p in raws if p.stem in session.names}))
        text = (
            f"🎙️ **{session.channel_name}** · {minutes:.1f} min"
            + (f" · {speakers}" if speakers else "")
        )
        text += "\n-# Lossless stereo WAV recording."
        if bad:
            text += f"\n-# {bad} packets could not be decoded and were skipped."

        # Plain message + attachment so Discord shows its built-in audio player.
        await channel.send(content=text, file=discord.File(path, filename=path.name))

    async def _auto_stop(self, guild_id: int):
        try:
            await asyncio.sleep(MAX_MINUTES * 60)
            await self._finish(guild_id, reason=f"Reached the {MAX_MINUTES} minute limit.")
        except asyncio.CancelledError:
            pass

    # ── commands ──────────────────────────────────────────────────────────

    @commands.command(name="record", help="Start recording the voice channel you're in.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def record(self, ctx: commands.Context):
        if not ctx.author.voice or not ctx.author.voice.channel:
            return await ctx.send(view=notice_view("Recorder", "You must be in a voice channel to use this command."))

        if ctx.guild.id in self.sessions:
            return await ctx.send(view=notice_view("Recorder", "A recording is already running in this server."))

        channel = ctx.author.voice.channel
        voice_permissions = channel.permissions_for(ctx.guild.me)
        missing_voice_permissions = [
            name for name, granted in (
                ("View Channel", voice_permissions.view_channel),
                ("Connect", voice_permissions.connect),
            )
            if not granted
        ]
        if missing_voice_permissions:
            missing = ", ".join(f"`{name}`" for name in missing_voice_permissions)
            return await ctx.send(view=notice_view(
                "Recorder",
                f"I need {missing} permission(s) in {channel.mention} to join and record.",
            ))

        if not ctx.channel.permissions_for(ctx.guild.me).attach_files:
            return await ctx.send(view=notice_view(
                "Recorder",
                f"I need `Attach Files` in {ctx.channel.mention} to send the recording.",
            ))

        if ctx.guild.voice_client:
            return await ctx.send(view=notice_view("Recorder", "I'm already connected to a voice channel."))

        try:
            vc = await channel.connect(cls=voice_recv.VoiceRecvClient, timeout=20)
        except Exception as e:
            return await ctx.send(view=notice_view("Recorder", f"Couldn't join the voice channel:\n`{e}`"))

        session = Session(
            vc=vc,
            text_channel=ctx.channel,       # the file goes back to the channel where the command ran
            starter_id=ctx.author.id,
            tmpdir=Path(tempfile.mkdtemp(prefix="vcrec_")),
            channel_name=channel.name,
            bad_at_start=OPUS_BAD,
        )
        self.sessions[ctx.guild.id] = session

        try:
            await self._start_listening(vc, session)
        except Exception as e:
            await self._finish(ctx.guild.id, announce=False)
            return await ctx.send(view=notice_view("Recorder", f"Couldn't start listening:\n`{e}`"))

        session.timer = asyncio.create_task(self._auto_stop(ctx.guild.id))

        p = ctx.clean_prefix
        body = (
            f"Recording **{channel.name}**. Everyone in the channel is being recorded.\n\n"
            f"Stop with `{p}stoprecord`. Auto-stops after **{MAX_MINUTES} min** "
            "or when the channel is empty."
        )
        if not HAS_DAVE:
            body += "\n\n⚠️ DAVE support isn't installed, so the audio may come out silent."
        await ctx.send(view=notice_view("Recording Started", body, ACCENT))

    @commands.command(
        name="stoprecord", aliases=["stoprec"],
        help="Stop the recording and send the audio file here.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.guild_only()
    async def stoprecord(self, ctx: commands.Context):
        if not ctx.author.voice or not ctx.author.voice.channel:
            return await ctx.send(view=notice_view("Recorder", "You must be in a voice channel to use this command."))

        session = self.sessions.get(ctx.guild.id)
        if not session:
            return await ctx.send(view=notice_view("Recorder", "No recording is running."))

        if ctx.author.voice.channel.id != session.vc.channel.id:
            return await ctx.send(view=notice_view(
                "Recorder", f"Join {session.vc.channel.mention} to stop the recording."
            ))

        if ctx.author.id != session.starter_id and not ctx.author.guild_permissions.manage_guild:
            return await ctx.send(view=notice_view(
                "Recorder",
                "Only the person who started the recording or someone with **Manage Server** can stop it.",
            ))

        if not ctx.channel.permissions_for(ctx.guild.me).attach_files:
            return await ctx.send(view=notice_view(
                "Recorder",
                f"I need `Attach Files` in {ctx.channel.mention} to send the recording. "
                "Stop it in a channel where I have that permission.",
            ))

        session.text_channel = ctx.channel   # send the result where stop was run
        async with ctx.typing():
            await self._finish(ctx.guild.id, reason=f"Stopped by {ctx.author.mention}.")

    # ── auto-stop when the channel empties / bot is kicked ────────────────

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        session = self.sessions.get(guild.id)
        if not session:
            return

        if member.id == self.bot.user.id and after.channel is None:
            return await self._finish(guild.id, reason="I was disconnected from the voice channel.")

        vc_channel = session.vc.channel
        if vc_channel and not [m for m in vc_channel.members if not m.bot]:
            await self._finish(guild.id, reason="Everyone left the voice channel.")


async def setup(bot):
    await bot.add_cog(Recorder(bot))