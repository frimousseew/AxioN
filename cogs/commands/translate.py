import discord
from discord.ext import commands
from deep_translator import GoogleTranslator
from discord import ui

# ─── V2 Layout Helper ────────────────────────────────────────────────────────
def v2_msg(title: str, description: str, author=None, content: str = None) -> ui.LayoutView:
    view = ui.LayoutView()
    c = ui.Container()
    text = ""
    
    if content:
        text += f"{content}\n\n"
    if title:
        text += f"### {title}\n"
    text += description
    
    c.add_item(ui.TextDisplay(text))
    
    if author:
        c.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
        c.add_item(ui.TextDisplay(f"-#  Requested by {author.display_name} "))
        
    view.add_item(c)
    return view

class TranslateCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        name="hinglish",
        help="Translate informal Hinglish to proper English.",
        usage="!hinglish chlo udhr chat active krlo idhr nai"
    )
    async def hinglish(self, ctx: commands.Context, *, text: str = None):
        if not text:
            return await ctx.reply(
                view=v2_msg("<:warning:1474412006932222095> Missing Input", "Please provide some Hinglish text to translate."),
                ephemeral=True if ctx.interaction else False
            )

        # Initial status message
        msg = await ctx.reply(
            "🔄 Translating Hinglish...",
            ephemeral=True if ctx.interaction else False
        )

        try:
            # Translation using deep-translator (Google)
            translated = GoogleTranslator(source="auto", target="en").translate(text)

            # Build CV2 Layout
            view = ui.LayoutView()
            container = ui.Container()
            
            # Header
            container.add_item(ui.TextDisplay("### 🗣 Hinglish → English"))
            
            # Original Text Section
            container.add_item(ui.TextDisplay(f"**Original:**\n{text}"))
            
            # Visual Separator
            container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
            
            # Translated Text Section
            container.add_item(ui.TextDisplay(f"**Translated:**\n{translated}"))
            
            # Footer
            container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))
            container.add_item(ui.TextDisplay(f"-#  Requested by {ctx.author.display_name} "))
            
            view.add_item(container)

            # Edit the original "Translating..." message with the new view
            await msg.edit(content=None, view=view)

        except Exception as e:
            await msg.edit(
                content=None, 
                view=v2_msg("<:hedwig_wrong:1575869075660214303> Translation Error", f"An error occurred: `{str(e)}`")
            )

async def setup(bot):
    await bot.add_cog(TranslateCog(bot))