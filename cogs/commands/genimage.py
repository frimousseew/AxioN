import discord
from discord.ext import commands
from discord import ui
import aiohttp
import io
import asyncio
from utils.Tools import *
from PIL import Image

# Replace these with your actual Cloudflare details
CF_ACCOUNT_ID = "lll"
CF_API_TOKEN = "lll"

class GenImageView(ui.View):
    def __init__(self, author, image_bytes, prompt, bot):
        super().__init__(timeout=120)
        self.author = author
        self.image_bytes = image_bytes
        self.prompt = prompt
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user != self.author:
            await interaction.response.send_message("<:hedwig_wrong:1575869075660214303> This is not your imagination!", ephemeral=True)
            return False
        return True

    @ui.select(
        placeholder="Choose Image Format",
        options=[
            discord.SelectOption(label="PNG", description="High quality, lossless", emoji="🖼️"),
            discord.SelectOption(label="JPG", description="Compressed, smaller size", emoji="📸"),
            discord.SelectOption(label="WEBP", description="Modern web format", emoji="🌐"),
        ]
    )
    async def convert_format(self, interaction: discord.Interaction, select: ui.Select):
        format_ext = select.values[0].lower()
        await interaction.response.defer(ephemeral=True)
        
        img = Image.open(io.BytesIO(self.image_bytes))
        output = io.BytesIO()
        
        save_format = "JPEG" if format_ext == "jpg" else format_ext.upper()
        img.save(output, format=save_format)
        output.seek(0)
        
        file = discord.File(fp=output, filename=f"axion_ai.{format_ext}")
        await interaction.followup.send(f"<:Lovebite_Tick:1575858735887159316> Here is your image in **{format_ext.upper()}** format:", file=file, ephemeral=True)

    @ui.button(style=discord.ButtonStyle.gray, emoji="<:delete:1462107077370708108>", row=2)
    async def delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.message.delete()

class ImageGen(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31
        self.session = aiohttp.ClientSession(headers={"Authorization": f"Bearer {CF_API_TOKEN}"})

    def cog_unload(self):
        asyncio.create_task(self.session.close())

    @commands.hybrid_command(
        name="genimage",
        help="Generate an AI image with format options",
        usage="genimage <prompt>"
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 60, commands.BucketType.user) # Cooldown set to 60 seconds
    async def genimage(self, ctx, *, prompt: str):
        wait_embed = discord.Embed(
            description=f"<:MekoChannel:1575877763565625475> **Generating:** `{prompt}`\n*Processing via AxioN AI...*",
            color=self.color
        )
        msg = await ctx.send(embed=wait_embed)

        url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/stabilityai/stable-diffusion-xl-base-1.0"

        try:
            async with self.session.post(url, json={"prompt": prompt}) as response:
                if response.status == 200:
                    image_data = await response.read()
                    file = discord.File(io.BytesIO(image_data), filename="axion_ai.png")
                    
                    embed = discord.Embed(color=self.color)
                    embed.set_author(name="AxioN AI | Image Generated", icon_url=ctx.author.display_avatar.url)
                    embed.set_thumbnail(url=ctx.author.display_avatar.url)
                    embed.description = (
                        f"<:Commands:1462107056290140286> **Prompt:** {prompt}\n"
                        f"<:MekoRoleYellow:1575877476889006122> **Artist:** {ctx.author.mention}\n"
                        f"<:MekoRuby:1575915031881588916> **Status:** `Success` <:Lovebite_Tick:1575858735887159316>"
                    )
                    embed.set_image(url="attachment://axion_ai.png")
                    embed.set_footer(text="Select a format below to download specific versions", icon_url=self.bot.user.display_avatar.url)
                    embed.timestamp = discord.utils.utcnow()
                    
                    view = GenImageView(ctx.author, image_data, prompt, self.bot)
                    
                    # Fix for 'List Index Out of Range': 
                    # Delete the loading message and send a fresh message with the file.
                    try: await msg.delete()
                    except: pass
                    
                    final_msg = await ctx.send(embed=embed, file=file, view=view)
                    
                    # Safely add the Download Button once the message is sent and attachment URL exists
                    if final_msg.attachments:
                        view.add_item(ui.Button(
                            label="Download HD", 
                            url=final_msg.attachments[0].url, 
                            style=discord.ButtonStyle.link, 
                            row=2
                        ))
                        await final_msg.edit(view=view)

                else:
                    error_json = await response.json()
                    await msg.edit(content=f"<:hedwig_wrong:1575869075660214303> **AI Error:** Cloudflare returned `{response.status}`")
        
        except Exception as e:
            # Fallback error message if something goes wrong
            try: await msg.edit(content=f"<:hedwig_wrong:1575869075660214303> **Generation Failed.** Please try a different prompt.")
            except: pass
            print(f"Error in genimage: {e}")

async def setup(bot):
    await bot.add_cog(ImageGen(bot))