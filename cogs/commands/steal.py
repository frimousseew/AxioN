import discord
from discord.ext import commands
from discord.ui import View
import aiohttp
from io import BytesIO
import re
from utils.Tools import *


class Steal(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.emoji_regex = re.compile(r'<(a?):([a-zA-Z0-9_]+):([0-9]+)>')
        self.session = aiohttp.ClientSession()
        self.tick  = "<:Lovebite_Tick:1575858735887159316>"
        self.cross = "<:hedwig_wrong:1575869075660214303>"

    def cog_unload(self):
        self.bot.loop.create_task(self.session.close())

    # ── Progress message ────────────────────────────────────────────────── #

    async def send_progress(self, ctx, current: int, total: int, name: str) -> discord.Message | None:
        """
        Send (first call) or edit (subsequent calls) a live progress embed.
        Returns the message object so callers can edit it later.
        """
        bar_filled  = "█" * current
        bar_empty   = "░" * (total - current)
        percent     = int((current / total) * 100)
        description = (
            f"<a:MekoLoading:1575872448988192768> **Processing steal `{current}/{total}`**\n"
            f"`{bar_filled}{bar_empty}` **{percent}%**\n"
            f"Currently: `{name}`"
        )
        embed = discord.Embed(description=description, color=0x2f3136)
        return await ctx.send(embed=embed)

    async def edit_progress(
        self,
        msg: discord.Message,
        current: int,
        total: int,
        name: str,
    ) -> None:
        bar_filled  = "█" * current
        bar_empty   = "░" * (total - current)
        percent     = int((current / total) * 100)
        description = (
            f"<a:MekoLoading:1575872448988192768> **Processing steal `{current}/{total}`**\n"
            f"`{bar_filled}{bar_empty}` **{percent}%**\n"
            f"Currently: `{name}`"
        )
        embed = discord.Embed(description=description, color=0x2f3136)
        try:
            await msg.edit(embed=embed)
        except discord.HTTPException:
            pass

    async def finish_progress(self, msg: discord.Message) -> None:
        """Replace the progress bar with a <:Lovebite_Tick:1575858735887159316> done state."""
        embed = discord.Embed(
            description="<:Lovebite_Tick:1575858735887159316> **Steal complete!**",
            color=0x2f3136,
        )
        try:
            await msg.edit(embed=embed)
        except discord.HTTPException:
            pass

    # ── Result summary ──────────────────────────────────────────────────── #

    async def send_result_embed(self, ctx, success_list, error_list):
        desc = ""
        if success_list:
            desc += f"{self.tick} **Successfully Stolen:**\n" + "\n".join(success_list) + "\n\n"
        if error_list:
            desc += f"{self.cross} **Error While Stealing:**\n" + "\n".join(error_list)
        if not desc:
            desc = f"{self.cross} Nothing was processed."
        embed = discord.Embed(description=desc, color=0x2f3136)
        await ctx.send(embed=embed)

    # ── Main command ────────────────────────────────────────────────────── #

    @commands.hybrid_command(
        name="steal",
        help="Steal emojis, stickers (Nitro), or images from a message",
        usage="steal <emojis/stickers>",
        aliases=["eadd"],
        with_app_command=True,
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    @commands.has_permissions(manage_emojis=True)
    async def steal(self, ctx, *, content: str = None):
        attachments  = []
        stickers     = []
        emojis_found = []

        target_message = ctx.message

        # 1. Handle replies
        if ctx.message.reference:
            target_message = await ctx.channel.fetch_message(
                ctx.message.reference.message_id
            )

        # 2. Extract items
        attachments  = [
            a for a in target_message.attachments
            if a.content_type and a.content_type.startswith("image")
        ]
        stickers     = target_message.stickers
        emojis_found = self.emoji_regex.findall(target_message.content)

        if content:
            for de in self.emoji_regex.findall(content):
                if de not in emojis_found:
                    emojis_found.append(de)

        # 3. Decide path
        total_items = len(attachments) + len(stickers) + len(emojis_found)

        if total_items == 0:
            return await ctx.send(
                embed=discord.Embed(
                    description=f"{self.cross} No stealable items found.",
                    color=0xEDE4DF,
                )
            )

        if total_items > 1:
            formatted_emojis = [f"<{a}:{b}:{c}>" for a, b, c in emojis_found]
            await self.create_buttons(ctx, attachments, stickers, formatted_emojis)
            return

        # Single item — with progress
        successes, errors = [], []

        if emojis_found:
            await self.process_multiple_emojis(
                ctx, emojis_found, successes, errors, show_progress=True
            )
        elif stickers:
            prog = await self.send_progress(ctx, 0, len(stickers), stickers[0].name)
            for i, s in enumerate(stickers, 1):
                await self.edit_progress(prog, i, len(stickers), s.name)
                await self.add_sticker(ctx, s.url, s.name, successes, errors)
            await self.finish_progress(prog)
        elif attachments:
            prog = await self.send_progress(ctx, 0, len(attachments), attachments[0].filename)
            for i, a in enumerate(attachments, 1):
                await self.edit_progress(prog, i, len(attachments), a.filename)
                is_animated = a.filename.lower().endswith(".gif")
                await self.add_emoji(
                    ctx, a.url, a.filename.split(".")[0], is_animated, successes, errors
                )
            await self.finish_progress(prog)

        await self.send_result_embed(ctx, successes, errors)

    # ── Processing helpers ──────────────────────────────────────────────── #

    async def process_multiple_emojis(
        self,
        ctx,
        emoji_matches,
        successes,
        errors,
        show_progress: bool = False,
        prog_msg: discord.Message | None = None,
        prog_offset: int = 0,
        prog_total:  int = 0,
    ):
        """
        Iterates through emoji matches and calls add_emoji for each.

        show_progress  – if True, creates / edits its own progress message.
        prog_msg       – pass an existing progress message to edit instead
                         (used by the buttons view where total spans multiple types).
        prog_offset    – starting index when combining with other item types.
        prog_total     – grand total when combining with other item types.
        """
        total   = prog_total or len(emoji_matches)
        offset  = prog_offset

        # Create a progress message if none was supplied
        if show_progress and prog_msg is None and emoji_matches:
            _, first_name, _ = emoji_matches[0]
            prog_msg = await self.send_progress(ctx, 0, total, first_name)

        for i, (animated_str, name, emoji_id) in enumerate(emoji_matches, 1):
            is_animated = animated_str == "a"
            ext = "gif" if is_animated else "png"
            url = f"https://cdn.discordapp.com/emojis/{emoji_id}.{ext}"

            if prog_msg:
                await self.edit_progress(prog_msg, offset + i, total, name)

            await self.add_emoji(ctx, url, name, is_animated, successes, errors)

        if show_progress and prog_msg:
            await self.finish_progress(prog_msg)

    async def add_emoji(self, ctx, url, name, animated, successes, errors):
        try:
            if not self.has_emoji_slot(ctx.guild, animated):
                errors.append(f"`{name}`: No slots left")
                return False
            async with self.session.get(url) as response:
                if response.status != 200:
                    errors.append(f"`{name}`: Download failed ({response.status})")
                    return False
                img = await response.read()
            new_emoji = await ctx.guild.create_custom_emoji(
                name=self.sanitize_name(name), image=img
            )
            successes.append(f"Emoji: {new_emoji}")
            return True
        except Exception as e:
            errors.append(f"`{name}`: {e}")
            return False

    async def add_sticker(self, ctx, url, name, successes, errors):
        try:
            if len(ctx.guild.stickers) >= self.get_max_sticker_count(ctx.guild):
                errors.append(f"Sticker `{name}`: No slots left")
                return
            async with self.session.get(url) as response:
                if response.status != 200:
                    errors.append(f"Sticker `{name}`: Download failed ({response.status})")
                    return
                img_data = await response.read()
            img = BytesIO(img_data)
            await ctx.guild.create_sticker(
                name=self.sanitize_name(name),
                description="Stolen Sticker",
                file=discord.File(img, filename="sticker.png"),
                emoji="⭐",
            )
            successes.append(f"Sticker: `{name}`")
        except Exception as e:
            errors.append(f"Sticker `{name}`: {e}")

    # ── Utilities ───────────────────────────────────────────────────────── #

    def sanitize_name(self, name):
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", name)
        sanitized = sanitized[:32]
        return sanitized if len(sanitized) >= 2 else f"{sanitized}_emoji"

    def has_emoji_slot(self, guild, animated):
        max_normal, max_animated = self.get_max_emoji_count(guild)
        current_normal   = sum(1 for e in guild.emojis if not e.animated)
        current_animated = sum(1 for e in guild.emojis if e.animated)
        return current_animated < max_animated if animated else current_normal < max_normal

    def get_max_emoji_count(self, guild):
        slots = {0: 50, 1: 100, 2: 150, 3: 250}
        val = slots.get(guild.premium_tier, 50)
        return val, val

    def get_max_sticker_count(self, guild):
        return {0: 5, 1: 15, 2: 30, 3: 60}.get(guild.premium_tier, 5)

    # ── Multi-item button view ───────────────────────────────────────────── #

    async def create_buttons(self, ctx, attachments, stickers, emojis):
        cog_ref = self

        class StealView(View):
            def __init__(self):
                super().__init__(timeout=60)

            @discord.ui.button(label="Steal as Emoji", style=discord.ButtonStyle.primary)
            async def steal_as_emoji(
                self, interaction: discord.Interaction, button: discord.ui.Button
            ):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        "This isn't your interaction.", ephemeral=True
                    )

                await interaction.response.defer()
                await interaction.edit_original_response(view=None)
                self.stop()

                successes, errors = [], []

                # Build a unified list so we can show one clean X/total counter
                emoji_matches = cog_ref.emoji_regex.findall(" ".join(emojis))
                sticker_items = [(s.url, s.name, False) for s in stickers]
                attach_items  = [
                    (a.url, a.filename.split(".")[0], a.filename.lower().endswith(".gif"))
                    for a in attachments
                ]
                grand_total = len(emoji_matches) + len(sticker_items) + len(attach_items)
                offset      = 0

                # Start progress with first item name
                first_name = (
                    emoji_matches[0][1]  if emoji_matches  else
                    sticker_items[0][1]  if sticker_items  else
                    attach_items[0][1]
                )
                prog = await cog_ref.send_progress(ctx, 0, grand_total, first_name)

                # Emojis
                for i, (animated_str, name, emoji_id) in enumerate(emoji_matches, 1):
                    is_animated = animated_str == "a"
                    ext = "gif" if is_animated else "png"
                    url = f"https://cdn.discordapp.com/emojis/{emoji_id}.{ext}"
                    await cog_ref.edit_progress(prog, offset + i, grand_total, name)
                    await cog_ref.add_emoji(ctx, url, name, is_animated, successes, errors)
                offset += len(emoji_matches)

                # Stickers → emoji conversion
                for i, (url, name, _) in enumerate(sticker_items, 1):
                    await cog_ref.edit_progress(prog, offset + i, grand_total, name)
                    await cog_ref.add_emoji(ctx, url, name, False, successes, errors)
                offset += len(sticker_items)

                # Attachments
                for i, (url, name, is_animated) in enumerate(attach_items, 1):
                    await cog_ref.edit_progress(prog, offset + i, grand_total, name)
                    await cog_ref.add_emoji(ctx, url, name, is_animated, successes, errors)

                await cog_ref.finish_progress(prog)
                await cog_ref.send_result_embed(ctx, successes, errors)

            @discord.ui.button(label="Steal as Sticker", style=discord.ButtonStyle.success)
            async def steal_as_sticker(
                self, interaction: discord.Interaction, button: discord.ui.Button
            ):
                if interaction.user.id != ctx.author.id:
                    return await interaction.response.send_message(
                        "This isn't your interaction.", ephemeral=True
                    )

                await interaction.response.defer()
                await interaction.edit_original_response(view=None)
                self.stop()

                successes, errors = [], []

                sticker_items = [(s.url, s.name) for s in stickers]
                emoji_sticker_items = []
                for e in emojis:
                    match = cog_ref.emoji_regex.search(e)
                    if match:
                        url  = f"https://cdn.discordapp.com/emojis/{match.group(3)}.png"
                        name = match.group(2)
                        emoji_sticker_items.append((url, name))

                all_items   = sticker_items + emoji_sticker_items
                grand_total = len(all_items)

                if grand_total == 0:
                    return await cog_ref.send_result_embed(ctx, [], ["No stealable sticker items found."])

                prog = await cog_ref.send_progress(ctx, 0, grand_total, all_items[0][1])

                for i, (url, name) in enumerate(all_items, 1):
                    await cog_ref.edit_progress(prog, i, grand_total, name)
                    await cog_ref.add_sticker(ctx, url, name, successes, errors)

                await cog_ref.finish_progress(prog)
                await cog_ref.send_result_embed(ctx, successes, errors)

        embed = discord.Embed(
            title="Steal Items",
            description=(
                f"Found **{len(emojis)}** emoji(s), "
                f"**{len(stickers)}** sticker(s), and "
                f"**{len(attachments)}** image(s).\n"
                f"Choose how you want to steal them:"
            ),
            color=0x2f3136,
        )
        await ctx.send(embed=embed, view=StealView())


async def setup(bot):
    await bot.add_cog(Steal(bot))