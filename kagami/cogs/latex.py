import discord
from discord import app_commands
from discord._types import ClientT
from discord.app_commands.models import app_command_option_factory
from discord.ext import commands
from discord.app_commands import Transformer, Group, Transform, Choice
from discord.ext.commands import GroupCog

from io import BytesIO 
import matplotlib.pyplot as plt
from common.interactions import respond

from bot import Kagami

type Interaction = discord.Interaction[Kagami]

class Latex(GroupCog, name="LaTeX"):
    def __init__(self, bot: Kagami):
        self.bot: Kagami = bot

    async def cog_unload(self) -> None:
        pass

    # render = Group(name="render", description="commands for rendering latex")

    @app_commands.command(name="render", description="Render from raw TeX input")
    async def render(self, interaction: Interaction, text: str):
        plt.plot()
        plt.text(0.5, 0.5, f"${text}$")

        buffer = BytesIO()
        plt.savefig(buffer);
        buffer.seek(0)
        await respond(interaction, attachments=[discord.File(fp=buffer, filename="tex.png")])
        


