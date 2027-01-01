from io import StringIO
from os import wait
from socket import gaierror
import asyncio, time, subprocess
from collections.abc import Coroutine
from types import CoroutineType
from typing import Any, Iterable, override
from discord import Message, StageChannel, TextChannel, Thread, VoiceChannel
import discord.utils
from discord.ext import commands
from discord import app_commands
from discord.abc import Messageable
from bot import Kagami, config
from subprocess import PIPE, Popen, STDOUT
from asyncio.subprocess import Process
from asyncio import StreamReader
import re

from dataclasses import dataclass
from common.tables import Guild, PersistentSettings
from common.database import *
from common.types import MessageableChannel
# from aiosqlite import Connection

from common.logging import setup_logging

type Context = commands.Context[Kagami]

logger = setup_logging(__name__)

config_user = config.get("FACTORIOCHAT_USER", str, "kagami")
config_key = config.get("FACTORIOCHAT_KEY", str)
config_address = config.get("FACTORIOCHAT_ADDRESS", str)
config_log_path = config.get("FACTORIOCHAT_LOG_PATH", str)
config_file_console = config.get("FACTORIOCHAT_FILE_CONSOLE", str, "console.log")
# config_file_main = config.get("FACTORIOCHAT_FILE_SERVER_MAIN", str, "server-main.log")
# config_file_audit = config.get("FACTORIOCHAT_FILE_SERVER_AUDIT", str, "server-audit.log")
config_path_script = config.get("FACTORIOCHAT_PATH_SCRIPT", str)
config_screenname = config.get("FACTORIOCHAT_SCREENNAME", str)

# Can't allocate pseudo-tty anyways so no need for -t
cmds = ["/usr/bin/ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-i", config.ssh_path + config_key, f"{config_user}@{config_address}"]
############### 
# IMPORTANT: The connecting user needs to have an entry in sudoers.d giving it 
#            permission to run commands as the actual user the server is run by.
#            It may be preferable to limit commands beyond what is shown below.
# *Example*
# > kagami ALL=(factorio) NOPASSWD: ALL
###############

class FactorioChat(commands.Cog):
    def __init__(self, bot):
        self.bot: Kagami = bot
        self.channel: MessageableChannel | None = None
        self.chat_relay: ChatRelay | None = None
        self.tasks: list[asyncio.Task[Any]] = []

    async def cog_load(self):
        if self.chat_relay is not None: await self.chat_relay.terminate_processes()
        self.chat_relay = ChatRelay()
        self.tasks.append(self.bot.loop.create_task(self.query_restart()))

    async def save_settings(self, channel_id: int, enabled: bool):
        async with self.bot.dbman.conn() as db:
            # logger.debug("save_settings")
            await PersistentSettings("factoriochat_enabled", enabled).upsert(db)
            await PersistentSettings("factoriochat_channel_id", channel_id).upsert(db)
            await db.commit()

    async def query_settings(self) -> tuple[int, bool]:
        async with self.bot.dbman.conn() as db:
            # logger.debug("query_settings")
            chat_enabled = await PersistentSettings.selectValue(db, "factoriochat_enabled", False)
            channel_id = await PersistentSettings.selectValue(db, "factoriochat_channel_id", None)
        return channel_id, chat_enabled

    async def query_restart(self):
        await self.bot.wait_until_ready()
        channel_id, enabled = await self.query_settings()
        if enabled and (channel:=self.bot.get_channel(channel_id)):
            assert isinstance(channel, Messageable)
            await self.restart_relay(channel)

    def cancel_tasks(self):
        for task in self.tasks:
            task.cancel()
        self.tasks = []

    @override
    async def cog_unload(self) -> None:
        self.cancel_tasks()
        if self.chat_relay is not None:
            await self.chat_relay.stop()
            self.chat_relay = None

    @commands.group()
    async def factoriochat(self, ctx):
        pass

    @factoriochat.command(name="screen", description="Send input via a screen console")
    @commands.is_owner()
    async def screen(self, ctx, *args):
        assert self.chat_relay is not None
        command = " ".join(args)

        ssh_cmd: str = " ".join(cmds)
        proc = await asyncio.create_subprocess_shell(ssh_cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE)
        if command.startswith("/"):
            command = command[1:]
            cmd = f" sudo -u factorio {config_path_script} command {command}\n"
            out, err = await proc.communicate(cmd.encode("utf-8"))
            out = "".join(out.decode("utf-8").splitlines(keepends=True)[8:])

            if len(out) > 2000:
                f = discord.File(StringIO(out), filename="out.txt")
                await ctx.send(f"Sent: `{command}`\nGot:", file=f)
            else:
                await ctx.send(f"Sent: `{command}`\nGot:\n```\n{out}```")
        else:
            cmd = f" sudo -u factorio screen -r {config_screenname} -X eval 'stuff \"{command}\"\\015'\n"
            # proc = await asyncio.create_subprocess_shell(ssh_cmd + cmd, stdin=PIPE, stdout=PIPE)
            # proc = await asyncio.create_subprocess_shell(ssh_cmd, stdin=PIPE, stdout=PIPE)
            out, err = await proc.communicate(cmd.encode("utf-8"))
            await ctx.send(f"Sent: `{command}`")
        # await ctx.send(f"Sent: `{command}`\nGot:\n```\n{out.decode("utf-8")}```")
        # out, err = await proc.communicate(f"sudo -u vintagestory screen -r {vs_chat_screenname} -X eval 'stuff \"{command}\"\\015'\n".encode("utf-8"))

    async def stop_relay(self):
        self.cancel_tasks()
        assert self.chat_relay is not None
        await self.chat_relay.stop()

    async def restart_relay(self, channel: MessageableChannel, send_chats=False):
        new_relay = True
        if self.chat_relay is not None:
            if self.chat_relay.is_relaying: 
                # await self.chat_relay.stop()
                await self.stop_relay()
                logger.info("Stopped the existing Relay")
                if send_chats: await channel.send("`Stopped the existing Relay`")
                new_relay = False
        else:
            self.chat_relay = ChatRelay()
        assert self.chat_relay is not None
        await self.chat_relay.start(self.bot, channel)
        await self.save_settings(channel.id, True)
        if new_relay:
            logger.info("Started the Relay")
            if send_chats: await channel.send("`Started the Relay`")
        else:
            logger.info("Restarted the Relay")
            if send_chats: await channel.send("`Restarted the Relay`")



    @factoriochat.group(name="relay", invoke_without_command=True)
    @commands.is_owner()
    async def relay(self, ctx: Context):
        # assert all(isinstance(ctx.channel, c) for c in MessageableChannel)
        await self.restart_relay(ctx.channel, send_chats=True)

    @relay.command(name="start")
    @commands.is_owner()
    async def start_listening(self, ctx: Context):
        if self.chat_relay is None:
            self.chat_relay = ChatRelay()
        assert self.chat_relay is not None
        if self.chat_relay.is_relaying:
            await ctx.send("`The Relay is already Running`")
            return
        await self.chat_relay.start(self.bot, ctx.channel)
        await self.save_settings(ctx.channel.id, True)
        await ctx.send("`Started the Relay`")

    @relay.command(name="stop")
    @commands.is_owner()
    async def stop_listening(self, ctx):
        if self.chat_relay is None or not self.chat_relay.is_relaying:
            await ctx.send("`The Relay is not Running`")
            return
        assert self.chat_relay is not None
        # await self.chat_relay.stop()
        await self.stop_relay()
        await self.save_settings(ctx.channel.id, False)
        await ctx.send("`Stopped the Relay`")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if self.chat_relay is None: return
        if message.author == self.bot.user: return
        if message.channel != self.chat_relay.relay_channel: return

        if self.chat_relay.is_relaying: 
            await self.chat_relay.relay_discord(message)


class ChatRelay:
    def __init__(self):
        self.proc_log_console: Process | None=None
        self.proc_screen: Process | None=None
        self.ssh_cmd: str = " ".join(cmds)
        self.relay_channel: MessageableChannel | None=None
        self.is_relaying: bool = False
        self.tasks: list[asyncio.Task[Any]] = []

    async def create_proc_log_console(self):
        log_cmd = f" \'sudo -u factorio tail -fn 0 {config_log_path+config_file_console}\'"
        self.proc_log_console = await asyncio.create_subprocess_shell(self.ssh_cmd + log_cmd, stdin=None, stdout=PIPE, stderr=PIPE)

    async def create_proc_screen(self):
        self.proc_screen = await asyncio.create_subprocess_shell(self.ssh_cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE)

    async def create_processes(self):
        try:
            await self.create_proc_log_console()
            await self.create_proc_screen()
        except gaierror as e:
            await self.terminate_processes()
            logger.error(e)
            await asyncio.sleep(5)
            await self.create_processes()

    async def terminate_processes(self):
        if self.proc_log_console is not None:
            self.proc_log_console.terminate()
            await self.proc_log_console.wait()
            self.proc_log_console = None

        if  self.proc_screen is not None: 
            self.proc_screen.terminate()
            await self.proc_screen.wait()
            self.proc_screen = None

    def cancel_tasks(self):
        for task in self.tasks:
            task.cancel()
        self.tasks = []

    async def start(self, bot: Kagami, channel: MessageableChannel):
        await self.create_processes()
        self.relay_channel = channel
        self.is_relaying = True
        self.tasks.append(bot.loop.create_task(self.relay_console()))

    async def stop(self):
        self.cancel_tasks()
        await self.terminate_processes()
        self.relay_channel = None
        self.is_relaying = False

    async def send_to_game(self, command: str):
        if self.proc_screen is None:
            await self.create_proc_screen()
        assert self.proc_screen is not None
        assert self.proc_screen.stdin is not None
        # await self.reset_screen()
        logger.debug(f"send_to_game: {command}")
        # self.proc_screen.stdin.write(f"{command}\n".encode("utf-8"))
        payload = (
            f"sudo -u factorio screen -r {config_screenname} -X "
            f"stuff \"{command}\"\015\n"
        )
        logger.debug(f"send_to_game: payload: {payload}")
        self.proc_screen.stdin.write(payload.encode("utf-8"))
        await self.proc_screen.stdin.drain()

    async def send_to_discord(self, content: str):
        assert self.relay_channel is not None
        await self.relay_channel.send(content)

    async def relay_discord(self, message: discord.Message):
        if not self.is_relaying: return
        content = message.content
        logger.debug(f"relay_discord: [{message.author.name}] : {content}")
        # await self.send_to_game(f"Discord: [{message.author.name}] ~ {content}")
        await self.send_to_game(f"[{message.author.name}] : {content}")

    async def next_line(self, reader: StreamReader) -> str | None:
        raw_line = await reader.readline()
        if len(raw_line) == 0: return
        line = raw_line.decode("utf-8")
        # logger.debug(f"listen_for: {line}")
        return line

    async def relay_console(self):
        assert self.proc_log_console is not None
        assert   self.proc_log_console.stdout is not None
        reader = self.proc_log_console.stdout

        p_chat  = r"^\d{4}-\d{1,2}-\d{1,2} \d{2}:\d{2}:\d{2} \[CHAT\] (?!<server>)(.*)"
        p_other = r"^\d{4}-\d{1,2}-\d{1,2} \d{2}:\d{2}:\d{2} \[(JOIN|LEAVE|DEATH|PROMOTE)\] (.*)"
        p_shout = r"^\d{4}-\d{1,2}-\d{1,2} \d{2}:\d{2}:\d{2} \[SHOUT\] (.*)"
        while self.is_relaying:
            line = await self.next_line(reader)
            logger.debug(f"relay_console: {line}")
            if line is None: continue
            if m:=re.match(p_chat, line):
                await self.send_to_discord(f"{m.group(1)}")
            if m:=re.match(p_other, line):
                await self.send_to_discord(f"*{m.group(2)}*")
            if m:=re.match(p_shout, line):
                await self.send_to_discord(f"**{m.group(1)}**")

async def setup(bot: Kagami):
    await bot.add_cog(FactorioChat(bot))
    await bot.dbman.setup(__name__)

