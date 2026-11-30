import discord
from discord.ext import commands
from discord.http import Route
from utils.Tools import *

IS_COMPONENTS_V2 = 1 << 15


# ─────────────────────────────────────────────────────────────────────────────
# Payload builders
# ─────────────────────────────────────────────────────────────────────────────

def _success(description: str, footer: str) -> dict:
    return {
        "flags": IS_COMPONENTS_V2,
        "components": [{
            "type": 17,
            "accent_color": 0x2ecc71,
            "components": [
                {"type": 10, "content": "### <:Lovebite_Tick:1575858735887159316>  Success"},
                {"type": 14, "spacing": 1},
                {"type": 10, "content": description},
                {"type": 14, "spacing": 1},
                {"type": 10, "content": f"-# Requested by {footer}"}
            ]
        }]
    }


def _error(description: str, footer: str) -> dict:
    return {
        "flags": IS_COMPONENTS_V2,
        "components": [{
            "type": 17,
            "accent_color": 0xe74c3c,
            "components": [
                {"type": 10, "content": "### <:hedwig_wrong:1575869075660214303>  Error"},
                {"type": 14, "spacing": 1},
                {"type": 10, "content": description},
                {"type": 14, "spacing": 1},
                {"type": 10, "content": f"-# Requested by {footer}"}
            ]
        }]
    }


async def _reply(bot, ctx: commands.Context, payload: dict) -> None:
    """Send a Components V2 reply to the invoking message."""
    payload = {**payload, "message_reference": {"message_id": ctx.message.id}}
    route = Route("POST", "/channels/{channel_id}/messages", channel_id=ctx.channel.id)
    await bot.http.request(route, json=payload)


# ─────────────────────────────────────────────────────────────────────────────
# Cog
# ─────────────────────────────────────────────────────────────────────────────

class Voice(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ── Group ─────────────────────────────────────────────────────────────────

    @commands.group(name="voice", invoke_without_command=True, aliases=["vc"])
    @blacklist_check()
    @ignore_check()
    async def vc(self, ctx: commands.Context):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    # ── kick ──────────────────────────────────────────────────────────────────

    @vc.command(name="kick",
                help="Removes a user from the voice channel.",
                usage="voice kick <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _kick(self, ctx, *, member: discord.Member):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        ch = member.voice.channel.mention
        await member.edit(voice_channel=None, reason=f"Disconnected by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been disconnected from {ch}.", foot
        ))

    # ── kickall ───────────────────────────────────────────────────────────────

    @vc.command(name="kickall",
                help="Disconnect all members from your voice channel.",
                usage="voice kickall")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _kickall(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch    = ctx.author.voice.channel.mention
        count = 0
        for member in ctx.author.voice.channel.members:
            await member.edit(voice_channel=None, reason=f"Disconnect all by {ctx.author}")
            count += 1
        await _reply(self.bot, ctx, _success(
            f"Disconnected **{count}** member(s) from {ch}.", foot
        ))

    # ── mute ──────────────────────────────────────────────────────────────────

    @vc.command(name="mute",
                help="Server-mute a member in a voice channel.",
                usage="voice mute <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_guild_permissions(mute_members=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _mute(self, ctx, *, member: discord.Member):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if member.voice.mute:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already muted in the voice channel.", foot
            ))
        await member.edit(mute=True, reason=f"Muted by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been muted in {member.voice.channel.mention}.", foot
        ))

    # ── unmute ────────────────────────────────────────────────────────────────

    @vc.command(name="unmute",
                help="Unmute a member in the voice channel.",
                usage="voice unmute <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_guild_permissions(mute_members=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _unmute(self, ctx, *, member: discord.Member):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if not member.voice.mute:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already unmuted in the voice channel.", foot
            ))
        ch = member.voice.channel.mention
        await member.edit(mute=False, reason=f"Unmuted by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been unmuted in {ch}.", foot
        ))

    # ── muteall ───────────────────────────────────────────────────────────────

    @vc.command(name="muteall",
                help="Mute all members in your voice channel.",
                usage="voice muteall")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _muteall(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch, count = ctx.author.voice.channel.mention, 0
        for member in ctx.author.voice.channel.members:
            if not member.voice.mute:
                await member.edit(mute=True, reason=f"Mute all by {ctx.author}")
                count += 1
        await _reply(self.bot, ctx, _success(
            f"Muted **{count}** member(s) in {ch}.", foot
        ))

    # ── unmuteall ─────────────────────────────────────────────────────────────

    @vc.command(name="unmuteall",
                help="Unmute all members in your voice channel.",
                usage="voice unmuteall")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _unmuteall(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch, count = ctx.author.voice.channel.mention, 0
        for member in ctx.author.voice.channel.members:
            if member.voice.mute:
                await member.edit(mute=False, reason=f"Unmute all by {ctx.author}")
                count += 1
        await _reply(self.bot, ctx, _success(
            f"Unmuted **{count}** member(s) in {ch}.", foot
        ))

    # ── deafen ────────────────────────────────────────────────────────────────

    @vc.command(name="deafen",
                help="Server-deafen a member in a voice channel.",
                usage="voice deafen <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_guild_permissions(deafen_members=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _deafen(self, ctx, *, member: discord.Member):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if member.voice.deaf:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already deafened in the voice channel.", foot
            ))
        ch = member.voice.channel.mention
        await member.edit(deafen=True, reason=f"Deafened by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been deafened in {ch}.", foot
        ))

    # ── undeafen ──────────────────────────────────────────────────────────────

    @vc.command(name="undeafen",
                help="Undeafen a member in a voice channel.",
                usage="voice undeafen <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_guild_permissions(deafen_members=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _undeafen(self, ctx, *, member: discord.Member):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if not member.voice.deaf:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already undeafened in the voice channel.", foot
            ))
        ch = member.voice.channel.mention
        await member.edit(deafen=False, reason=f"Undeafened by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been undeafened in {ch}.", foot
        ))

    # ── deafenall ─────────────────────────────────────────────────────────────

    @vc.command(name="deafenall",
                help="Deafen all members in your voice channel.",
                usage="voice deafenall")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _deafenall(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch, count = ctx.author.voice.channel.mention, 0
        for member in ctx.author.voice.channel.members:
            if not member.voice.deaf:
                await member.edit(deafen=True, reason=f"Deafen all by {ctx.author}")
                count += 1
        await _reply(self.bot, ctx, _success(
            f"Deafened **{count}** member(s) in {ch}.", foot
        ))

    # ── undeafenall ───────────────────────────────────────────────────────────

    @vc.command(name="undeafenall",
                help="Undeafen all members in your voice channel.",
                usage="voice undeafenall")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _undeafenall(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch, count = ctx.author.voice.channel.mention, 0
        for member in ctx.author.voice.channel.members:
            if member.voice.deaf:
                await member.edit(deafen=False, reason=f"Undeafen all by {ctx.author}")
                count += 1
        await _reply(self.bot, ctx, _success(
            f"Undeafened **{count}** member(s) in {ch}.", foot
        ))

    # ── move ──────────────────────────────────────────────────────────────────

    @vc.command(name="move",
                help="Move a member to a different voice channel.",
                usage="voice move <member> <channel>")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _move(self, ctx, member: discord.Member, channel: discord.VoiceChannel):
        foot = str(ctx.author)
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if channel == member.voice.channel:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already in {channel.mention}.", foot
            ))
        await member.edit(voice_channel=channel, reason=f"Moved by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been moved to {channel.mention}.", foot
        ))

    # ── moveall ───────────────────────────────────────────────────────────────

    @vc.command(name="moveall",
                help="Move all members from your voice channel to another.",
                usage="voice moveall <channel>")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _moveall(self, ctx, *, channel: discord.VoiceChannel):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch, count = ctx.author.voice.channel.mention, 0
        try:
            for member in ctx.author.voice.channel.members:
                await member.edit(voice_channel=channel, reason=f"Move all by {ctx.author}")
                count += 1
            await _reply(self.bot, ctx, _success(
                f"Moved **{count}** member(s) from {ch} to {channel.mention}.", foot
            ))
        except Exception:
            await _reply(self.bot, ctx, _error("Invalid voice channel provided.", foot))

    # ── pull ──────────────────────────────────────────────────────────────────

    @vc.command(name="pull",
                help="Pull a member into your voice channel.",
                usage="voice pull <member>")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _pull(self, ctx, member: discord.Member):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        if member.voice is None:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is not connected to any voice channel.", foot
            ))
        if member.voice.channel == ctx.author.voice.channel:
            return await _reply(self.bot, ctx, _error(
                f"{member.mention} is already in your voice channel.", foot
            ))
        await member.edit(voice_channel=ctx.author.voice.channel, reason=f"Pulled by {ctx.author}")
        await _reply(self.bot, ctx, _success(
            f"{member.mention} has been pulled to {ctx.author.voice.channel.mention}.", foot
        ))

    # ── pullall ───────────────────────────────────────────────────────────────

    @vc.command(name="pullall",
                help="Pull all members from every voice channel into a specified one.",
                usage="voice pullall <channel>")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(administrator=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _pullall(self, ctx, *, channel: discord.VoiceChannel):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        count = 0
        for vc in ctx.guild.voice_channels:
            for member in vc.members:
                if member != ctx.author:
                    try:
                        await member.edit(voice_channel=channel, reason=f"Pull all by {ctx.author}")
                        count += 1
                    except Exception:
                        pass
        await _reply(self.bot, ctx, _success(
            f"Pulled **{count}** member(s) into {channel.mention}.", foot
        ))

    # ── lock ──────────────────────────────────────────────────────────────────

    @vc.command(name="lock",
                help="Lock your voice channel so no one can join.",
                usage="voice lock")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _lock(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch = ctx.author.voice.channel
        await ch.set_permissions(ctx.guild.default_role, connect=False, reason=f"Locked by {ctx.author}")
        await _reply(self.bot, ctx, _success(f"{ch.mention} has been locked.", foot))

    # ── unlock ────────────────────────────────────────────────────────────────

    @vc.command(name="unlock",
                help="Unlock your voice channel so anyone can join.",
                usage="voice unlock")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _unlock(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch = ctx.author.voice.channel
        await ch.set_permissions(ctx.guild.default_role, connect=True, reason=f"Unlocked by {ctx.author}")
        await _reply(self.bot, ctx, _success(f"{ch.mention} has been unlocked.", foot))

    # ── private ───────────────────────────────────────────────────────────────

    @vc.command(name="private",
                help="Make your voice channel invisible and unjonable.",
                usage="voice private")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _private(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch = ctx.author.voice.channel
        await ch.set_permissions(ctx.guild.default_role, connect=False, view_channel=False,
                                 reason=f"Made private by {ctx.author}")
        await _reply(self.bot, ctx, _success(f"{ch.mention} has been made private.", foot))

    # ── unprivate ─────────────────────────────────────────────────────────────

    @vc.command(name="unprivate",
                help="Make your voice channel public again.",
                usage="voice unprivate")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_roles=True)
    @commands.bot_has_permissions(manage_roles=True)
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    async def _unprivate(self, ctx):
        foot = str(ctx.author)
        if ctx.author.voice is None:
            return await _reply(self.bot, ctx, _error(
                "You are not connected to any voice channel.", foot
            ))
        ch = ctx.author.voice.channel
        await ch.set_permissions(ctx.guild.default_role, connect=True, view_channel=True,
                                 reason=f"Made public by {ctx.author}")
        await _reply(self.bot, ctx, _success(f"{ch.mention} has been made public.", foot))


async def setup(bot):
    await bot.add_cog(Voice(bot))