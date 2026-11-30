import discord
from discord.ext import commands
from discord import ui
import aiosqlite
import os
import time
from typing import Optional

DB_PATH = "db/afk.db"
SMOOTH_COLOR = 0x2b2d31

class V2BasicView(ui.LayoutView):
    def __init__(self, ctx: commands.Context, timeout: Optional[int] = 60):
        super().__init__(timeout=timeout)
        self.ctx = ctx
        self.value = None

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            embed = discord.Embed(
                description=f"<:hedwig_wrong:1575869075660214303> Only **{self.ctx.author}** can use this view.", 
                color=0xEDE4DF
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return False
        return True

class afk(commands.Cog):
    def __init__(self, client):
        self.client = client
        self.client.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS afk (
                    user_id INTEGER PRIMARY KEY,
                    AFK TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    time INTEGER NOT NULL,
                    mentions INTEGER NOT NULL,
                    dm TEXT NOT NULL
                )
            """)
            await db.execute("CREATE TABLE IF NOT EXISTS afk_guild (user_id INTEGER, guild_id INTEGER)")
            await db.commit()

    async def time_formatter(self, seconds: float):
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        days, hours = divmod(hours, 24)
        parts = []
        if days: parts.append(f"{days}d")
        if hours: parts.append(f"{hours}h")
        if minutes: parts.append(f"{minutes}m")
        if seconds: parts.append(f"{seconds}s")
        return " ".join(parts) if parts else "0s"

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild: return

        async with aiosqlite.connect(DB_PATH) as db:
            # --- AFK Removal Logic ---
            cursor = await db.execute("SELECT AFK, time, mentions FROM afk WHERE user_id = ?", (message.author.id,))
            data = await cursor.fetchone()
            if data and data[0] in ['Global', 'Server']:
                remove = (data[0] == 'Global')
                if not remove:
                    cursor = await db.execute("SELECT 1 FROM afk_guild WHERE user_id = ? AND guild_id = ?", (message.author.id, message.guild.id))
                    if await cursor.fetchone(): remove = True
                
                if remove:
                    elapsed = await self.time_formatter(int(time.time()) - data[1])
                    await db.execute("UPDATE afk SET AFK = 'False' WHERE user_id = ?", (message.author.id,))
                    await db.execute("DELETE FROM afk_guild WHERE user_id = ?", (message.author.id,))
                    await db.commit()
                    
                    # V2 Welcome Back Message
                    view = ui.LayoutView()
                    cont = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
                    cont.add_item(ui.Section(
                        ui.TextDisplay(content=f"### Welcome Back!\nI've removed your **{data[0]}** AFK status.\n\n> **Time AFK:** `{elapsed}`\n> **Mentions:** `{data[2]}`"),
                        accessory=ui.Thumbnail(message.author.display_avatar.url)
                    ))
                    view.add_item(cont)
                    await message.reply(view=view, delete_after=10)

            # --- Mention Logic ---
            if message.mentions:
                for user in message.mentions:
                    if user.id == message.author.id: continue
                    cursor = await db.execute("SELECT AFK, reason, time, mentions, dm FROM afk WHERE user_id = ?", (user.id,))
                    target = await cursor.fetchone()
                    if target and target[0] in ['Global', 'Server']:
                        is_global = target[0] == 'Global'
                        cursor = await db.execute("SELECT 1 FROM afk_guild WHERE user_id = ? AND guild_id = ?", (user.id, message.guild.id))
                        if is_global or await cursor.fetchone():
                            # V2 AFK Alert
                            view = ui.LayoutView()
                            cont = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
                            cont.add_item(ui.Section(
                                ui.TextDisplay(content=f"**{user.display_name} is currently AFK**\n> {target[1]}\n\n*Since <t:{target[2]}:R>*"),
                                accessory=ui.Thumbnail(user.display_avatar.url)
                            ))
                            view.add_item(cont)
                            await message.reply(view=view)
                            
                            await db.execute("UPDATE afk SET mentions = mentions + 1 WHERE user_id = ?", (user.id,))
                            await db.commit()

                            if target[4] == 'True':
                                try:
                                    dm_view = ui.LayoutView()
                                    dm_cont = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
                                    dm_cont.add_item(ui.TextDisplay(content=f"# Mention Alert\n**Server:** {message.guild.name}\n**User:** {message.author}\n\n**Content:**\n```\n{message.content[:300]}\n```"))
                                    # Jump button inside the container section
                                    jump_btn = ui.Button(label="Jump to Message", url=message.jump_url)
                                    dm_cont.add_item(ui.Section(ui.TextDisplay(content="Click to view context"), accessory=jump_btn))
                                    dm_view.add_item(dm_cont)
                                    await user.send(view=dm_view)
                                except: pass

    @commands.hybrid_command(description="Sets your AFK status")
    async def afk(self, ctx, *, reason="I am afk :)"):
        # STEP 1: Scope Selection
        view_type = V2BasicView(ctx)
        btn_server = ui.Button(label="Server", emoji="<:MekoServer:1575876741946146877>", style=discord.ButtonStyle.blurple)
        btn_global = ui.Button(label="Global", emoji="<:global:1472100095712428196>", style=discord.ButtonStyle.gray)
        
        container = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
        container.add_item(ui.TextDisplay(content="# AFK\nWhere should your AFK status be active?"))
        container.add_item(ui.ActionRow(btn_server, btn_global))
        view_type.add_item(container)

        msg = await ctx.reply(view=view_type)

        async def type_cb(interaction, val):
            view_type.value = val
            view_type.stop()
            await interaction.response.defer()

        btn_server.callback = lambda i: type_cb(i, 'Server')
        btn_global.callback = lambda i: type_cb(i, 'Global')

        await view_type.wait()
        if not view_type.value: return await msg.edit(content="Timed out.", view=None)

        # STEP 2: DM Preference
        view_dm = V2BasicView(ctx)
        btn_yes = ui.Button(label="DM me", emoji="<:Lovebite_Tick:1575858735887159316>", style=discord.ButtonStyle.green)
        btn_no = ui.Button(label="Don't DM", emoji="<:hedwig_wrong:1575869075660214303>", style=discord.ButtonStyle.danger)

        dm_container = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
        dm_container.add_item(ui.TextDisplay(content="# Notifications\nDM you when mentioned?"))
        dm_container.add_item(ui.ActionRow(btn_yes, btn_no))
        view_dm.add_item(dm_container)

        await msg.edit(view=view_dm)

        async def dm_cb(interaction, val):
            view_dm.value = val
            view_dm.stop()
            await interaction.response.defer()

        btn_yes.callback = lambda i: dm_cb(i, 'True')
        btn_no.callback = lambda i: dm_cb(i, 'False')

        await view_dm.wait()
        if view_dm.value is None: return await msg.edit(content="Timed out.", view=None)

        # Save to DB
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("INSERT OR REPLACE INTO afk (user_id, AFK, reason, time, mentions, dm) VALUES (?, ?, ?, ?, 0, ?)", 
                             (ctx.author.id, view_type.value, reason, int(time.time()), view_dm.value))
            if view_type.value == 'Server':
                await db.execute("INSERT OR REPLACE INTO afk_guild (user_id, guild_id) VALUES (?, ?)", (ctx.author.id, ctx.guild.id))
            await db.commit()

        await msg.delete()
        
        # FINAL SUCCESS UI
        success_view = ui.LayoutView()
        fin_cont = ui.Container(accent_color=discord.Color(SMOOTH_COLOR))
        fin_cont.add_item(ui.Section(
            ui.TextDisplay(content=f"### AFK Status Set\n**Scope:** `{view_type.value}`\n**DMs:** `{'On' if view_dm.value == 'True' else 'Off'}`\n\n**Reason:**\n{reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        fin_cont.add_item(ui.Separator())
        fin_cont.add_item(ui.TextDisplay(content="*Send a message to remove your status.*"))
        success_view.add_item(fin_cont)
        
        await ctx.send(view=success_view)
