import discord
from discord import app_commands
from discord._types import ClientT
from discord.app_commands.models import app_command_option_factory
from discord.ext import commands
from discord.app_commands import Transformer, Group, Transform, Choice
from discord.ext.commands import GroupCog

from io import BytesIO 
from discord.webhook.async_ import interaction_message_response_params
import matplotlib.pyplot as plt
plt.rcParams['text.usetex'] = True
plt.rcParams["text.latex.preamble"] = r"\usepackage{amsmath}"

from common.interactions import respond

from bot import Kagami

type Interaction = discord.Interaction[Kagami]

class Latex(GroupCog, name="latex"):
    def __init__(self, bot: Kagami):
        self.bot: Kagami = bot

    async def cog_unload(self) -> None:
        pass

    # render = Group(name="render", description="commands for rendering latex")

    @app_commands.command(name="render", description="Render from raw TeX input")
    async def render(self, interaction: Interaction, text: str):
        await respond(interaction)
        # TODO: Add a modal dialogue to set preamble and paste large amounts of text
        fig = plt.figure(dpi=200)
        fig.text(0, 0, f"{text}", fontsize=12, color="white")
        buffer = BytesIO()
        fig.savefig(buffer, transparent=True,bbox_inches="tight", pad_inches=0.05, format="png");
        buffer.seek(0)
        embed = discord.Embed().set_image(url="attachment://tex.png")
        await respond(interaction, attachments=[discord.File(fp=buffer, filename="tex.png")], embed=[embed])

    @app_commands.command(name="math", description="Equivalent to putting everything inside $$...$$")
    async def math(self, interaction: Interaction, test: str):
        assert(False) # TODO: Implement this




async def setup(bot: Kagami):
    await bot.add_cog(Latex(bot))
