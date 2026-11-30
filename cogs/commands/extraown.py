import discord
from discord.ext import commands
from discord.ui import LayoutView, Container, TextDisplay, Separator
import aiosqlite
from utils.Tools import *

# ── Helpers ───────────────────────────────────────────────────────────────────

def _lv(text: str, accent: int = 0x000000) -> LayoutView:
    v = LayoutView(timeout=30)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v

def _confirm_lv(text: str, author_id: int) -> tuple[LayoutView, "ConfirmView"]:
    """Returns (LayoutView, ConfirmView) — the view is embedded inside the layout."""
    cv = ConfirmView(author_id)
    lv = LayoutView(timeout=60)
    yes_btn = discord.ui.Button(label="Confirm", style=discord.ButtonStyle.success, custom_id="cv_yes")
    no_btn  = discord.ui.Button(label="Cancel",  style=discord.ButtonStyle.danger,  custom_id="cv_no")

    async def yes_cb(i: discord.Interaction):
        if i.user.id != author_id:
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Not for you.", 0xFF4444), ephemeral=True)
        cv.value = True
        cv.stop()
        await i.response.defer()

    async def no_cb(i: discord.Interaction):
        if i.user.id != author_id:
            return await i.response.send_message(
                view=_lv("### <:crossout:1575858163004088370> Not for you.", 0xFF4444), ephemeral=True)
        cv.value = False
        cv.stop()
        await i.response.defer()

    yes_btn.callback = yes_cb
    no_btn.callback  = no_cb
    lv.add_item(Container(
        TextDisplay(text),
        Separator(),
        discord.ui.ActionRow(yes_btn, no_btn),
        accent_color=0x000000,
    ))
    return lv, cv


class ConfirmView(discord.ui.View):
    """Bare view used only for .wait() — buttons live inside the LayoutView Container."""
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.value     = None


# ── Cog ───────────────────────────────────────────────────────────────────────

class Extraowner(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        self.db = await aiosqlite.connect('db/anti.db')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS extraowners (
                guild_id INTEGER PRIMARY KEY,
                owner_id INTEGER
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS trusted (
                guild_id INTEGER,
                user_id  INTEGER,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')
        await self.db.commit()

    # ── extraowner ────────────────────────────────────────────────────────────

    @commands.hybrid_command(name='extraowner', aliases=["owner"],
                             help="Adds Extraowner to the server")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def extraowner(self, ctx, option: str = None, user: discord.Member = None):
        guild_id = ctx.guild.id
        Olympus  = ['1465650123320066182']

        if ctx.guild.member_count < 2:
            return await ctx.send(view=_lv(
                "### <:crossout:1575858163004088370> Criteria Not Met\n\n"
                "> Your server doesn't meet the minimum member criteria.",
                0xFF4444,
            ))

        if ctx.author.id != ctx.guild.owner_id and str(ctx.author.id) not in Olympus:
            return await ctx.send(view=_lv(
                "### <:crossout:1575858163004088370> Access Denied\n\n"
                "> Only the Server Owner can run this command.",
                0xFF4444,
            ))

        # ── Help panel ──────────────────────────────────────────────────────
        if option is None:
            pre = ctx.prefix
            lines = [
                "### Extra Owner\n",
                "> Extraowners can adjust antinuke settings & manage whitelist events.",
                "> Assign with care.\n",
                f"> **Set** — `{pre}extraowner set @user`",
                f"> **Reset** — `{pre}extraowner reset`",
                f"> **View** — `{pre}extraowner view`",
            ]
            return await ctx.send(view=_lv("\n".join(lines), 0x000000))

        # ── Set ─────────────────────────────────────────────────────────────
        if option.lower() == 'set':
            if user is None or user.bot:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Invalid User\n\n"
                    "> Please mention a valid (non-bot) user to set as Extra Owner.",
                    0xFF4444,
                ))

            confirm_text = (
                f"### <a:WARN:1575859117623353424> Confirm Action\n\n"
                f"> Are you sure you want to set {user.mention} as the **Extra Owner**?"
            )
            lv, cv = _confirm_lv(confirm_text, ctx.author.id)
            msg = await ctx.send(view=lv)
            await cv.wait()

            if cv.value is None:
                return await msg.edit(view=_lv("### <:MekoTimer:1575871857880600667> Timed Out\n\n> Confirmation expired.", 0xFF4444))
            elif cv.value:
                await self.db.execute(
                    'INSERT OR REPLACE INTO extraowners (guild_id, owner_id) VALUES (?, ?)',
                    (guild_id, user.id),
                )
                await self.db.commit()
                await msg.edit(view=_lv(
                    f"### <:Lovebite_Tick:1575858735887159316> Success\n\n> {user.mention} has been set as Extra Owner.",
                    0x57F287,
                ))
            else:
                await msg.edit(view=_lv("### <:crossout:1575858163004088370> Cancelled\n\n> No changes were made.", 0x000000))

        # ── Reset ────────────────────────────────────────────────────────────
        elif option.lower() == 'reset':
            async with self.db.execute(
                'SELECT owner_id FROM extraowners WHERE guild_id = ?', (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()

            if not row:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Not Set\n\n"
                    "> No extra owner has been designated for this server.",
                    0xFF4444,
                ))

            confirm_text = "### <a:WARN:1575859117623353424> Confirm Action\n\n> Are you sure you want to **reset** the Extra Owner?"
            lv, cv = _confirm_lv(confirm_text, ctx.author.id)
            msg = await ctx.send(view=lv)
            await cv.wait()

            if cv.value is None:
                await msg.edit(view=_lv("### <:MekoTimer:1575871857880600667> Timed Out\n\n> Confirmation expired.", 0xFF4444))
            elif cv.value:
                await self.db.execute('DELETE FROM extraowners WHERE guild_id = ?', (guild_id,))
                await self.db.commit()
                await msg.edit(view=_lv(
                    "### <:Lovebite_Tick:1575858735887159316> Success\n\n> Extra Owner configuration has been reset.",
                    0x57F287,
                ))
            else:
                await msg.edit(view=_lv("### <:crossout:1575858163004088370> Cancelled\n\n> No changes were made.", 0x000000))

        # ── View ─────────────────────────────────────────────────────────────
        elif option.lower() == 'view':
            async with self.db.execute(
                'SELECT owner_id FROM extraowners WHERE guild_id = ?', (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()

            if not row:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Not Set\n\n"
                    "> No extra owner is currently assigned.",
                    0xFF4444,
                ))

            await ctx.send(view=_lv(
                f"### Extra Owner\n\n> Current Extra Owner: <@{row[0]}>",
                0x000000,
            ))

        else:
            await ctx.send(view=_lv(
                "### <:crossout:1575858163004088370> Invalid Option\n\n"
                "> Use `set`, `reset`, or `view`.",
                0xFF4444,
            ))

    # ── trusted ───────────────────────────────────────────────────────────────

    @commands.hybrid_command(name='trusted', aliases=["trust"],
                             help="Manage trusted users (add/remove/view)")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def trusted(self, ctx, action: str = None, user: discord.Member = None):
        guild_id = ctx.guild.id
        Olympus  = ['1465650123320066182']

        async with self.db.execute(
            'SELECT owner_id FROM extraowners WHERE guild_id = ?', (guild_id,)
        ) as cur:
            extra_row = await cur.fetchone()
        extra_owner_id = extra_row[0] if extra_row else None

        is_privileged = (
            ctx.author.id == ctx.guild.owner_id
            or str(ctx.author.id) in Olympus
            or (extra_owner_id and ctx.author.id == extra_owner_id)
        )

        # ── Help panel ──────────────────────────────────────────────────────
        if action is None:
            pre = ctx.prefix
            lines = [
                "### Trusted Users\n",
                "> Trusted users can whitelist/unwhitelist for antinuke (limited).\n",
                f"> **Add** — `{pre}trusted add @user` *(max 3)*",
                f"> **Remove** — `{pre}trusted remove @user`",
                f"> **View** — `{pre}trusted view`",
            ]
            return await ctx.send(view=_lv("\n".join(lines), 0x000000))

        # ── Add ──────────────────────────────────────────────────────────────
        if action.lower() in ('add', 'set'):
            if not is_privileged:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Access Denied\n\n"
                    "> Only the Server Owner or Extra Owner can add trusted users.",
                    0xFF4444,
                ))
            if user is None or user.bot:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Invalid User\n\n"
                    "> Please mention a valid (non-bot) user.",
                    0xFF4444,
                ))

            async with self.db.execute(
                'SELECT COUNT(*) FROM trusted WHERE guild_id = ?', (guild_id,)
            ) as cur:
                count = (await cur.fetchone())[0]
            if count >= 3:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Limit Reached\n\n"
                    "> Maximum 3 trusted users per server.",
                    0xFF4444,
                ))

            async with self.db.execute(
                'SELECT user_id FROM trusted WHERE guild_id = ? AND user_id = ?', (guild_id, user.id)
            ) as cur:
                if await cur.fetchone():
                    return await ctx.send(view=_lv(
                        f"### <:crossout:1575858163004088370> Already Trusted\n\n"
                        f"> {user.mention} is already a trusted user.",
                        0xFF4444,
                    ))

            confirm_text = (
                f"### <a:WARN:1575859117623353424> Confirm Action\n\n"
                f"> Add {user.mention} as a **Trusted User**?"
            )
            lv, cv = _confirm_lv(confirm_text, ctx.author.id)
            msg = await ctx.send(view=lv)
            await cv.wait()

            if cv.value is None:
                await msg.edit(view=_lv("### <:MekoTimer:1575871857880600667> Timed Out\n\n> Confirmation expired.", 0xFF4444))
            elif cv.value:
                await self.db.execute(
                    'INSERT OR REPLACE INTO trusted (guild_id, user_id) VALUES (?, ?)',
                    (guild_id, user.id),
                )
                await self.db.commit()
                await msg.edit(view=_lv(
                    f"### <:Lovebite_Tick:1575858735887159316> Success\n\n> {user.mention} has been added as Trusted.",
                    0x57F287,
                ))
            else:
                await msg.edit(view=_lv("### <:crossout:1575858163004088370> Cancelled\n\n> No changes were made.", 0x000000))

        # ── Remove ───────────────────────────────────────────────────────────
        elif action.lower() in ('remove', 'rm', 'del'):
            if user is None:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Invalid User\n\n"
                    "> Please mention the user to remove from trusted.",
                    0xFF4444,
                ))

            async with self.db.execute(
                'SELECT user_id FROM trusted WHERE guild_id = ? AND user_id = ?', (guild_id, user.id)
            ) as cur:
                if not await cur.fetchone():
                    return await ctx.send(view=_lv(
                        "### <:crossout:1575858163004088370> Not Found\n\n"
                        "> That user is not a trusted user.",
                        0xFF4444,
                    ))

            # Trusted users cannot remove other trusted users
            async with self.db.execute(
                'SELECT user_id FROM trusted WHERE guild_id = ? AND user_id = ?', (guild_id, ctx.author.id)
            ) as cur:
                inv_is_trusted = await cur.fetchone()
            if inv_is_trusted and ctx.author.id != user.id:
                return await ctx.send(view=_lv(
                    "### <:crossout:1575858163004088370> Access Denied\n\n"
                    "> Trusted users cannot remove other trusted users.\n"
                    "> Ask the Server Owner or Extra Owner.",
                    0xFF4444,
                ))

            confirm_text = (
                f"### <a:WARN:1575859117623353424> Confirm Action\n\n"
                f"> Remove {user.mention} from **Trusted Users**?"
            )
            lv, cv = _confirm_lv(confirm_text, ctx.author.id)
            msg = await ctx.send(view=lv)
            await cv.wait()

            if cv.value is None:
                await msg.edit(view=_lv("### <:MekoTimer:1575871857880600667> Timed Out\n\n> Confirmation expired.", 0xFF4444))
            elif cv.value:
                await self.db.execute(
                    'DELETE FROM trusted WHERE guild_id = ? AND user_id = ?', (guild_id, user.id)
                )
                await self.db.commit()
                await msg.edit(view=_lv(
                    f"### <:Lovebite_Tick:1575858735887159316> Success\n\n> {user.mention} removed from Trusted.",
                    0x57F287,
                ))
            else:
                await msg.edit(view=_lv("### <:crossout:1575858163004088370> Cancelled\n\n> No changes were made.", 0x000000))

        # ── View ─────────────────────────────────────────────────────────────
        elif action.lower() in ('view', 'show', 'list'):
            async with self.db.execute(
                'SELECT user_id FROM trusted WHERE guild_id = ?', (guild_id,)
            ) as cur:
                rows = await cur.fetchall()

            if not rows:
                return await ctx.send(view=_lv(
                    "### Trusted Users\n\n> No trusted users are currently assigned.",
                    0x000000,
                ))

            mentions = "\n".join(f"> <@{r[0]}>" for r in rows)
            await ctx.send(view=_lv(
                f"### Trusted Users ({len(rows)}/3)\n\n{mentions}",
                0x000000,
            ))

        else:
            await ctx.send(view=_lv(
                "### <:crossout:1575858163004088370> Invalid Action\n\n"
                "> Use `add`, `remove`, or `view`.",
                0xFF4444,
            ))


async def setup(bot):
    await bot.add_cog(Extraowner(bot))