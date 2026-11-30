import discord
from discord.ext import commands, tasks
from discord import ui
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail, MediaGallery
import aiohttp
import random
import json
import os
import time
import re
import asyncio
from datetime import datetime

# --- Aesthetic Configuration ---
SCRAPER_API_KEY = "ampbXUMeoeVRBVJLfKSia29BIGK2"
DATA_FILE = "autopfp.json"

WEBHOOK_NAME = "AxioN | AutoPFP"
WEBHOOK_AVATAR = "https://cdn.discordapp.com/avatars/1530907230092787735/f1bc0c3b82c082bc5175f625aca67f4c.png?size=1024"

# Aesthetic Emojis
EMOJIS = {
    "sparkles": "<a:lollo_sparks:1575872733999276144>",
    "camera": "<:ExoticOS:1575872927671517214>",
    "heart": "<:supporter:1474400948477493360>",
    "star": "<:Dil_star:1575870809338155051>",
    "check": "<:Lovebite_Tick:1575858735887159316>",
    "cross": "<:crossx:1531646651163217920>",
    "dot": "<:Lovebite_white_dot:1575873056398647449>",
    "butterfly": "<:butterfly:1575873240197496913>",
    "loading": "<a:MekoLoading:1575872448988192768>",
    "success": "<:enable:1575867201808769227>",
    "error": "<a:WARN:1575859117623353424>"
}

# --- V2 UI Helper ---
def _cv2(content: str, footer: str = "-#  AxioN AutoPFP ", thumbnail_url: str = None) -> LayoutView:
    section = Section(TextDisplay(content))
    if thumbnail_url:
        section.accessory = Thumbnail(media=discord.UnfurledMediaItem(url=thumbnail_url))
        
    container = Container(section, Separator(), TextDisplay(footer))
    view = LayoutView(timeout=None)
    view.add_item(container)
    return view


class AutoPFP(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data = self.load_data()
        self.session = aiohttp.ClientSession()
        self.pfp_loop.start()

    def load_data(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r") as f: 
                    return json.load(f)
            except Exception as e:
                print(f"Error loading data: {e}")
                return {}
        return {}

    def save_data(self):
        try:
            with open(DATA_FILE, "w") as f: 
                json.dump(self.data, f, indent=4)
        except Exception as e:
            print(f"Error saving data: {e}")

    async def get_or_create_webhook(self, channel):
        """Get existing webhook or create a new aesthetic one."""
        try:
            webhooks = await channel.webhooks()
            for webhook in webhooks:
                if webhook.name == WEBHOOK_NAME:
                    return webhook
            
            webhook = await channel.create_webhook(
                name=WEBHOOK_NAME,
                avatar=await self.get_avatar_bytes() if WEBHOOK_AVATAR else None,
                reason="Aesthetic AutoPFP System"
            )
            return webhook
        except discord.Forbidden:
            print(f"Missing permissions to create webhook in {channel}")
            return None
        except Exception as e:
            print(f"Webhook Error: {e}")
            return None

    async def get_avatar_bytes(self):
        """Download avatar image for webhook."""
        try:
            async with self.session.get(WEBHOOK_AVATAR) as resp:
                if resp.status == 200:
                    return await resp.read()
        except Exception as e:
            print(f"Error fetching avatar: {e}")
        return None

    def get_category_info(self, category):
        """Get aesthetic info for each category."""
        info = {
            "girls": {"emoji": "🦋", "title": "Aesthetic Girls", "searches": ["aesthetic girl pfp pinterest", "soft girl pfp", "y2k girl pfp", "grunge girl pfp", "indie girl pfp"]},
            "boys": {"emoji": "🌙", "title": "Aesthetic Boys", "searches": ["aesthetic boy pfp pinterest", "soft boy pfp", "eboy pfp aesthetic", "grunge boy pfp"]},
            "couple": {"emoji": "💕", "title": "Aesthetic Couples", "searches": ["aesthetic couple pfp matching", "cute couple pfp aesthetic", "matching pfp couples pinterest"]},
            "anime": {"emoji": "🎴", "title": "Anime Aesthetic", "searches": ["aesthetic anime pfp", "dark anime pfp aesthetic", "aesthetic anime matching pfp"]},
            "banner": {"emoji": "🎨", "title": "Discord Banners", "searches": ["aesthetic discord banner", "anime discord banner aesthetic", "dark aesthetic discord banner"]},
            "aesthetic": {"emoji": EMOJIS["sparkles"], "title": "Pure Aesthetic", "searches": ["aesthetic pfp", "soft aesthetic pfp", "grunge aesthetic pfp", "y2k aesthetic"]},
            "dark": {"emoji": "🖤", "title": "Dark Aesthetic", "searches": ["dark aesthetic pfp", "gothic aesthetic pfp", "dark academia aesthetic", "emo aesthetic pfp"]},
            "soft": {"emoji": "🌸", "title": "Soft Aesthetic", "searches": ["soft aesthetic pfp", "pastel aesthetic pfp", "cloud aesthetic pfp", "ethereal soft aesthetic"]},
            "vintage": {"emoji": "📷", "title": "Vintage Aesthetic", "searches": ["vintage aesthetic pfp", "retro aesthetic pfp", "90s aesthetic", "old money aesthetic"]},
            "grunge": {"emoji": "⛓️", "title": "Grunge Aesthetic", "searches": ["grunge aesthetic pfp", "soft grunge pfp", "alternative grunge pfp", "dark grunge aesthetic"]}
        }
        return info.get(category, info["aesthetic"])

    async def fetch_images(self, guild_id, category, count=1):
        """Fetch aesthetic Pinterest images."""
        headers = {"x-api-key": SCRAPER_API_KEY}
        guild_data = self.data.get(str(guild_id), {})
        history = guild_data.get("history", [])
        cat_info = self.get_category_info(category)
        searches = cat_info["searches"]
        selected_searches = random.sample(searches, min(3, len(searches)))
        all_results = []
        
        for query in selected_searches:
            url = f"https://api.scrapecreators.com/v1/pinterest/search?query={query}"
            try:
                async with self.session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("success") and data.get("pins"):
                            pins = data["pins"]
                            random.shuffle(pins)
                            for pin in pins:
                                img = pin.get("image_url") or pin.get("images", {}).get("orig", {}).get("url")
                                if img and "pinimg.com" in img and img not in history and img not in all_results:
                                    all_results.append(img)
                                if len(all_results) >= count * 2:
                                    break
                    if len(all_results) >= count:
                        break
            except asyncio.TimeoutError:
                print(f"Timeout fetching images for query: {query}")
                continue
            except Exception as e:
                print(f"Fetch Error for query {query}: {e}")
                continue
        
        return all_results[:count] if all_results else []

    @tasks.loop(seconds=60)
    async def pfp_loop(self):
        current_time = time.time()
        for guild_id, config in list(self.data.items()):
            try:
                last_run = config.get("last_run", 0)
                interval = config.get("interval", 60)
                amount = config.get("amount", 1)
                
                if current_time - last_run >= interval:
                    channel = self.bot.get_channel(config["channel_id"])
                    if channel:
                        webhook = await self.get_or_create_webhook(channel)
                        if not webhook:
                            print(f"Could not get webhook for guild {guild_id}")
                            continue
                        
                        category = config["category"]
                        imgs = await self.fetch_images(guild_id, category, count=amount)
                        
                        if imgs:
                            cat_info = self.get_category_info(category)
                            
                            for img in imgs:
                                try:
                                    # --- Components V2 Drop Message ---
                                    view = LayoutView(timeout=None)
                                    gallery = MediaGallery()
                                    gallery.add_item(media=discord.UnfurledMediaItem(url=img))
                                    
                                    actions = ui.ActionRow(
                                        ui.Button(label="View Full", url=img, style=discord.ButtonStyle.link),
                                        ui.Button(label="Save", url=img, style=discord.ButtonStyle.link)
                                    )
                                    
                                    current_time_str = datetime.now().strftime("%I:%M %p")
                                    container = Container(
                                        TextDisplay(f"### {cat_info['emoji']} {cat_info['title']}"),
                                        Separator(),
                                        gallery,
                                        Separator(),
                                        actions,
                                        TextDisplay(f"-# {EMOJIS['sparkles']} AutoPFP • {category.title()} • {current_time_str}")
                                    )
                                    view.add_item(container)
                                    
                                    await webhook.send(
                                        view=view,
                                        username=WEBHOOK_NAME,
                                        avatar_url=WEBHOOK_AVATAR
                                    )
                                    if "history" not in self.data[guild_id]:
                                        self.data[guild_id]["history"] = []
                                    self.data[guild_id]["history"].append(img)
                                except Exception as e:
                                    print(f"Error sending image: {e}")
                                    continue
                            
                            # Limit history
                            if len(self.data[guild_id]["history"]) > 1000:
                                self.data[guild_id]["history"] = self.data[guild_id]["history"][-1000:]
                    
                    self.data[guild_id]["last_run"] = time.time()
                    self.save_data()
            except Exception as e:
                print(f"Error in pfp_loop for guild {guild_id}: {e}")
                continue

    @pfp_loop.before_loop
    async def before_pfp_loop(self):
        await self.bot.wait_until_ready()

    @commands.group(name="autopfp", invoke_without_command=True, aliases=["apfp"])
    async def autopfp(self, ctx):
        """Aesthetic AutoPFP Help Menu"""
        try:
            text = (
                f"### {EMOJIS['sparkles']} Aesthetic AutoPFP System\n"
                f"-# Automated aesthetic PFP drops from Pinterest\n\n"
                f"**{EMOJIS['sparkles']} Setup**\n"
                f"> `autopfp setup <#channel> <category>`\n"
                f"> `autopfp amount <1-10>`\n"
                f"> `autopfp interval <time>`\n\n"
                f"**{EMOJIS['camera']} Utility**\n"
                f"> `autopfp test [count]` — Test image drops\n"
                f"> `autopfp info` — View current settings\n"
                f"> `autopfp clear` — Clear tracking history\n"
                f"> `autopfp stop` — Disable the system\n\n"
                f"**{EMOJIS['butterfly']} Categories**\n"
                f"> 🦋 `girls` {EMOJIS['dot']} 🌙 `boys` {EMOJIS['dot']} 💕 `couple`\n"
                f"> 🎴 `anime` {EMOJIS['dot']} 🎨 `banner` {EMOJIS['dot']} {EMOJIS['sparkles']} `aesthetic`\n"
                f"> 🖤 `dark` {EMOJIS['dot']} 🌸 `soft` {EMOJIS['dot']} 📷 `vintage`\n"
                f"> ⛓️ `grunge`"
            )
            await ctx.send(view=_cv2(text))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to display help menu: {str(e)}"))

    @autopfp.command(name="setup")
    @commands.has_permissions(administrator=True)
    async def pfp_setup(self, ctx, channel: discord.TextChannel, category: str):
        """Setup AutoPFP in a channel"""
        try:
            valid_categories = ["girls", "boys", "couple", "anime", "banner", "aesthetic", "dark", "soft", "vintage", "grunge"]
            cat = category.lower()
            
            if cat not in valid_categories:
                categories_list = ", ".join(valid_categories)
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Invalid Category\n\n> Valid categories:\n> {categories_list}"))

            # Check bot permissions
            if not channel.permissions_for(ctx.guild.me).manage_webhooks:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Missing Permissions\n\n> I need **Manage Webhooks** permission in {channel.mention}"))

            webhook = await self.get_or_create_webhook(channel)
            if not webhook:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Webhook Error\n\n> Failed to create webhook in {channel.mention}. Check permissions!"))

            self.data[str(ctx.guild.id)] = {
                "channel_id": channel.id,
                "category": cat,
                "interval": 60,
                "amount": 1,
                "last_run": 0,
                "history": []
            }
            self.save_data()
            
            cat_info = self.get_category_info(cat)
            text = (
                f"### {EMOJIS['check']} {EMOJIS['success']} AutoPFP Activated\n"
                f"-# Pushing aesthetic content to {channel.mention}\n\n"
                f"> **Category:** {cat_info['emoji']} `{cat}`\n"
                f"> **Amount:** `1 image`\n"
                f"> **Interval:** `1 minute`\n"
                f"> **Status:** Active and running!"
            )
            await ctx.send(view=_cv2(text))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Setup Failed\n\n> Error: {str(e)}"))

    @autopfp.command(name="test")
    @commands.cooldown(1, 15, commands.BucketType.guild)
    async def pfp_test(self, ctx, count: int = 1):
        """Test AutoPFP with sample images"""
        try:
            count = max(1, min(count, 5))
            gid = str(ctx.guild.id)
            cat = self.data.get(gid, {}).get("category", "aesthetic")
            cat_info = self.get_category_info(cat)
            
            msg = await ctx.send(view=_cv2(f"### {EMOJIS['loading']} Fetching Images...\n\n> Searching Pinterest for `{cat}` aesthetic.\n> This may take a moment..."))
            
            imgs = await self.fetch_images(gid, cat, count=count)
            await msg.delete()
            
            if imgs:
                success_count = 0
                for img in imgs:
                    try:
                        view = LayoutView(timeout=120)
                        gallery = MediaGallery()
                        gallery.add_item(media=discord.UnfurledMediaItem(url=img))
                        
                        actions = ui.ActionRow(
                            ui.Button(label="View Image", url=img, style=discord.ButtonStyle.link),
                            ui.Button(label="Download", url=img, style=discord.ButtonStyle.link)
                        )
                        
                        container = Container(
                            TextDisplay(f"### {cat_info['emoji']} {cat_info['title']} (Test Run)"),
                            Separator(),
                            gallery,
                            Separator(),
                            actions,
                            TextDisplay(f"-# {EMOJIS['sparkles']} AxioN AutoPFP System")
                        )
                        view.add_item(container)
                        await ctx.send(view=view)
                        
                        if gid in self.data:
                            self.data[gid]["history"].append(img)
                        success_count += 1
                    except Exception as e:
                        print(f"Error sending test image: {e}")
                        continue
                
                self.save_data()
                await ctx.send(view=_cv2(f"### {EMOJIS['check']} {EMOJIS['success']} Test Complete\n\n> Successfully displayed **{success_count}/{len(imgs)}** images"))
            else:
                await ctx.send(view=_cv2(f"### {EMOJIS['error']} No Images Found\n\n> The scraper returned no results for `{cat}`.\n> Try running `autopfp clear` to reset history."))
        except commands.CommandOnCooldown:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} On Cooldown\n\n> Please wait 15 seconds before testing again."))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Test Failed\n\n> Error: {str(e)}"))

    @autopfp.command(name="amount")
    @commands.has_permissions(administrator=True)
    async def pfp_amount(self, ctx, num: int):
        """Set images per drop (1-10)"""
        try:
            if num < 1 or num > 10:
                return await ctx.send(view=_cv2(f"### {EMOJIS['error']} Invalid Amount\n\n> Please provide a number between **1 and 10**."))
            
            gid = str(ctx.guild.id)
            
            if gid not in self.data:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Not Configured\n\n> Use `autopfp setup <#channel> <category>` first."))
            
            self.data[gid]["amount"] = num
            self.save_data()
            await ctx.send(view=_cv2(f"### {EMOJIS['check']} {EMOJIS['success']} Amount Updated\n\n> AutoPFP will now drop **{num} image(s)** per interval."))
        except ValueError:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Invalid Input\n\n> Please provide a valid number (1-10)."))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to update amount: {str(e)}"))

    @autopfp.command(name="interval")
    @commands.has_permissions(administrator=True)
    async def pfp_interval(self, ctx, duration: str):
        """Set posting interval (e.g., 1m, 30m, 1h)"""
        try:
            gid = str(ctx.guild.id)
            
            if gid not in self.data:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Not Configured\n\n> Use `autopfp setup <#channel> <category>` first."))
            
            match = re.match(r"(\d+)([mh])", duration.lower())
            if not match:
                return await ctx.send(view=_cv2(f"### {EMOJIS['error']} Invalid Format\n\n> Use formats like `1m`, `30m`, or `1h`.\n> Example: `autopfp interval 5m`"))
            
            value, unit = match.groups()
            seconds = int(value) * (60 if unit == 'm' else 3600)
            
            if seconds < 60:
                return await ctx.send(view=_cv2(f"### {EMOJIS['error']} Interval Too Short\n\n> Minimum interval is **1 minute** (`1m`)."))
            
            if seconds > 86400:
                return await ctx.send(view=_cv2(f"### {EMOJIS['error']} Interval Too Long\n\n> Maximum interval is **24 hours** (`24h`)."))
            
            self.data[gid]["interval"] = seconds
            self.save_data()
            await ctx.send(view=_cv2(f"### {EMOJIS['check']} {EMOJIS['success']} Interval Updated\n\n> AutoPFP will now post every **{duration.upper()}**."))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to update interval: {str(e)}"))

    @autopfp.command(name="info")
    async def pfp_info(self, ctx):
        """View current AutoPFP settings"""
        try:
            gid = str(ctx.guild.id)
            
            if gid not in self.data:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Not Configured\n\n> Use `autopfp setup <#channel> <category>` to get started."))
            
            config = self.data[gid]
            channel = self.bot.get_channel(config["channel_id"])
            cat_info = self.get_category_info(config["category"])
            
            interval_mins = config["interval"] // 60
            interval_text = f"{interval_mins}m" if interval_mins < 60 else f"{interval_mins // 60}h"
            
            text = (
                f"### {EMOJIS['sparkles']} AutoPFP Configuration\n\n"
                f"> **Channel:** {channel.mention if channel else '<:crossout:1575858163004088370> Deleted'}\n"
                f"> **Category:** {cat_info['emoji']} `{config['category']}`\n"
                f"> **Interval:** `Every {interval_text}`\n"
                f"> **Drop Size:** `{config['amount']} image(s)`\n"
                f"> **Total Dropped:** `{len(config.get('history', []))} images`\n"
                f"> **Status:** {EMOJIS['success']} Active"
            )
            await ctx.send(view=_cv2(text))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to retrieve settings: {str(e)}"))

    @autopfp.command(name="clear")
    @commands.has_permissions(administrator=True)
    async def pfp_clear(self, ctx):
        """Clear image history"""
        try:
            gid = str(ctx.guild.id)
            if gid not in self.data:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Not Configured\n\n> Nothing to clear. Use `autopfp setup` first."))
            
            cleared = len(self.data[gid].get("history", []))
            self.data[gid]["history"] = []
            self.save_data()
            await ctx.send(view=_cv2(f"### {EMOJIS['check']} {EMOJIS['success']} History Cleared\n\n> Successfully purged **{cleared}** images from tracking history."))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to clear history: {str(e)}"))

    @autopfp.command(name="stop")
    @commands.has_permissions(administrator=True)
    async def pfp_stop(self, ctx):
        """Stop AutoPFP system"""
        try:
            gid = str(ctx.guild.id)
            if gid not in self.data:
                return await ctx.send(view=_cv2(f"### {EMOJIS['cross']} Not Active\n\n> AutoPFP is not configured for this server."))
            
            del self.data[gid]
            self.save_data()
            await ctx.send(view=_cv2(f"### {EMOJIS['check']} {EMOJIS['success']} System Halted\n\n> AutoPFP has been successfully disabled for this server."))
        except Exception as e:
            await ctx.send(view=_cv2(f"### {EMOJIS['error']} Error\n\n> Failed to stop AutoPFP: {str(e)}"))

    def cog_unload(self):
        """Clean up when cog is unloaded"""
        try:
            self.pfp_loop.cancel()
        except:
            pass
        if self.session:
            self.bot.loop.create_task(self.session.close())

async def setup(bot):
    await bot.add_cog(AutoPFP(bot))