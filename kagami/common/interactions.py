import discord
from discord import Interaction, InteractionMessage

from common.depr_context_vars import CVar
from discord import Embed, Attachment, File, Webhook, WebhookMessage
from discord.ui import View
from discord.utils import MISSING


async def respond(
        target: Interaction | WebhookMessage, 
        content: str=MISSING, 
        *,
        embeds: list[Embed]=MISSING, 
        attachments: list[Attachment] | list[File]=MISSING, # MISSING sentinel value is used because NONE clears the attachments
        view: View=MISSING,
        ephemeral: bool=False, 
        force_defer: bool=False, 
        thinking: bool=False, 
        send_followup: bool=False, 
        delete_after: float|None=None,
        **kwargs) -> InteractionMessage | WebhookMessage:
    """
    :param target: the Interaction or Webhook object to work with
    :param content: the text content of the message
    :param embeds: list of embeds to send
    :param attachments: list of attachments to send
    :param view: the view to be attached to the message
    :param ephemeral: if the message should be client side
    :param force_defer: attempts to defer and throws an error if it cant
    :param thinking: whether a message should be sent when deferred
    :param send_followup: if the target is an Interaction send a followup
    :param delete_after: automatically deletes the message after a time
    :param kwargs: anything not in the param list that will be passed to sub functions
    :return:
    """
    kwargs.update({
        "target": target,
        "content": content,
        "embeds": embeds,
        "attachments": attachments,
        "view": view,
        "ephemeral": ephemeral,
        "force_defer": force_defer,
        "thinking": thinking,
        "send_followup": send_followup,
        "delete_after": delete_after
    })
    if isinstance(target, Interaction):
        interaction = target
        if force_defer:
            await interaction.response.defer()
            return await interaction.original_response()
        if send_followup:
            followup = interaction.followup
            return await followupRespond(followup, **kwargs)
        else:
            return await interactionRespond(interaction, **kwargs)
    elif isinstance(target, WebhookMessage):
        await followupRespond(target, **kwargs)
    else:
        raise TypeError("parameter: 'target' must be of type Interaction or WebhookMessage")



async def followupRespond(
        followup: Webhook | WebhookMessage, 
        content: str|None=None, *,
        embeds: list[Embed]=MISSING, 
        attachments: list[Attachment] | list[File]=MISSING, 
        view: View=MISSING,
        ephemeral: bool=False, 
        thinking: bool=False, 
        delete_after: float|None=None,
        **kwargs) -> WebhookMessage:
    if attachments is not MISSING:
        new_attachments = []
        for i, attachment in enumerate(attachments):
            if isinstance(attachment, Attachment): 
                new_attachments.append(await attachment.to_file())
            else: 
                new_attachments.append(attachment)
        attachments = new_attachments
    kwargs.update({
        "followup": followup,
        "content": content,
        "embeds": embeds,
        "attachments": attachments,
        "view": view,
        "ephemeral": ephemeral,
        "thinking": thinking,
        "delete_after": delete_after
    })
    if isinstance(followup, Webhook):
        if not (content or embeds or attachments or view): content = "No Content" # pyright lies, this is possible
        message: WebhookMessage = await followup.send(**kwargs)
        assert isinstance(message, WebhookMessage)
        if delete_after: await message.delete(delay=delete_after)
        return message
    elif isinstance(followup, WebhookMessage):
        message = await followup.edit(**kwargs)
        await message.delete(delay=delete_after)
        return message
    else:
        raise TypeError("parameter: 'followup' must be of type Webhook or WebhookMessage")



async def interactionRespond(
        interaction: Interaction, 
        content: str=MISSING, *,
        embeds: list[Embed]=MISSING, 
        attachments: list[Attachment] | list[File]=MISSING, 
        view: View=MISSING,
        ephemeral: bool=False, 
        thinking: bool=False, 
        delete_after: bool|None=None,
        **kwargs) -> InteractionMessage:
    if interaction.response.is_done():
        try:
            message = await interaction.original_response()
        except (discord.HTTPException, discord.ClientException, discord.NotFound) as e:
            message = None
            raise e
        if content or embeds or attachments or view:
            await message.edit(content=content, embeds=embeds, attachments=attachments, view=view, delete_after=delete_after, **kwargs)
        return message
    else:
        if attachments is not MISSING:
            new_attachments: list[File] = []
            for i, attachment in enumerate(attachments):
                if isinstance(attachment, Attachment): 
                    new_attachments.append(await attachment.to_file())
                else: 
                    new_attachments.append(attachment)
            attachments = new_attachments
        if not (content or embeds or attachments or view):
            await interaction.response.defer(ephemeral=ephemeral, thinking=thinking)
            return await interaction.original_response()
        else:
            kwargs.update({
                "content": content,
                "embeds": embeds,
                "files": attachments,
                "view": view,
                "ephemeral": ephemeral,
                "thinking": thinking,
                "delete_after": delete_after
            })
            await interaction.response.send_message(**kwargs)
            # print("sent response")
            return await interaction.original_response()

