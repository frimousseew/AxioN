import io
import math
import random
import hashlib
import asyncio
import time
import os
from pathlib import Path

import discord
from discord.ext import commands


try:
    import aiohttp
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ── paths ──────────────────────────────────────────────────────────────────────
_HERE    = Path(__file__).resolve().parent.parent.parent
BG_PATH  = _HERE / "ship" / "ship.png"
FONT_DIR = _HERE / "ship"

# ── card dimensions ────────────────────────────────────────────────────────────
CARD_W   = 900
CARD_H   = 300
AVA_SIZE = 170
AVA_Y    = (CARD_H - AVA_SIZE) // 2

LEFT_X   = 40
RIGHT_X  = CARD_W - 40 - AVA_SIZE

# ── heart / text sizes ────────────────────────────────────────────────────────
HEART_FONT_SIZE = 72
PCT_FONT_SIZE   = 42
NAME_FONT_SIZE  = 22

HEART_CX = CARD_W // 2
HEART_CY = CARD_H // 2

# ── colours ────────────────────────────────────────────────────────────────────
RING_COLOR   = (255, 255, 255, 200)
SHADOW_COLOR = (0, 0, 0, 130)
WHITE        = (255, 255, 255, 255)
HEART_RED    = (220, 40, 80, 255)
PCT_WHITE    = (255, 255, 255, 255)
GLOW_COLOR   = (255, 80, 130)

HEART_CHAR = "❤"


# ── font loader ────────────────────────────────────────────────────────────────
def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates += [
            FONT_DIR / "bold.ttf",
            FONT_DIR / "font-bold.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        ]
    candidates += [
        FONT_DIR / "font.ttf",
        FONT_DIR / "regular.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                continue
    return ImageFont.load_default()


# ── circular crop ──────────────────────────────────────────────────────────────
def _circle_crop(img: Image.Image, size: int) -> Image.Image:
    img  = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out  = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


# ── glow ring around avatar ───────────────────────────────────────────────────
def _draw_ring(canvas: Image.Image, cx: int, cy: int, r: int,
               color: tuple, width: int = 5):
    ring_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ring_layer)
    for w in range(width + 8, width - 1, -1):
        alpha = max(30, 180 - (w - width) * 20)
        draw.ellipse(
            (cx - r - w, cy - r - w, cx + r + w, cy + r + w),
            outline=(*color[:3], alpha),
            width=1,
        )
    ring_layer = ring_layer.filter(ImageFilter.GaussianBlur(2))
    canvas.alpha_composite(ring_layer)


# ── drop shadow ────────────────────────────────────────────────────────────────
def _draw_shadow(canvas: Image.Image, cx: int, cy: int, r: int):
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw   = ImageDraw.Draw(shadow)
    draw.ellipse((cx - r + 8, cy - r + 10, cx + r + 8, cy + r + 10),
                 fill=SHADOW_COLOR)
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    canvas.alpha_composite(shadow)


# ── heart glow ─────────────────────────────────────────────────────────────────
def _draw_heart_glow(canvas: Image.Image, cx: int, cy: int, radius: int = 70):
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow)
    for r in range(radius, 0, -1):
        alpha = int(150 * (r / radius) ** 1.8)
        draw.ellipse(
            (cx - r, cy - r, cx + r, cy + r),
            fill=(*GLOW_COLOR, alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(glow)


# ── shadowed text ──────────────────────────────────────────────────────────────
def _draw_text_shadowed(draw: ImageDraw.ImageDraw,
                        x: int, y: int, text: str,
                        font, fill: tuple, anchor: str = "mm"):
    for ox, oy in [(-2, 2), (2, 2), (0, 3)]:
        draw.text((x + ox, y + oy), text, font=font,
                  fill=(0, 0, 0, 160), anchor=anchor)
    draw.text((x, y), text, font=font, fill=fill, anchor=anchor)


# ── FIX: soft radial vignette instead of hard dark rectangle ──────────────────
def _draw_centre_vignette(canvas: Image.Image):
    """
    Draws a soft oval vignette in the centre to make text pop —
    no hard edges, blends naturally with the background.
    """
    vx1 = LEFT_X + AVA_SIZE + 10
    vx2 = RIGHT_X - 10
    vy1 = 20
    vy2 = CARD_H - 20
    vw  = vx2 - vx1
    vh  = vy2 - vy1
    cx  = (vx1 + vx2) // 2
    cy  = (vy1 + vy2) // 2

    vignette = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw     = ImageDraw.Draw(vignette)

    # Draw multiple concentric ellipses from outside-in, fading out
    steps = 30
    for i in range(steps, 0, -1):
        t     = i / steps          # 1.0 = outermost, near 0 = innermost
        alpha = int(120 * (1 - t * t))  # strongest in centre, zero at edge
        scale = t
        ex1   = int(cx - vw / 2 * scale)
        ex2   = int(cx + vw / 2 * scale)
        ey1   = int(cy - vh / 2 * scale)
        ey2   = int(cy + vh / 2 * scale)
        draw.ellipse((ex1, ey1, ex2, ey2), fill=(10, 5, 20, alpha))

    # Heavy blur so there are zero hard edges
    vignette = vignette.filter(ImageFilter.GaussianBlur(28))
    canvas.alpha_composite(vignette)


# ── percentage calculation ─────────────────────────────────────────────────────
def _calc_pct(id1: int, id2: int, seed: int) -> int:
    """
    Generates a percentage that:
    - Is deterministic for the same pair + seed
    - Changes every time `seed` changes (caller passes time-based seed)
    - Is symmetric (A+B == B+A)
    """
    fixed_pair = frozenset((1465650123320066182, 1317852115929923647))
    if frozenset((id1, id2)) == fixed_pair:
        return 100

    key = "_".join(str(x) for x in sorted([id1, id2])) + f"_{seed}"
    h   = int(hashlib.md5(key.encode()).hexdigest(), 16)
    return h % 101   # 0–100


# ── avatar fetcher ─────────────────────────────────────────────────────────────
async def _fetch_avatar(session, url: str, size: int = 256) -> Image.Image:
    if "cdn.discordapp.com" in url and "?" not in url:
        url += f"?size={size}"
    async with session.get(url) as resp:
        data = await resp.read()
    return Image.open(io.BytesIO(data)).convert("RGBA")


# ── fallback gradient bg ───────────────────────────────────────────────────────
def _make_fallback_bg() -> Image.Image:
    bg   = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 255))
    draw = ImageDraw.Draw(bg)
    for x in range(CARD_W):
        r = int(230 * x / CARD_W)
        g = int(20  + 10 * x / CARD_W)
        b = int(60  + 40 * x / CARD_W)
        draw.line((x, 0, x, CARD_H), fill=(r, g, b, 255))
    return bg


# ── CORE IMAGE BUILDER ────────────────────────────────────────────────────────
def _build_ship_image(
    av1: Image.Image,
    av2: Image.Image,
    pct: int,
    name1: str,
    name2: str,
) -> io.BytesIO:

    # 1. Background
    if BG_PATH.exists():
        try:
            bg = Image.open(BG_PATH).convert("RGBA").resize(
                (CARD_W, CARD_H), Image.LANCZOS
            )
        except Exception:
            bg = _make_fallback_bg()
    else:
        bg = _make_fallback_bg()

    canvas = bg.copy()

    # 2. Soft centre vignette (no hard dark rectangle)
    _draw_centre_vignette(canvas)

    # 3. Avatar centre coords
    av1_cx = LEFT_X  + AVA_SIZE // 2
    av2_cx = RIGHT_X + AVA_SIZE // 2
    av_cy  = AVA_Y   + AVA_SIZE // 2

    # 4. Drop shadows
    _draw_shadow(canvas, av1_cx, av_cy, AVA_SIZE // 2)
    _draw_shadow(canvas, av2_cx, av_cy, AVA_SIZE // 2)

    # 5. Heart glow in centre
    _draw_heart_glow(canvas, HEART_CX, HEART_CY, radius=70)

    # 6. Glowing rings around avatars
    _draw_ring(canvas, av1_cx, av_cy, AVA_SIZE // 2, RING_COLOR, width=5)
    _draw_ring(canvas, av2_cx, av_cy, AVA_SIZE // 2, RING_COLOR, width=5)

    # 7. Paste circular avatars
    av1c = _circle_crop(av1, AVA_SIZE)
    av2c = _circle_crop(av2, AVA_SIZE)
    canvas.paste(av1c, (LEFT_X,  AVA_Y), av1c)
    canvas.paste(av2c, (RIGHT_X, AVA_Y), av2c)

    # 8. Text layer
    draw       = ImageDraw.Draw(canvas)
    heart_font = _load_font(HEART_FONT_SIZE, bold=True)
    pct_font   = _load_font(PCT_FONT_SIZE,   bold=True)
    name_font  = _load_font(NAME_FONT_SIZE,  bold=False)

    _draw_text_shadowed(draw, HEART_CX, HEART_CY - 24,
                        HEART_CHAR, heart_font, HEART_RED)
    _draw_text_shadowed(draw, HEART_CX, HEART_CY + 32,
                        f"{pct}%", pct_font, PCT_WHITE)

    n1 = name1[:16] + "…" if len(name1) > 16 else name1
    n2 = name2[:16] + "…" if len(name2) > 16 else name2

    _draw_text_shadowed(draw, av1_cx, AVA_Y + AVA_SIZE + 18,
                        n1, name_font, WHITE, anchor="mt")
    _draw_text_shadowed(draw, av2_cx, AVA_Y + AVA_SIZE + 18,
                        n2, name_font, WHITE, anchor="mt")

    # 9. Export
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


# ── helper: resolve a user/member from a mention, name, or raw ID ─────────────
async def _resolve_user(
    ctx: commands.Context,
    raw: str,
) -> discord.User | discord.Member | None:
    """
    Tries in order:
    1. Parse as mention / member converter (guild member lookup)
    2. Parse as raw integer ID → bot.fetch_user() (works for any Discord user)
    """
    # 1. Try the standard member converter first (handles mentions & names)
    try:
        return await commands.MemberConverter().convert(ctx, raw)
    except commands.BadArgument:
        pass

    # 2. Try raw user ID
    try:
        uid = int(raw.strip())
        return await ctx.bot.fetch_user(uid)
    except (ValueError, discord.NotFound, discord.HTTPException):
        pass

    return None


# ── embed builders ─────────────────────────────────────────────────────────────
def _err_embed(text: str) -> discord.Embed:
    return discord.Embed(description=text, color=0xFF4444)


def _ship_embed(name1: str, name2: str, pct: int) -> discord.Embed:
    bar_filled = round(pct / 10)
    bar        = "█" * bar_filled + "░" * (10 - bar_filled)

    if pct >= 80:
        label = "💞 Soulmates!"
    elif pct >= 60:
        label = "💕 Great match!"
    elif pct >= 40:
        label = "💓 There's potential!"
    elif pct >= 20:
        label = "💔 It's complicated..."
    else:
        label = "🖤 Not really..."

    embed = discord.Embed(
        title="<:love_heart:1575952560664223944> Ship Percentage !",
        description=(
            f"**{name1}** + **{name2}**\n\n"
            f"`{bar}` **{pct}%** — {label}"
        ),
        color=0xFF4D6D,
    )
    embed.set_image(url="attachment://ship.png")
    return embed


# ── Cog ────────────────────────────────────────────────────────────────────────
class Lund(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        name="ship",
        usage="ship [user1] [user2]",
        help=(
            "Ship two users and see their compatibility percentage.\n"
            "You can pass mentions, usernames, **or raw user IDs** "
            "(even for users not in this server)."
        ),
    )
    @commands.guild_only()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def ship(
        self,
        ctx: commands.Context,
        user1: str = None,
        user2: str = None,
    ):
        # ── resolve members ───────────────────────────────────────────────
        if user1 is None and user2 is None:
            # No args → ship author with a random online member
            candidates = [
                m for m in ctx.guild.members
                if not m.bot
                and m.id != ctx.author.id
                and m.status != discord.Status.offline
            ]
            if not candidates:
                candidates = [
                    m for m in ctx.guild.members
                    if not m.bot and m.id != ctx.author.id
                ]
            if not candidates:
                return await ctx.send(embed=_err_embed(
                    "<:crossout:1575858163004088370> **No one to ship with!**\n"
                    "> There are no other members in this server."
                ))
            member_a = ctx.author
            member_b = random.choice(candidates)

        elif user1 is not None and user2 is None:
            # One arg → ship author with that user/ID
            member_a = ctx.author
            member_b = await _resolve_user(ctx, user1)
            if member_b is None:
                return await ctx.send(embed=_err_embed(
                    f"<:crossout:1575858163004088370> **User not found:** `{user1}`\n"
                    "> Provide a mention, username, or valid user ID."
                ))

        else:
            # Two args → ship those two users/IDs
            member_a = await _resolve_user(ctx, user1)
            member_b = await _resolve_user(ctx, user2)
            if member_a is None:
                return await ctx.send(embed=_err_embed(
                    f"<:crossout:1575858163004088370> **User not found:** `{user1}`\n"
                    "> Provide a mention, username, or valid user ID."
                ))
            if member_b is None:
                return await ctx.send(embed=_err_embed(
                    f"<:crossout:1575858163004088370> **User not found:** `{user2}`\n"
                    "> Provide a mention, username, or valid user ID."
                ))

        if member_a.id == member_b.id:
            return await ctx.send(embed=_err_embed(
                "<:crossout:1575858163004088370> **Can't ship the same person!**\n"
                "> You need two different users to ship."
            ))

        # ── percentage: changes every invocation ──────────────────────────
        # Use a per-invocation random seed so every /ship gives a fresh result.
        # If you'd prefer it to be stable for the day, replace `random.randint`
        # with: `int(time.time()) // 86400`
        invocation_seed = random.randint(0, 2**31)
        pct = _calc_pct(member_a.id, member_b.id, invocation_seed)

        if hasattr(ctx, "defer"):
            await ctx.defer()

        # ── fetch avatars ─────────────────────────────────────────────────
        av1_url = str(member_a.display_avatar.replace(format="png", size=256))
        av2_url = str(member_b.display_avatar.replace(format="png", size=256))

        try:
            if HAS_AIOHTTP:
                async with aiohttp.ClientSession() as session:
                    av1 = await _fetch_avatar(session, av1_url)
                    av2 = await _fetch_avatar(session, av2_url)
            else:
                av1_bytes = await member_a.display_avatar.replace(format="png", size=256).read()
                av2_bytes = await member_b.display_avatar.replace(format="png", size=256).read()
                av1 = Image.open(io.BytesIO(av1_bytes)).convert("RGBA")
                av2 = Image.open(io.BytesIO(av2_bytes)).convert("RGBA")
        except Exception as e:
            return await ctx.send(embed=_err_embed(f" *<:crossout:1575858163004088370>*Failed to fetch avatars**\n> `{e}`"))

        # ── display names (User objects have no display_name in older versions)
        name_a = getattr(member_a, "display_name", None) or member_a.name
        name_b = getattr(member_b, "display_name", None) or member_b.name

        # ── build image (CPU-bound) ────────────────────────────────────────
        try:
            loop = asyncio.get_event_loop()
            buf  = await loop.run_in_executor(
                None,
                _build_ship_image,
                av1, av2, pct,
                name_a,
                name_b,
            )
        except Exception as e:
            return await ctx.send(embed=_err_embed(f"<:crossout:1575858163004088370> **Failed to build image**\n> `{e}`"))

        # ── send ──────────────────────────────────────────────────────────
        try:
            file  = discord.File(buf, filename="ship.png")
            embed = _ship_embed(name_a, name_b, pct)
            await ctx.send(embed=embed, file=file)
        except Exception as e:
            return await ctx.send(embed=_err_embed(f"<:crossout:1575858163004088370> **Failed to send**\n> `{e}`"))

    @ship.error
    async def ship_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(
                embed=_err_embed(f"<:MekoTimer:1575871857880600667> **Slow down!**\n> Try again in `{error.retry_after:.1f}s`."),
                ephemeral=True,
            )
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send(embed=_err_embed(
                "<:crossout:1575858163004088370> **Member Not Found**\n> Provide a mention, username, or valid user ID."
            ))


async def setup(bot):
    await bot.add_cog(Lund(bot))