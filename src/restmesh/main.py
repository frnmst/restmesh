# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import argparse
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Annotated, Any, Optional

import meshtastic.serial_interface
import re2 as re
import uvicorn
import valkey
import valkey.asyncio as valkey_asyncio
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, model_validator

from . import (cache, data_types, exceptions, http_exceptions, meshtastic,
               requests, responses, settings, validators)
from .__about__ import __version__

MESSAGE_QUEUE_SIZE_BEFORE_HTTP_429: int = 10

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(module)s:%(lineno)d]: %(message)s'
)


# https://fastapi.tiangolo.com/advanced/events/#lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Basic settings.
    app.state.settings = settings.settings_config

    # The modem Meshtastic instance.
    app.state.radio = None

    # The modem device path.
    app.state.radio_serial_dev = str(app.state.settings.radio_serial_path)

    app.state.running: bool = True

    # Main event loop.
    app.state.fastapi_loop = asyncio.get_running_loop()

    # Cache.
    # Avoid using raw bytes with decode_responses=True.
    app.state.valkey_client = valkey_asyncio.Valkey(
        host=str(app.state.settings.valkey_host),
        port=app.state.settings.valkey_port,
        decode_responses=True)

    reconnect_task = asyncio.create_task(
        meshtastic.meshtastic_reconnector(app))
    app.state.packet_queue = asyncio.Queue(
        maxsize=MESSAGE_QUEUE_SIZE_BEFORE_HTTP_429)
    worker_task = asyncio.create_task(meshtastic.meshtastic_packet_worker(app))

    yield

    app.state.running = False

    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        logging.info('Meshtastic worker task closed')

    reconnect_task.cancel()
    try:
        await reconnect_task
    except asyncio.CancelledError:
        logging.info('Meshtastic reconnect task closed')

    if app.state.radio:
        app.state.radio.close()
        logging.info('Radio connection closed')

    # Close valkey.
    try:
        await app.state.valkey_client.aclose()
        logging.info('Valkey connection closed')
    except valkey.exceptions.ValkeyError as e:
        logging.error(f'unable to close Valkey: {e}')


app = FastAPI(title='restmesh',
              description='Stateless thread-safe REST API for Meshtastic.',
              version=__version__,
              lifespan=lifespan)


def apply_regex_truncate_mtu(cls: Any, data: Any) -> Any:
    r"""Type validation is applied after this method."""
    if isinstance(data, dict):
        try:
            text: str = data.get('text', None)
            regex: dict = data.get('regex_subst', {
                'pattern': None,
                'subst': None
            })
            pattern: str = regex.get('pattern', None)
            subst: str = regex.get('subst', None)
        except (ValueError, AttributeError) as e:
            logging.error(f'cannot parse data: {e}')
            return None

        if text is not None and isinstance(text, str):
            if (isinstance(regex, dict) and pattern is not None
                    and subst is not None and isinstance(pattern, str)
                    and isinstance(subst, str)):
                try:
                    text = re.sub(pattern, subst, text)
                except re.error:
                    # Delegate error to the RegexSubst field validator.
                    pass

            data['text'] = validators.truncate_to_meshtastic_mtu(text)

    return data


class BaseTextPayload(BaseModel):
    save_in_cache: data_types.SaveInCache = True
    cache_label: data_types.CreatableCacheLabel = 'default'
    cache_ttl_seconds: data_types.CacheTTLSeconds = 86400


class CommonTextPayload(BaseTextPayload):
    regex_subst: Optional[data_types.RegexSubst] = None

    @model_validator(mode='before')
    @classmethod
    def apply_regex_then_truncate_to_mtu(cls, data: Any) -> Any:
        return apply_regex_truncate_mtu(cls, data)


class SimpleCommonTextPayload(CommonTextPayload):
    text: data_types.TextMessagePayload
    want_ack: data_types.WantAck = True
    port_num: data_types.PortNum = 1


class ChannelBroadcastPayload(SimpleCommonTextPayload):
    pass


class NodeDirectPayload(SimpleCommonTextPayload):
    want_response: data_types.WantResponse = False


class AppriseCommonTextPayload(BaseTextPayload):
    r"""Create an Apprise Payload.

    ..note:: Apprise only supports flat key-values, not nested objects.
    """

    version: data_types.AppriseJsonSchemaVersion
    title: data_types.AppriseNotificationTitle = ''
    message: data_types.TextMessagePayload
    type: data_types.AppriseNotificationType = 'info'
    attachment: list = Field(default=[],
                             description='Unused parameter native to Apprise')
    want_ack: data_types.WantAck = True
    port_num: data_types.PortNum = 1
    re_pattern: data_types.RePattern = ''
    re_subst: data_types.ReSubst = ''

    @model_validator(mode='before')
    @classmethod
    def apply_regex_then_truncate_to_mtu(cls, data: Any) -> Any:
        # Manually validate the pattern regex.
        data_types.RegexSubst.model_validate({
            'pattern':
            data.get('re_pattern', ''),
            'subst':
            data.get('re_subst', ''),
        })

        # Normalize to use the same structure as CommonTextPayload.
        data['regex_subst'] = {
            'pattern': data.get('re_pattern', ''),
            'subst': data.get('re_subst', ''),
        }
        data['text'] = data['message']

        # Cleanup and replace.
        data = apply_regex_truncate_mtu(cls, data)
        data['message'] = data['text']

        # Delete invalid fields.
        del data['regex_subst']
        del data['text']

        return data


class AppriseJsonChannelBroadcastPayload(AppriseCommonTextPayload):
    pass


class AppriseJsonNodeDirectPayload(AppriseCommonTextPayload):
    want_response: data_types.WantResponse = False


class MotdPayload(BaseModel):
    message: data_types.TextMessagePayload

    @model_validator(mode='before')
    @classmethod
    def truncate_to_mtu(cls, data: Any) -> Any:
        data['message'] = validators.truncate_to_meshtastic_mtu(
            data['message'])
        return data


@app.post('/api/v1/channels/{channel_index}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          summary='Send a message to a channel',
          response_model=responses.MeshActionResponse,
          responses=responses.RADIO_EXTRA_ERROR_RESPONSES,
          tags=['Core Send Messages'])
async def send_text_to_channel(
        payload: ChannelBroadcastPayload, request: Request,
        channel_index: data_types.ChannelIndex
) -> responses.MeshActionResponse:
    """Broadcast a text message to a specific mesh channel."""
    is_truncated: bool = validators.truncated_message.get()
    validators.truncated_message.set(False)

    packet, _, status, extra_error, saved_in_cache = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.text,
        destination_id=0xffffffff,
        channel_index=channel_index,
        want_ack=payload.want_ack,
        want_response=False,
        port_num=payload.port_num,
        save_in_cache=payload.save_in_cache,
        cache_label=payload.cache_label,
        cache_ttl_seconds=payload.cache_ttl_seconds)
    return responses.MeshActionResponse(
        status=status,
        extra_error=extra_error,
        routing_mode='broadcast',
        packet=responses.MeshPacketDetails(**packet),
        truncated=is_truncated,
        saved_in_cache=saved_in_cache)


@app.post('/api/v1/nodes/{node_target}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=responses.MeshActionResponse,
          responses=responses.RADIO_EXTRA_ERROR_RESPONSES,
          tags=['Core Send Messages'])
async def send_text_to_node(
        payload: NodeDirectPayload, request: Request,
        node_target: data_types.NodeTarget) -> responses.MeshActionResponse:
    """Send a DM text to a node via nodeId string or nodeNum integer."""
    is_truncated: bool = validators.truncated_message.get()
    validators.truncated_message.set(False)

    packet, _, status, extra_error, saved_in_cache = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.text,
        destination_id=node_target,
        channel_index=0,
        want_ack=payload.want_ack,
        want_response=payload.want_response,
        port_num=payload.port_num,
        save_in_cache=payload.save_in_cache,
        cache_label=payload.cache_label,
        cache_ttl_seconds=payload.cache_ttl_seconds)
    return responses.MeshActionResponse(
        status=status,
        extra_error=extra_error,
        routing_mode='direct',
        packet=responses.MeshPacketDetails(**packet),
        truncated=is_truncated,
        saved_in_cache=saved_in_cache)


@app.post('/api/v1/integrations/apprise/channels/{channel_index}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=responses.MeshActionResponse,
          responses=responses.RADIO_EXTRA_ERROR_RESPONSES,
          tags=['Integrations Send Messages'])
async def apprise_gateway_adapter_send_text_channel(
        payload: AppriseJsonChannelBroadcastPayload,
        channel_index: data_types.ChannelIndex
) -> responses.MeshActionResponse:
    """Adapter gateway."""
    is_truncated: bool = validators.truncated_message.get()
    validators.truncated_message.set(False)

    packet, _, status, extra_error, saved_in_cache = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.message,
        destination_id=0xffffffff,
        channel_index=channel_index,
        want_ack=payload.want_ack,
        want_response=False,
        port_num=payload.port_num,
        save_in_cache=payload.save_in_cache,
        cache_label=payload.cache_label,
        cache_ttl_seconds=payload.cache_ttl_seconds)
    return responses.MeshActionResponse(
        status=status,
        extra_error=extra_error,
        routing_mode='broadcast',
        packet=responses.MeshPacketDetails(**packet),
        truncated=is_truncated,
        saved_in_cache=saved_in_cache)


@app.post('/api/v1/integrations/apprise/nodes/{node_target}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=responses.MeshActionResponse,
          responses=responses.RADIO_EXTRA_ERROR_RESPONSES,
          tags=['Integrations Send Messages'])
async def apprise_gateway_adapter_send_text_node(
        payload: AppriseJsonNodeDirectPayload, request: Request,
        node_target: data_types.NodeTarget) -> responses.MeshActionResponse:
    """Adapter gateway."""
    is_truncated: bool = validators.truncated_message.get()
    validators.truncated_message.set(False)

    packet, _, status, extra_error, saved_in_cache = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.message,
        destination_id=node_target,
        channel_index=0,
        want_ack=payload.want_ack,
        want_response=payload.want_response,
        port_num=payload.port_num,
        save_in_cache=payload.save_in_cache,
        cache_label=payload.cache_label,
        cache_ttl_seconds=payload.cache_ttl_seconds)
    return responses.MeshActionResponse(
        status=status,
        extra_error=extra_error,
        routing_mode='direct',
        packet=responses.MeshPacketDetails(**packet),
        truncated=is_truncated,
        saved_in_cache=saved_in_cache)


@app.get(
    '/api/v1/messages',
    status_code=status.HTTP_200_OK,
    summary='Get sent messages from cache',
    response_model=data_types.CachedMessagesResponse,
    responses=responses.GET_CACHED_MESSAGES_EXTRA_ERROR_RESPONSES,
    tags=['Sent messages'],
)
async def get_messages(
    params: Annotated[requests.MessagesFilterParams,
                      Query()]
) -> data_types.CachedMessagesResponse:
    """Retrieve the latest messages for a specific label from the cache."""
    try:
        # The function returns a list[tuple[str, str]] which is translated
        # to data_types.CachedMessagesResponse.
        return await cache.valkey_get_messages(params.cache_label,
                                               params.limit, app)
    except exceptions.ValkeyCacheUnavailable:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503


@app.put(
    '/api/v1/motd',
    status_code=status.HTTP_200_OK,
    summary='Set the Message Of The Day',
    response_model=responses.DbMOTDResponse,
    responses=responses.PUT_MOTD_RESPONSES,
    tags=['Message Of The Day'],
)
async def set_motd(
    payload: MotdPayload,
    request: Request,
    response: Response,
) -> responses.DbMOTDResponse:
    """Set a fixed MOTD in the cache."""
    is_truncated: bool = validators.truncated_message.get()
    validators.truncated_message.set(False)

    try:
        is_created: bool = await cache.valkey_set_motd(payload.message,
                                                       is_truncated, app)
        if is_created:
            response.status_code = status.HTTP_201_CREATED

        return responses.DbMOTDResponse(
            status='created' if is_created else 'updated',
            message=payload.message,
            truncated=is_truncated)
    except exceptions.ValkeyCacheUnavailable:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503


@app.get(
    '/api/v1/motd',
    status_code=status.HTTP_200_OK,
    summary='Get the Message Of The Day',
    response_model=responses.DbMOTDResponse,
    responses=responses.GET_MOTD_RESPONSES,
    tags=['Message Of The Day'],
)
async def get_motd(request: Request) -> responses.DbMOTDResponse:
    """Retrieve the current MOTD from the cache."""
    message: str | None
    is_truncated: bool

    try:
        message, is_truncated = await cache.valkey_get_motd(app)

        if message is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='No MOTD currently set',
            )

        return responses.DbMOTDResponse(
            status='retrieved',
            message=message,
            truncated=is_truncated,
        )
    except exceptions.ValkeyCacheUnavailable:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503


@app.delete(
    '/api/v1/motd',
    status_code=status.HTTP_204_NO_CONTENT,
    summary='Delete the Message Of The Day',
    responses=responses.DELETE_MOTD_RESPONSES,
    tags=['Message Of The Day'],
)
async def remove_motd(request: Request) -> None:
    """Remove the current MOTD from the cache."""
    try:
        await cache.valkey_delete_motd(app)
    except exceptions.ValkeyCacheUnavailable:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503


@app.get(
    '/api/v1/channels',
    status_code=status.HTTP_200_OK,
    summary='Get local channel info',
    response_model=list[responses.ChannelResponse],
    responses=responses.RADIO_EXTRA_ERROR_RESPONSES,
    tags=['Configuration'],
)
async def get_channels() -> list[responses.ChannelResponse]:
    """Retrieve the latest messages for a specific label from the cache."""
    # The function returns a list[dict[int, str, str]] which is translated
    # to data_types.CachedMessagesResponse.
    return await meshtastic.meshtastic_get_channels(app)


def cli(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(
        description='restmesh: stateless thread-safe REST API for Meshtastic')
    parser.add_argument(
        '--version',
        action='version',
        version=__version__,
    )
    parser.add_argument(
        '--host',
        type=str,
        default=str(settings.settings_config.host),
        help=
        f'server host listening address (default: {settings.settings_config.host})'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=settings.settings_config.port,
        help=f'server listening port (default: {settings.settings_config.port})'
    )
    parser.add_argument(
        '--radio-serial-path',
        type=str,
        default=str(settings.settings_config.radio_serial_path),
        help=
        f'path of the USB serial device radio (default: {settings.settings_config.radio_serial_path})'
    )
    parser.add_argument(
        '--valkey-host',
        type=str,
        default=str(settings.settings_config.valkey_host),
        help=
        f'host of the valkey server (default: {settings.settings_config.valkey_host})'
    )
    parser.add_argument(
        '--valkey-port',
        type=int,
        default=settings.settings_config.valkey_port,
        help=
        f'port of the valkey server (default: {settings.settings_config.valkey_port})'
    )

    args = parser.parse_args(argv)

    # Update settings with overrides.
    settings.settings_config = settings.Settings(**vars(args))

    logging.info(f'restmesh version {__version__}')
    uvicorn.run('restmesh.main:app',
                host=args.host,
                port=args.port,
                reload=False)


if __name__ == '__main__':
    cli()
