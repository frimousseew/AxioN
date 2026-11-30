##################################
import discord
import aiohttp
import random
import os
import io
import asyncio
import traceback
import re
from urllib.parse import quote_plus
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
from utils.Tools import *
from core import Cog, axion, Context
from utils.config import *
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageOps

# Axinator uses the real Akinator service through the `akinator` package:
#     pip install akinator
try:
    from akinator import AsyncAkinator, CantGoBackAnyFurther
except ImportError:  # keep the rest of the cog working if it is not installed
    AsyncAkinator = None
    CantGoBackAnyFurther = Exception

# ── Constants ──────────────────────────────────────────────────────────────────

RAPIDAPI_HOST = "truth-dare.p.rapidapi.com"
RAPIDAPI_KEY  = "1cd7c71534msh2544b357ec07ad8p18fa0bjsn1358eef1f8e9"

ACCENT    = 0x5865F2
DARK      = 0x1A1818
TRUTH_COL = 0x5865F2
DARE_COL  = 0xE74C3C
AXI_COL   = 0xF5A623

AXI_THEMES = {
    "characters": "c", "character": "c", "c": "c",
    "animals":    "a", "animal":    "a", "a": "a",
    "objects":    "o", "object":    "o", "o": "o",
}

# ── Helpers ────────────────────────────────────────────────────────────────────

def RandomColor():
    return discord.Color.random()

def _lv(text: str, accent: int = DARK) -> LayoutView:
    v = LayoutView(timeout=None)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v

# ── Translation (several free endpoints, tried in order) ───────────────────────

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

async def _translate_to_english(text: str) -> str:
    errors = []
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(headers=_UA, timeout=timeout) as s:
        # 1) Google (gtx)
        try:
            async with s.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": "auto", "tl": "en", "dt": "t", "q": text},
            ) as r:
                if r.status == 200:
                    data = await r.json(content_type=None)
                    return "".join(part[0] for part in data[0] if part and part[0])
                errors.append(f"google {r.status}")
        except Exception as e:
            errors.append(f"google {type(e).__name__}")

        # 2) Google (browser-extension endpoint, separate rate limit)
        try:
            async with s.get(
                "https://clients5.google.com/translate_a/t",
                params={"client": "dict-chrome-ex", "sl": "auto", "tl": "en", "q": text},
            ) as r:
                if r.status == 200:
                    data = await r.json(content_type=None)
                    first = data[0]
                    if isinstance(first, list):
                        first = first[0]
                    if isinstance(first, str) and first:
                        return first
                errors.append(f"google2 {r.status}")
        except Exception as e:
            errors.append(f"google2 {type(e).__name__}")

        # 3) MyMemory (max ~500 characters per request)
        try:
            async with s.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text[:500], "langpair": "Autodetect|en"},
            ) as r:
                if r.status == 200:
                    data = await r.json(content_type=None)
                    out = (data.get("responseData") or {}).get("translatedText")
                    if out and "INVALID" not in out.upper():
                        return out
                errors.append(f"mymemory {r.status}")
        except Exception as e:
            errors.append(f"mymemory {type(e).__name__}")

    raise RuntimeError("All translation services are busy (" + ", ".join(errors) + "). Try again in a minute.")

# ── Truth/Dare fetch ───────────────────────────────────────────────────────────

async def _fetch_truth() -> str:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://api.truthordarebot.xyz/api/truth") as r:
                data = await r.json()
                return data.get("question", "Could not fetch a truth question.")
    except Exception:
        return "Could not fetch a truth question right now."

async def _fetch_dare() -> str:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://api.truthordarebot.xyz/api/dare") as r:
                data = await r.json()
                return data.get("question", "Could not fetch a dare.")
    except Exception:
        return "Could not fetch a dare right now."

# ── Truth/Dare Result View (usable by everyone) ────────────────────────────────

def _build_td_view(kind: str, question: str, color: int) -> LayoutView:
    """Build a truth/dare result LayoutView — buttons usable by anyone."""

    truth_btn = discord.ui.Button(
        label="Truth",
        style=discord.ButtonStyle.primary,
        custom_id=f"td_truth_{random.randint(0, 9999999)}",
    )
    dare_btn = discord.ui.Button(
        label="Dare",
        style=discord.ButtonStyle.danger,
        custom_id=f"td_dare_{random.randint(0, 9999999)}",
    )

    lv = LayoutView(timeout=None)

    async def _truth_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_truth()
        await interaction.followup.send(view=_build_td_view("TRUTH", q, TRUTH_COL))

    async def _dare_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_dare()
        await interaction.followup.send(view=_build_td_view("DARE", q, DARE_COL))

    truth_btn.callback = _truth_cb
    dare_btn.callback  = _dare_cb

    lv.add_item(Container(
        TextDisplay(f"### {kind}\n\n> {question}"),
        Separator(),
        discord.ui.ActionRow(truth_btn, dare_btn),
        accent_color=color,
    ))
    return lv


# ── TOD Interactive View (for /tod command) ────────────────────────────────────

def _build_tod_picker() -> LayoutView:
    """Initial Truth or Dare picker — usable by anyone."""

    truth_btn = discord.ui.Button(
        label="Truth",
        style=discord.ButtonStyle.primary,
        custom_id=f"tod_truth_{random.randint(0, 9999999)}",
    )
    dare_btn = discord.ui.Button(
        label="Dare",
        style=discord.ButtonStyle.danger,
        custom_id=f"tod_dare_{random.randint(0, 9999999)}",
    )

    lv = LayoutView(timeout=None)

    async def _truth_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_truth()
        await interaction.followup.send(view=_build_td_view("TRUTH", q, TRUTH_COL))

    async def _dare_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_dare()
        await interaction.followup.send(view=_build_td_view("DARE", q, DARE_COL))

    truth_btn.callback = _truth_cb
    dare_btn.callback  = _dare_cb

    lv.add_item(Container(
        TextDisplay("### Truth or Dare\n\n> Pick your challenge — Truth or Dare?"),
        Separator(),
        discord.ui.ActionRow(truth_btn, dare_btn),
        accent_color=DARK,
    ))
    return lv


# ── Axinator client (works with Akinator's current website) ────────────────────
# Akinator changed its page: the session now lives in localStorage and the old
# "signature" field is gone, so the library's own parser fails. These helpers
# read the new page and tolerate the changed JSON replies.

import re as _re
import html as _html
import types as _types

_AXI_SID = {"c": 1, "a": 14, "o": 2}

def _axi_find(text: str, name: str):
    patterns = [
        rf"localStorage\.setItem\(\s*['\"]{name}['\"]\s*,\s*['\"]([^'\"]+)['\"]",
        rf"#{name}'\)\.val\('(.+?)'\)",
        rf"id=[\"']{name}[\"'][^>]*?value=[\"']([^\"']+)[\"']",
        rf"name=[\"']{name}[\"'][^>]*?value=[\"']([^\"']+)[\"']",
    ]
    for pat in patterns:
        m = _re.search(pat, text, _re.S)
        if m:
            return m.group(1)
    return None

async def _axi_handler(self, response):
    """Replacement for the library's reply handler (tolerates missing fields)."""
    response.raise_for_status()
    try:
        data = response.json()
    except Exception as e:
        raise RuntimeError("Akinator sent a reply the bot could not read.") from e

    completion = data.get("completion", getattr(self, "completion", "OK"))
    if completion == "KO - TIMEOUT":
        raise RuntimeError("The session has timed out. Please start a new game.")

    if completion == "SOUNDLIKE":
        self.finished = True
        self.win = True
    elif "id_proposition" in data:
        self.win = True
        self.id_proposition          = str(data.get("id_proposition", ""))
        self.name_proposition        = data.get("name_proposition", "") or ""
        self.description_proposition = data.get("description_proposition", "") or ""
        self.step_last_proposition   = self.step
        self.pseudo                  = data.get("pseudo", "") or ""
        self.flag_photo              = data.get("flag_photo", "") or ""
        self.photo                   = data.get("photo", "") or ""
    else:
        self.step        = int(data["step"])
        self.progression = float(data["progression"])
        self.question    = data["question"]
    self.completion = completion

async def _axi_start(aki, theme_code: str, child_mode: bool):
    """Start a game by reading Akinator's current game page."""
    resp = await aki.session.post(
        "https://en.akinator.com/game",
        data={"sid": _AXI_SID[theme_code], "cm": str(child_mode).lower()},
    )
    text = resp.text or ""
    status = getattr(resp, "status_code", 200)
    sess = _axi_find(text, "session")
    iden = _axi_find(text, "identifiant")
    sig  = _axi_find(text, "signature")
    q    = _re.search(r'id="question-label"[^>]*>(.+?)</', text, _re.S)

    if status >= 400 or not (sess and q):
        low = text.lower()
        blocked = status in (403, 429, 503) or "just a moment" in low or "cf-chl" in low
        title = _re.search(r"<title>(.*?)</title>", text, _re.S)
        print(
            f"[Axinator] Could not read the game page: status={status} length={len(text)} "
            f"title={(title.group(1).strip() if title else None)!r} blocked={blocked} "
            f"session={bool(sess)} question={bool(q)}"
        )
        raise RuntimeError(
            "Cloudflare is blocking this server's IP." if blocked
            else "Akinator returned a page the bot could not read."
        )

    defaults = {
        "id_proposition": "", "name_proposition": "", "description_proposition": "",
        "photo": "", "flag_photo": "", "pseudo": "", "step_last_proposition": 0,
        "finished": False, "win": False, "completion": "OK",
    }
    for key, value in defaults.items():
        try:
            setattr(aki, key, value)
        except Exception:
            pass

    aki.session_id  = sess
    aki.signature   = sig or ""
    aki.identifiant = iden or ""
    aki.question    = _html.unescape(_re.sub(r"<[^>]+>", "", q.group(1))).strip()
    aki.theme       = theme_code
    aki.language    = "en"
    aki.child_mode  = child_mode
    aki.progression = 0
    aki.step        = 1   # Akinator's step counter now starts at 1

    # use the tolerant reply handler (name differs depending on the library class)
    for attr in ("_AsyncClient__handler", "_AsyncAkinator__handler"):
        setattr(aki, attr, _types.MethodType(_axi_handler, aki))

# ── Axinator (real Akinator) ───────────────────────────────────────────────────

class AxinatorView(LayoutView):
    """One running Axinator game. Only the player who started it can answer."""

    def __init__(self, author, aki, games: dict, channel_id: int):
        super().__init__(timeout=60)
        self.author     = author
        self.aki        = aki
        self.games      = games
        self.channel_id = channel_id
        self.message    = None
        self.qno        = 1      # question number shown to the player
        self.custom_question = 0
        self.render_custom_question()

    # ── helpers ────────────────────────────────────────────────────────

    def _btn(self, label, style, cb, emoji=None):
        b = discord.ui.Button(label=label, style=style, emoji=emoji)
        b.callback = cb
        return b

    def _answer_cb(self, ans: str):
        async def cb(interaction: discord.Interaction):
            await interaction.response.defer()
            try:
                await self.aki.answer(ans)
            except Exception as e:
                return await self._error(interaction, e)
            self.qno += 1
            await self._after_step(interaction)
        return cb

    def _custom_answer_cb(self, answer: str):
        async def cb(interaction: discord.Interaction):
            await interaction.response.defer()
            if self.custom_question == 0:
                self.custom_question = 1
                self.render_custom_question()
                await self._push(interaction)
            elif answer == "yes":
                await self._show_owner_result(interaction)
            else:
                self.custom_question = 2
                self.render_question()
                await self._push(interaction)
        return cb

    def _proposal(self):
        """Return (key, name, description, photo) while Axinator is making a guess."""
        if not getattr(self.aki, "win", False):
            return None
        name = getattr(self.aki, "name_proposition", None)
        if not name:
            return None
        key = getattr(self.aki, "id_proposition", None) or name
        return (
            key,
            name,
            getattr(self.aki, "description_proposition", None) or "",
            getattr(self.aki, "photo", None),
        )

    def _is_owner_guess(self, name: str) -> bool:
        normalized = _re.sub(r"[^a-z0-9]+", " ", name.casefold()).split()
        return "ken" in normalized or "byownwill" in normalized

    def _release(self):
        if self.games.get(self.channel_id) is self:
            self.games.pop(self.channel_id, None)
        self.stop()

    # ── renderers ──────────────────────────────────────────────────────

    def render_custom_question(self):
        self.clear_items()
        prompts = (
            "Is your character linked to AxioN?",
            "Is your character a bot owner?",
        )
        yes = self._btn("Yes", discord.ButtonStyle.success, self._custom_answer_cb("yes"))
        no = self._btn("No", discord.ButtonStyle.danger, self._custom_answer_cb("no"))
        stop = self._btn("Stop", discord.ButtonStyle.secondary, self._stop_cb)
        self.add_item(Container(
            TextDisplay(
                f"### Axinator • AxioN question {self.custom_question + 1}/2\n\n"
                f"> **{prompts[self.custom_question]}**\n\n"
                f"-# Player: {self.author.display_name}"
            ),
            Separator(),
            discord.ui.ActionRow(yes, no, stop),
            accent_color=AXI_COL,
        ))

    def render_question(self):
        self.clear_items()
        prog = float(getattr(self.aki, "progression", 0) or 0)

        yes  = self._btn("Yes",          discord.ButtonStyle.success,   self._answer_cb("yes"))
        no   = self._btn("No",           discord.ButtonStyle.danger,    self._answer_cb("no"))
        idk  = self._btn("Don't know",   discord.ButtonStyle.secondary, self._answer_cb("i don't know"))
        prob = self._btn("Probably",     discord.ButtonStyle.primary,   self._answer_cb("probably"))
        pnot = self._btn("Probably not", discord.ButtonStyle.primary,   self._answer_cb("probably not"))
        back = self._btn("Back",         discord.ButtonStyle.secondary, self._back_cb)
        stop = self._btn("Stop",         discord.ButtonStyle.danger,    self._stop_cb)

        self.add_item(Container(
            TextDisplay(
                f"### Axinator\n\n"
                f"> **Q{self.qno}:** {self.aki.question}\n\n"
                f"-# Progress {prog:.0f}% • Player: {self.author.display_name}"
            ),
            Separator(),
            discord.ui.ActionRow(yes, no, idk, prob, pnot),
            discord.ui.ActionRow(back, stop),
            accent_color=AXI_COL,
        ))

    def render_guess(self, name: str, description: str, photo):
        self.clear_items()
        yes = self._btn("Yes, that's it!", discord.ButtonStyle.success, self._confirm_cb)
        no  = self._btn("No, keep going",  discord.ButtonStyle.danger,  self._reject_cb)

        if self._is_owner_guess(name):
            name = "Ken"
            description = "Bot owner — username: **byownwill**"

        text = TextDisplay(
            f"### Is this your character?\n\n"
            f"> **{name}**\n> {description}"
        )
        items = []
        if photo:
            items.append(Section(text, accessory=Thumbnail(photo)))
        else:
            items.append(text)
        items += [Separator(), discord.ui.ActionRow(yes, no)]
        self.add_item(Container(*items, accent_color=AXI_COL))

    def render_final(self, text: str, photo=None, color: int = AXI_COL):
        self.clear_items()
        items = [TextDisplay(text)]
        if photo:
            items.append(discord.ui.MediaGallery(discord.MediaGalleryItem(media=photo)))
        self.add_item(Container(*items, accent_color=color))

    # ── flow ───────────────────────────────────────────────────────────

    async def _push(self, interaction: discord.Interaction):
        try:
            await interaction.edit_original_response(view=self)
        except discord.HTTPException:
            # most likely a bad image URL — drop images and retry
            self.render_final(
                "### Axinator\n\n> Something went wrong while showing the result.",
                color=0xFF4444,
            )
            self._release()
            await interaction.edit_original_response(view=self)

    async def _after_step(self, interaction: discord.Interaction):
        prop = self._proposal()
        if prop:
            _, name, desc, photo = prop
            self.render_guess(name, desc, photo)
        elif self.qno >= 80:
            self.render_final(
                "### Axinator\n\n> **You win!** I couldn't guess it this time.",
                color=0xFF4444,
            )
            self._release()
        else:
            self.render_question()
        await self._push(interaction)

    async def _confirm_cb(self, interaction: discord.Interaction):
        await interaction.response.defer()
        prop = self._proposal()
        name, desc, photo = (prop[1], prop[2], prop[3]) if prop else ("your character", "", None)
        if self._is_owner_guess(name):
            try:
                await self.aki.choose()
            except Exception:
                pass
            return await self._show_owner_result(interaction)
        try:
            await self.aki.choose()
        except Exception:
            pass
        self.render_final(
            f"### Axinator wins!\n\n> I guessed **{name}** correctly.\n> {desc}\n\n"
            f"-# Played by {self.author.display_name}",
            photo=photo,
            color=0x2ECC71,
        )
        self._release()
        await self._push(interaction)

    async def _show_owner_result(self, interaction: discord.Interaction):
        self.render_final(
            "### Axinator found the bot owner!\n\n"
            "> **Ken**\n"
            "> Username: `byownwill`\n\n"
            f"-# Played by {self.author.display_name}",
            color=0x2ECC71,
        )
        self._release()
        await self._push(interaction)

    async def _reject_cb(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            await self.aki.exclude()
        except Exception as e:
            return await self._error(interaction, e)

        if getattr(self.aki, "finished", False) and not self._proposal():
            self.render_final(
                "### Axinator\n\n> **You win!** I give up. I couldn't guess it.",
                color=0xFF4444,
            )
            self._release()
            await self._push(interaction)
        else:
            await self._after_step(interaction)

    async def _back_cb(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            await self.aki.back()
        except CantGoBackAnyFurther:
            return await interaction.followup.send(
                "You're already on the first question.", ephemeral=True
            )
        except Exception as e:
            return await self._error(interaction, e)
        self.qno = max(1, self.qno - 1)
        self.render_question()
        await self._push(interaction)

    async def _stop_cb(self, interaction: discord.Interaction):
        await interaction.response.defer()
        await self.end("Game stopped.", edit_with=interaction)

    async def _error(self, interaction: discord.Interaction, err: Exception):
        self.render_final(f"### Axinator error\n\n> `{err}`", color=0xFF4444)
        self._release()
        await self._push(interaction)

    async def end(self, reason: str, edit_with=None):
        self.render_final(f"### Axinator\n\n> {reason}", color=DARK)
        self._release()
        try:
            if edit_with is not None:
                await edit_with.edit_original_response(view=self)
            elif self.message:
                await self.message.edit(view=self)
        except discord.HTTPException:
            pass

    # ── discord hooks ──────────────────────────────────────────────────

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                f"Only **{self.author.display_name}** can answer this game. "
                f"Start your own with the `axinator start` command.",
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self):
        await self.end("Game ended after 1 minute without a reply.")


class AxinatorPicker(LayoutView):
    """Panel where the player chooses what to think of."""

    CHOICES = (
        ("Person / Character", "c", discord.ButtonStyle.primary),
        ("Animal",             "a", discord.ButtonStyle.success),
        ("Object",             "o", discord.ButtonStyle.secondary),
    )

    def __init__(self, cog, ctx):
        super().__init__(timeout=60)
        self.cog     = cog
        self.ctx     = ctx
        self.message = None

        buttons = []
        for label, code, style in self.CHOICES:
            b = discord.ui.Button(label=label, style=style)
            b.callback = self._pick(code)
            buttons.append(b)
        cancel = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.danger)
        cancel.callback = self._cancel
        buttons.append(cancel)

        self.add_item(Container(
            TextDisplay(
                "### Axinator\n\n"
                "> Think of something and I will guess it.\n"
                "> What are you thinking of?\n\n"
                f"-# Player: {ctx.author.display_name}"
            ),
            Separator(),
            discord.ui.ActionRow(*buttons),
            accent_color=AXI_COL,
        ))

    def _pick(self, code):
        async def cb(interaction: discord.Interaction):
            await interaction.response.defer()
            self.stop()
            await self.cog._axi_launch(self.ctx, code, interaction)
        return cb

    async def _cancel(self, interaction: discord.Interaction):
        await interaction.response.defer()
        self.stop()
        await interaction.edit_original_response(view=_lv("### Axinator\n\n> Cancelled.", DARK))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                f"Only **{self.ctx.author.display_name}** can choose. Start your own with `axinator start`.",
                ephemeral=True,
            )
            return False
        return True

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=_lv("### Axinator\n\n> Selection expired.", DARK))
            except discord.HTTPException:
                pass


# ══════════════════════════════════════════════════════════════════════════════
# ── Fun Cog ───────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class Fun(commands.Cog):

    def __init__(self, bot):
        self.bot              = bot
        self.giphy_token      = 'y3KcqQTdiS0RYcpNJrWn8hFGglKqX4is'
        self.google_api_key   = 'AIzaSyA022fwm_TOQcYTg1N_ohqqIj_RUFUM9BY'
        self.search_engine_id = '2166875ec165a6c21'
        self.axinator_games   = {}   # channel_id -> AxinatorView

    # ── image helpers ─────────────────────────────────────────────────

    async def download_avatar(self, url):
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.read()
                return Image.open(io.BytesIO(data)).convert("RGBA")

    def circle_avatar(self, avatar):
        mask = Image.new("L", avatar.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0) + avatar.size, fill=255)
        avatar = ImageOps.fit(avatar, mask.size, centering=(0.5, 0.5))
        avatar.putalpha(mask)
        return avatar

    async def add_role(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            role_obj = discord.Object(id=int(role))
            await member.add_roles(role_obj, reason=f"{NAME} | Role Added")

    async def remove_role(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            role_obj = discord.Object(id=int(role))
            await member.remove_roles(role_obj, reason=f"{NAME} | Role Removed")

    async def fetch_data(self, endpoint):
        async with aiohttp.ClientSession() as session:
            headers = {
                "X-RapidAPI-Host": RAPIDAPI_HOST,
                "X-RapidAPI-Key":  RAPIDAPI_KEY,
            }
            async with session.get(
                f"https://{RAPIDAPI_HOST}{endpoint}", headers=headers
            ) as response:
                if response.status == 200:
                    return await response.json()
                return None

    async def fetch_image(self, ctx, endpoint):
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://nekos.life/api/v2/img/{endpoint}"
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return data["url"]
                else:
                    await ctx.send("Failed to fetch image.")
                    return None

    async def fetch_action_image(self, action):
        url = f"https://api.waifu.pics/sfw/{action}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("url")
                return None

    # ── axinator ──────────────────────────────────────────────────────

    @commands.group(name="axinator", aliases=["axi"], invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    async def axinator(self, ctx):
        await ctx.reply(view=_lv(
            "### Axinator\n\n"
            "> Think of a character, animal or object and I'll guess it!\n\n"
            "> `axinator start` — pick person, animal or object and start a game\n"
            "> `axinator stop` — end the game running in this channel",
            AXI_COL,
        ))

    @axinator.command(name="start")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def axinator_start(self, ctx, theme: str = None):
        if AsyncAkinator is None:
            return await ctx.reply(view=_lv(
                "### Axinator unavailable\n\n> The `akinator` package is not installed.\n"
                "> Run `pip install akinator` and restart the bot.",
                0xFF4444,
            ))

        if ctx.channel.id in self.axinator_games:
            return await ctx.reply(view=_lv(
                "### Game already running\n\n"
                "> Finish or stop the current Axinator game in this channel first.",
                0xFF4444,
            ))

        # no theme given: show the choosing panel
        if theme is None:
            picker = AxinatorPicker(self, ctx)
            picker.message = await ctx.reply(view=picker)
            return

        theme_code = AXI_THEMES.get(theme.lower())
        if not theme_code:
            return await ctx.reply(view=_lv(
                "### Invalid choice\n\n> Choose: `characters`, `animals` or `objects` "
                "(or just use `axinator start` for the panel).",
                0xFF4444,
            ))
        await self._axi_launch(ctx, theme_code, None)

    async def _axi_launch(self, ctx, theme_code: str, interaction):
        """Start a game. `interaction` is set when coming from the choosing panel."""
        if ctx.channel.id in self.axinator_games:
            text = ("### Game already running\n\n"
                    "> Finish or stop the current Axinator game in this channel first.")
            if interaction:
                return await interaction.edit_original_response(view=_lv(text, 0xFF4444))
            return await ctx.reply(view=_lv(text, 0xFF4444))

        waking = _lv("### Axinator\n\n> Axinator is waking up...", AXI_COL)
        processing = None
        if interaction:
            await interaction.edit_original_response(view=waking)
        else:
            processing = await ctx.reply(view=waking)

        try:
            # child mode is switched on automatically outside age-restricted channels
            child_mode = not getattr(ctx.channel, "is_nsfw", lambda: False)()
            aki = None
            last_err = None
            for _ in range(3):
                try:
                    aki = AsyncAkinator()
                    await _axi_start(aki, theme_code, child_mode)
                    last_err = None
                    break
                except Exception as err:
                    last_err = err
                    aki = None
                    traceback.print_exc()   # full details in the bot console
                    await asyncio.sleep(1.5)
            if last_err is not None:
                raise RuntimeError(str(last_err)[:200])

            view = AxinatorView(ctx.author, aki, self.axinator_games, ctx.channel.id)
            self.axinator_games[ctx.channel.id] = view
            if interaction:
                view.message = await interaction.edit_original_response(view=view)
            else:
                view.message = await ctx.reply(view=view)
        except Exception as e:
            err_view = _lv(f"### Axinator error\n\n> {e}", 0xFF4444)
            if interaction:
                await interaction.edit_original_response(view=err_view)
            else:
                await ctx.send(view=err_view)
        finally:
            if processing:
                try:
                    await processing.delete()
                except discord.HTTPException:
                    pass

    @axinator.command(name="stop", aliases=["end", "cancel"])
    @blacklist_check()
    @ignore_check()
    async def axinator_stop(self, ctx):
        game = self.axinator_games.get(ctx.channel.id)
        if not game:
            return await ctx.reply(view=_lv("### No game running\n\n> Nothing to stop here.", 0xFF4444))
        if (
            ctx.author.id != game.author.id
            and not ctx.author.guild_permissions.manage_messages
        ):
            return await ctx.reply(view=_lv(
                "### Not allowed\n\n> Only the player or a moderator can stop this game.",
                0xFF4444,
            ))
        await game.end("Game stopped.")
        await ctx.reply(view=_lv("### Axinator\n\n> Game stopped.", AXI_COL))

    # ── mydog ─────────────────────────────────────────────────────────

    @commands.command()
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def mydog(self, ctx, user: discord.User):
        processing = await ctx.reply(
            view=_lv("<a:80081loadinggif:1462075785006289050> Processing Image…")
        )
        try:
            base_image = Image.open("data/pictures/mydog.jpg").convert("RGBA")
            author_av  = await self.download_avatar(ctx.author.display_avatar.url)
            user_av    = await self.download_avatar(user.display_avatar.url)

            if author_av and user_av:
                author_av = self.circle_avatar(author_av.resize((230, 230)))
                user_av   = self.circle_avatar(user_av.resize((310, 310)))

                base_image.paste(author_av, (370, 0),  author_av)
                base_image.paste(user_av,   (0, 220),  user_av)

                buf = io.BytesIO()
                base_image.save(buf, "PNG")
                buf.seek(0)
                await ctx.reply(file=discord.File(fp=buf, filename="mydog.png"))
        except Exception as e:
            await ctx.send(view=_lv(f"### Error\n\n> `{e}`", 0xFF4444))
        finally:
            await processing.delete()

    # ── image search ──────────────────────────────────────────────────

    @commands.command(name="image", aliases=["img"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def image(self, ctx, *, search_query: str):
        if not ctx.channel.is_nsfw():
            return await ctx.reply(
                view=_lv(
                    "### <:crossout:1575858163004088370> NSFW Only\n\n"
                    "> This command can only be used in Age Restricted Channels.",
                    0xFF4444,
                )
            )
        async with aiohttp.ClientSession() as session:
            url = (
                f"https://www.googleapis.com/customsearch/v1"
                f"?key={self.google_api_key}&cx={self.search_engine_id}"
                f"&q={search_query}&searchType=image"
            )
            async with session.get(url) as response:
                data = await response.json()
                if "items" in data:
                    img_url = random.choice(data["items"])["link"]
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(f"### Result for `{search_query}`"),
                        discord.ui.MediaGallery(
                            discord.MediaGalleryItem(media=img_url)
                        ),
                        accent_color=ACCENT,
                    ))
                    await ctx.reply(view=lv)
                else:
                    await ctx.reply(view=_lv("### No images found.", 0xFF4444))

    # ── meter commands ────────────────────────────────────────────────

    def _meter_view(self, title: str, description: str, emoji: str) -> LayoutView:
        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(f"### {emoji} {title}\n\n> {description}"),
            accent_color=ACCENT,
        ))
        return lv

    @commands.command(name="howgay", aliases=["gay"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def howgay(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Gayness Detector",
            f"**{person}** is **{pct}%** Gay :rainbow:\n-# Requested by {ctx.author.name}",
            "🌈",
        ))

    @commands.command(name="lesbian", aliases=["lesbo"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def lesbian(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Lesbian Meter",
            f"**{person}** is **{pct}%** Lesbian\n-# Requested by {ctx.author.name}",
            "💜",
        ))

    @commands.command(name="chutiya", aliases=["chu"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def chutiya(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Chumtiyapa Meter",
            f"**LMAO {person} to {pct}% Chootiya Hai !** 😂\n-# Requested by {ctx.author.name}",
            "😂",
        ))

    @commands.command(name="tharki")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def tharki(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Tharkipan Meter",
            f"**Sala {person} to {pct}% Tharki Nikla** 😂\n-# Requested by {ctx.author.name}",
            "😏",
        ))

    @commands.command(name="cute")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def cute(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Cuteness Meter",
            f"**{person} is {pct}% Cute** 🥰\n-# Requested by {ctx.author.name}",
            "🥰",
        ))

    @commands.command(name="intelligence", aliases=["iq"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def intelligence(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 200)
        await ctx.reply(view=self._meter_view(
            "IQ Test",
            f"**{person} has an IQ of {pct}** 🧠\n-# Requested by {ctx.author.name}",
            "🧠",
        ))

    # ── gif ───────────────────────────────────────────────────────────

    @commands.command(name="gif")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def gif(self, ctx, *, search_query: str):
        nsfw_words = {
            "porn", "porno", "pornhub", "sex", "xxx", "nsfw",
            "nude", "nudes", "naked", "boobs", "ass", "hentai",
            "milf", "thighs", "erection", "cum", "pussy", "dick",
        }
        query_words = set(re.findall(r"[a-z0-9]+", search_query.lower()))
        is_nsfw_request = bool(query_words & nsfw_words) or "18+" in search_query
        if is_nsfw_request and not getattr(ctx.channel, "is_nsfw", lambda: False)():
            return await ctx.reply(
                view=_lv(
                    "### <:crossout:1575858163004088370> NSFW Only\n\n"
                    "> NSFW GIFs can only be requested in Age Restricted Channels.",
                    0xFF4444,
                )
            )

        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            gif_url = None

            if is_nsfw_request:
                try:
                    search_url = f"https://nsfwgify.com/?s={quote_plus(search_query)}"
                    async with session.get(search_url) as response:
                        if response.status == 200:
                            html = await response.text()
                            post_paths = list(dict.fromkeys(
                                re.findall(r'href=["\'](?:https://nsfwgify\.com)?(/gif/[^"\']+/?)["\']', html)
                            ))
                            random.shuffle(post_paths)
                            for post_path in post_paths[:8]:
                                post_url = f"https://nsfwgify.com{post_path}"
                                async with session.get(post_url) as post_response:
                                    if post_response.status == 200:
                                        post_html = await post_response.text()
                                        gif_matches = re.findall(
                                            r'https://cdn\.nsfwgify\.com/[^\s"\'<>]+\.gif',
                                            post_html,
                                        )
                                        if gif_matches:
                                            gif_url = gif_matches[0]
                                            break

                    if not gif_url:
                        async with session.get("https://nsfwgify.com/random/") as response:
                            if response.status == 200:
                                html = await response.text()
                                gif_matches = re.findall(
                                    r'https://cdn\.nsfwgify\.com/[^\s"\'<>]+\.gif',
                                    html,
                                )
                                if gif_matches:
                                    gif_url = gif_matches[0]
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    gif_url = None
            else:
                url = (
                    f"https://api.giphy.com/v1/gifs/search"
                    f"?api_key={self.giphy_token}&q={quote_plus(search_query)}"
                    "&limit=10&rating=g"
                )
                async with session.get(url) as response:
                    if response.status != 200:
                        return await ctx.reply(
                            view=_lv("### GIF service unavailable.", 0xFF4444)
                        )
                    data = await response.json(content_type=None)
                    results = data.get("data", [])
                    if results:
                        gif_url = random.choice(results)["images"]["original"]["url"]

            if gif_url:
                lv = LayoutView(timeout=None)
                lv.add_item(Container(
                    TextDisplay(f"### GIF for `{search_query}`"),
                    discord.ui.MediaGallery(
                        discord.MediaGalleryItem(media=gif_url)
                    ),
                    accent_color=ACCENT,
                ))
                await ctx.reply(view=lv)
            else:
                await ctx.reply(view=_lv("### No GIFs found.", 0xFF4444))

    # ── iplookup ──────────────────────────────────────────────────────

    @commands.command(name="iplookup", aliases=["ip"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def iplookup(self, ctx, *, ip):
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(f"http://ip-api.com/json/{ip}") as response:
                    data = await response.json()
                    if data.get("status") == "fail":
                        return await ctx.send(
                            view=_lv("### Failed\n\n> Could not retrieve IP data.", 0xFF4444)
                        )
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(
                            f"### IP Lookup — `{data.get('query')}`\n\n"
                            f"> **Location:** {data.get('city')}, {data.get('country')}\n"
                            f"> **ISP:** {data.get('isp')}\n"
                            f"> **Org:** {data.get('org')}\n"
                            f"> **Lat/Lon:** {data.get('lat')}, {data.get('lon')}\n"
                            f"> **Proxy/Hosting:** "
                            f"{data.get('proxy')}/{data.get('hosting')}\n\n"
                            f"-# Made by AxioN Development"
                        ),
                        accent_color=DARK,
                    ))
                    await ctx.reply(view=lv)
            except Exception as e:
                await ctx.send(view=_lv(f"### Error\n\n> `{e}`", 0xFF4444))

    # ── weather ───────────────────────────────────────────────────────

    @commands.command(name="weather")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def weather(self, ctx, *, city: str):
        api_key = "b81e2218c328686836ab6d9d31ce97d0"
        url     = f"http://api.openweathermap.org/data/2.5/weather?q={city}&APPID={api_key}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                data = await response.json()
                if data.get("cod") != "404":
                    temp_c = data["main"]["temp"] - 273.15
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(
                            f"### Weather in {city}\n\n"
                            f"> **Temperature:** {temp_c:.2f} °C\n"
                            f"> **Humidity:** {data['main']['humidity']}%\n\n"
                            f"-# Requested by {ctx.author}"
                        ),
                        accent_color=ACCENT,
                    ))
                    await ctx.reply(view=lv)
                else:
                    await ctx.reply(view=_lv("### City not found.", 0xFF4444))

    # ── fakeban ───────────────────────────────────────────────────────

    @commands.command(name="fakeban", aliases=["fban"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def fake_ban(self, ctx, user: discord.Member):
        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(
                f"### <:Lovebite_Tick:1575858735887159316> Successfully Banned!\n\n"
                f"> {user.mention} has been successfully banned.\n\n"
                f"-# Banned by {ctx.author}"
            ),
            accent_color=DARK,
        ))
        await ctx.reply(view=lv)

    # ── 8ball ─────────────────────────────────────────────────────────

    @commands.command(name="8ball")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def eight_ball(self, ctx, *, question: str = None):
        if not question:
            return await ctx.reply(view=_lv("### Ask a question!", 0xFF4444))
        async with aiohttp.ClientSession() as session:
            async with session.get("https://nekos.life/api/v2/8ball") as r:
                data = await r.json()
                lv = LayoutView(timeout=None)
                items = [TextDisplay(f"### 8Ball\n\n> **Q:** {question}\n> **A:** {data['response']}")]
                if "url" in data:
                    items.append(discord.ui.MediaGallery(
                        discord.MediaGalleryItem(media=data["url"])
                    ))
                lv.add_item(Container(*items, accent_color=DARK))
                await ctx.reply(view=lv)

    # ── tod ───────────────────────────────────────────────────────────

    @commands.command(name="tod", aliases=["truthordare"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def tod(self, ctx):
        await ctx.reply(view=_build_tod_picker())

    # ── truth ─────────────────────────────────────────────────────────

    @commands.command(name="truth", aliases=["t"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def truth(self, ctx):
        question = await _fetch_truth()
        await ctx.reply(view=_build_td_view("TRUTH", question, TRUTH_COL))

    # ── dare ──────────────────────────────────────────────────────────

    @commands.command(name="dare", aliases=["d"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def dare(self, ctx):
        question = await _fetch_dare()
        await ctx.reply(view=_build_td_view("DARE", question, DARE_COL))

    # ── translate ─────────────────────────────────────────────────────

    @commands.command(name="translate", aliases=["tl"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def translate_command(self, ctx, *, message: str = None):
        if not message and ctx.message.reference:
            try:
                replied = await ctx.channel.fetch_message(
                    ctx.message.reference.message_id
                )
                message = replied.content
            except Exception:
                pass

        if not message:
            return await ctx.reply(
                view=_lv(
                    "### <:crossout:1575858163004088370> Nothing to translate\n\n"
                    "> Provide text after the command **or** reply to a message.",
                    0xFF4444,
                )
            )

        try:
            translated = await _translate_to_english(message)
        except Exception as e:
            return await ctx.reply(
                view=_lv(f"### Translation failed\n\n> {str(e)[:300]}", 0xFF4444)
            )

        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(
                f"### Translation\n\n"
                f"> **Original:**\n> {message[:400]}\n\n"
                f"> **English:**\n> {translated[:400]}"
            ),
            accent_color=ACCENT,
        ))
        await ctx.reply(view=lv)


async def setup(bot):
    await bot.add_cog(Fun(bot))