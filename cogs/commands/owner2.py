import discord
from discord.ext import commands
from discord import ui
from discord import Member
from utils import Paginator, DescriptionEmbedPaginator
from datetime import timedelta
import asyncio

class GlobalConfirmView(ui.LayoutView):
    """V2 Component View for Handling Global Confirmations"""
    def __init__(self, ctx, user, action_title, action_desc, mutual_count):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.user = user
        self.action_title = action_title
        self.action_desc = action_desc
        self.mutual_count = mutual_count
        self.value = None
        self.build_layout()

    def build_layout(self):
        self.clear_items()
        c = ui.Container()
        
        c.add_item(ui.TextDisplay(f"### {self.action_title}"))
        c.add_item(ui.TextDisplay(
            f"The user is in **{self.mutual_count}** mutual guilds with the bot.\n\n"
            f"**Requestor:** <@{self.ctx.author.id}>"
        ))
        self.add_item(c)

        row = ui.ActionRow()
        btn_yes = ui.Button(label="Yes", style=discord.ButtonStyle.green, emoji="<:Lovebite_Tick:1575858735887159316>")
        btn_no = ui.Button(label="No", style=discord.ButtonStyle.red, emoji="<:crossx:1531646651163217920>")

        async def cb_yes(it: discord.Interaction):
            if it.user != self.ctx.author:
                return await it.response.send_message("This interaction is not for you.", ephemeral=True)
            self.value = True
            self.stop()
            
            # Transition to processing state
            loading_view = ui.LayoutView()
            lc = ui.Container()
            lc.add_item(ui.TextDisplay(f"### <a:bots:1471886040523473056> Processing...\n{self.action_desc} for {self.user.name}..."))
            loading_view.add_item(lc)
            await it.response.edit_message(view=loading_view)

        async def cb_no(it: discord.Interaction):
            if it.user != self.ctx.author:
                return await it.response.send_message("This interaction is not for you.", ephemeral=True)
            self.value = False
            self.stop()
            await it.message.delete()

        btn_yes.callback = cb_yes
        btn_no.callback = cb_no
        row.add_item(btn_yes)
        row.add_item(btn_no)
        self.add_item(row)

    async def on_timeout(self):
        self.value = False

class GlobalResultView(ui.LayoutView):
    """V2 Component View for Handling Successful/Failed Actions and Pagination"""
    def __init__(self, ctx, title, description, success_list, failure_list, stop_freeze_cb=None):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.title = title
        self.description = description
        self.success_list = success_list
        self.failure_list = failure_list
        self.stop_freeze_cb = stop_freeze_cb
        self.build_layout()

    def build_layout(self):
        self.clear_items()
        c = ui.Container()
        c.add_item(ui.TextDisplay(f"### {self.title}\n{self.description}"))
        c.add_item(ui.TextDisplay(
            f"**Success Count:** {len(self.success_list)} Guilds\n"
            f"**Failure Count:** {len(self.failure_list)} Guilds"
        ))
        self.add_item(c)

        row = ui.ActionRow()
        btn_succ = ui.Button(label="List Successful", style=discord.ButtonStyle.green)
        btn_fail = ui.Button(label="List Unsuccessful", style=discord.ButtonStyle.red)

        async def cb_succ(it: discord.Interaction):
            if it.user != self.ctx.author:
                return await it.response.send_message("This interaction is not for you.", ephemeral=True)
            await it.response.defer()
            if not self.success_list:
                return
            entries = [f"{i+1}. {name}" for i, name in enumerate(self.success_list)]
            paginator = Paginator(
                source=DescriptionEmbedPaginator(entries=entries, description="", title=f"Successful [{len(self.success_list)}]", color=0x1A1818, per_page=10),
                ctx=self.ctx
            )
            await paginator.paginate()

        async def cb_fail(it: discord.Interaction):
            if it.user != self.ctx.author:
                return await it.response.send_message("This interaction is not for you.", ephemeral=True)
            await it.response.defer()
            if not self.failure_list:
                return
            entries = [f"{i+1}. {name}" for i, name in enumerate(self.failure_list)]
            paginator = Paginator(
                source=DescriptionEmbedPaginator(entries=entries, description="", title=f"Unsuccessful [{len(self.failure_list)}]", color=0x1A1818, per_page=10),
                ctx=self.ctx
            )
            await paginator.paginate()

        btn_succ.callback = cb_succ
        btn_fail.callback = cb_fail
        row.add_item(btn_succ)
        row.add_item(btn_fail)

        if self.stop_freeze_cb:
            btn_stop = ui.Button(label="Stop Freezing", style=discord.ButtonStyle.red)
            btn_stop.callback = self.stop_freeze_cb
            row.add_item(btn_stop)

        self.add_item(row)


class Global(commands.Cog):
    def __init__(self, client):
        self.client = client
        self.local_frozen_nicks = {}  
        self.client.frozen_nicknames = {}

    async def send_cv2_msg(self, ctx, text):
        """Helper to send plain text responses uniformly wrapped in V2 layout"""
        v = ui.LayoutView()
        c = ui.Container()
        c.add_item(ui.TextDisplay(text))
        v.add_item(c)
        return await ctx.send(view=v)

    @commands.group(name="global", invoke_without_command=True)
    @commands.is_owner()
    async def global_command(self, ctx: commands.Context):
        if ctx.subcommand_passed is None:
            await ctx.send_help(ctx.command)
            ctx.command.reset_cooldown(ctx)

    @commands.command(name="GB", help="Bans the user from all mutual guilds.")
    @commands.is_owner()
    async def global_ban(self, ctx: commands.Context, user: discord.User, reason: str = "Severe violations of Discord's terms of service."):
        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Ban {user.display_name} Globally?", "Processing global ban", mutual_count)
        msg = await ctx.send(view=view)
        
        await view.wait()
        if not view.value: return

        success, failure = [], []
        for guild in mutual_guilds:
            try:
                await guild.ban(user, reason=reason)
                success.append(guild.name)
            except:
                failure.append(guild.name)

        res_view = GlobalResultView(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Banned the user in {len(success)} of {mutual_count} mutual guilds.", success, failure)
        await msg.edit(view=res_view)

    @global_command.command(name="kick", help="Kicks the user from all mutual guilds.")
    @commands.is_owner()
    async def global_kick(self, ctx: commands.Context, user: discord.User, reason: str = "Severe violations of Discord's terms of service."):
        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Kick {user.display_name} Globally?", "Processing global kick", mutual_count)
        msg = await ctx.send(view=view)

        await view.wait()
        if not view.value: return

        success, failure = [], []
        for guild in mutual_guilds:
            try:
                await guild.kick(user, reason=reason)
                success.append(guild.name)
            except:
                failure.append(guild.name)

        res_view = GlobalResultView(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Kicked the user in {len(success)} of {mutual_count} mutual guilds.", success, failure)
        await msg.edit(view=res_view)

    @global_command.command(name="timeout", help="Timeouts the user for 28 days in all mutual guilds.")
    @commands.is_owner()
    async def global_timeout(self, ctx: commands.Context, user: discord.User, reason: str = "Severe violations of Discord's terms of service."):
        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Timeout {user.display_name} Globally for 28 days?", "Processing global timeout", mutual_count)
        msg = await ctx.send(view=view)

        await view.wait()
        if not view.value: return

        success, failure = [], []
        time_delta = timedelta(days=28)
        for guild in mutual_guilds:
            member = guild.get_member(user.id)
            if member:
                try:
                    await member.edit(timed_out_until=discord.utils.utcnow() + time_delta, reason=reason)
                    success.append(guild.name)
                except:
                    failure.append(guild.name)

        res_view = GlobalResultView(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Timed out the user in {len(success)} of {mutual_count} mutual guilds.", success, failure)
        await msg.edit(view=res_view)

    @global_command.command(name="nick", help="Changes the nickname of a user in all mutual guilds.")
    @commands.is_owner()
    async def global_nick(self, ctx: commands.Context, user: discord.User, *, name: str):
        if len(name) > 32:
            return await self.send_cv2_msg(ctx, "<:crossx:1531646651163217920> Nickname cannot exceed 32 characters. Please provide a shorter nickname.")

        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Change {user.display_name}'s Nickname Globally?", "Processing global nickname change", mutual_count)
        msg = await ctx.send(view=view)

        await view.wait()
        if not view.value: return

        success, failure = [], []
        for guild in mutual_guilds:
            try:
                member = guild.get_member(user.id)
                if member:
                    await member.edit(nick=name)
                    success.append(guild.name)
            except:
                failure.append(guild.name)

        res_view = GlobalResultView(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Set the nickname for {user.name} in {len(success)} of {mutual_count} mutual guilds.", success, failure)
        await msg.edit(view=res_view)

    @global_command.command(name="clearnick", help="Clears the nickname of a user in all mutual guilds.")
    @commands.is_owner()
    async def global_clearnick(self, ctx: commands.Context, user: discord.User):
        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Clear {user.display_name}'s Nickname Globally?", "Processing global nickname clear", mutual_count)
        msg = await ctx.send(view=view)

        await view.wait()
        if not view.value: return

        success, failure = [], []
        for guild in mutual_guilds:
            try:
                member = guild.get_member(user.id)
                if member:
                    await member.edit(nick=None)
                    success.append(guild.name)
            except:
                failure.append(guild.name)

        res_view = GlobalResultView(ctx, "<:Lovebite_Tick:1575858735887159316> Success", f"Cleared the nickname for {user.name} in {len(success)} of {mutual_count} mutual guilds.", success, failure)
        await msg.edit(view=res_view)

    @global_command.command(name="freezenick", help="Freezes a user's nickname in all mutual guilds.")
    @commands.is_owner()
    async def global_freezenick(self, ctx: commands.Context, user: discord.User, *, name: str):
        if len(name) > 32:
            return await self.send_cv2_msg(ctx, "<:crossx:1531646651163217920> Nickname cannot exceed 32 characters. Please provide a shorter nickname.")

        if not hasattr(self.client, "frozen_nicknames"):
            self.client.frozen_nicknames = {}

        mutual_guilds = [guild for guild in self.client.guilds if guild.get_member(user.id)]
        mutual_count = len(mutual_guilds)

        view = GlobalConfirmView(ctx, user, f"Are you sure you want to Freeze {user.display_name}'s Nickname Globally?", "Processing global freezenick", mutual_count)
        msg = await ctx.send(view=view)

        await view.wait()
        if not view.value: return

        self.client.frozen_nicknames[user.id] = {
            "name": name,
            "guild_ids": [guild.id for guild in mutual_guilds],
        }

        success, failure = [], []
        for guild in mutual_guilds:
            try:
                member = guild.get_member(user.id)
                if member:
                    await member.edit(nick=name)
                    success.append(guild.name)
            except:
                failure.append(guild.name)

        async def stop_freeze(interaction: discord.Interaction):
            if interaction.user != ctx.author:
                return await interaction.response.send_message("This interaction is not for you.", ephemeral=True)
            self.client.frozen_nicknames.pop(user.id, None)
            await interaction.response.send_message(f"Nickname freezing stopped for {user.name}.", ephemeral=True)

        res_view = GlobalResultView(ctx, "Results", f"Frozen nickname for {user.name} in {len(success)} of {mutual_count} mutual guilds.", success, failure, stop_freeze_cb=stop_freeze)
        await msg.edit(view=res_view)
        
        # Start the background freezer loop
        self.client.loop.create_task(self.nickname_freeze_task(user.id))

    async def nickname_freeze_task(self, user_id: int):
        while user_id in self.client.frozen_nicknames:
            user_data = self.client.frozen_nicknames[user_id]
            frozen_name = user_data["name"]
            guild_ids = user_data["guild_ids"]

            for guild_id in guild_ids:
                guild = self.client.get_guild(guild_id)
                if not guild:
                    continue
                member = guild.get_member(user_id)
                if member and member.nick != frozen_name:
                    try:
                        await member.edit(nick=frozen_name)
                    except:
                        pass

            await asyncio.sleep(10)

    @global_command.command(name="unfreezenick", help="Unfreezes a user's nickname in all mutual guilds.")
    @commands.is_owner()
    async def global_unfreezenick(self, ctx: commands.Context, user: discord.User):
        if not hasattr(self.client, "frozen_nicknames"):
            self.client.frozen_nicknames = {}

        if user.id not in self.client.frozen_nicknames:
            return await self.send_cv2_msg(ctx, f"<:crossx:1531646651163217920> | {user.name}'s nickname is not currently being frozen.")

        del self.client.frozen_nicknames[user.id]
        await self.send_cv2_msg(ctx, f"<:Lovebite_Tick:1575858735887159316> | Nickname freezing stopped globally for {user.name}.")

    @commands.command(name="freezenick", help="Freezes a member's nickname in the current server.")
    @commands.has_permissions(manage_nicknames=True)
    async def freeze_nickname(self, ctx: commands.Context, member: Member, *, nickname: str):
        guild_id = ctx.guild.id
        if guild_id not in self.local_frozen_nicks:
            self.local_frozen_nicks[guild_id] = {}

        if member.id in self.local_frozen_nicks[guild_id]:
            return await self.send_cv2_msg(ctx, f"<:warning:1474412006932222095> | {member.mention}'s nickname is already being frozen.")

        try:
            await member.edit(nick=nickname)
            self.local_frozen_nicks[guild_id][member.id] = nickname
            await self.send_cv2_msg(ctx, f"<:Lovebite_Tick:1575858735887159316> | Freezing {member.mention}'s nickname as '{nickname}'.")
        except:
            return await self.send_cv2_msg(ctx, f"<:crossx:1531646651163217920> | Could not change {member.mention}'s nickname due to insufficient permissions.")

        async def monitor_nickname():
            while member.id in self.local_frozen_nicks.get(guild_id, {}):
                if member.nick != nickname:
                    try:
                        await member.edit(nick=nickname)
                    except:
                        self.local_frozen_nicks[guild_id].pop(member.id, None)
                        await self.send_cv2_msg(ctx, f"<:crossx:1531646651163217920> | Stopped monitoring {member.mention}'s nickname due to missing permissions.")
                        break
                await asyncio.sleep(10)

            if not self.local_frozen_nicks[guild_id]:
                del self.local_frozen_nicks[guild_id]

        self.client.loop.create_task(monitor_nickname())

    @commands.command(name="unfreezenick", help="Unfreezes a member's nickname in the current server.")
    @commands.has_permissions(manage_nicknames=True)
    async def unfreeze_nickname(self, ctx: commands.Context, member: Member):
        guild_id = ctx.guild.id
        if guild_id in self.local_frozen_nicks and member.id in self.local_frozen_nicks[guild_id]:
            self.local_frozen_nicks[guild_id].pop(member.id, None)
            if not self.local_frozen_nicks[guild_id]:
                del self.local_frozen_nicks[guild_id]
            await self.send_cv2_msg(ctx, f"<:Lovebite_Tick:1575858735887159316> | Stopped freezing {member.mention}'s nickname.")
        else:
            await self.send_cv2_msg(ctx, f"<:crossx:1531646651163217920> | {member.mention}'s nickname is not currently being frozen.")

async def setup(client):
    await client.add_cog(Global(client))