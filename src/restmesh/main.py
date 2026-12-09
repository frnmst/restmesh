# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import argparse
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

import meshtastic.serial_interface
import re2 as re
import uvicorn
import valkey.asyncio as valkey_asyncio
from fastapi import FastAPI, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, model_validator

from . import cache, data_types, http_exceptions, meshtastic
from .__about__ import __version__

MESHTASTIC_SERIAL_DEV: str = '/dev/ttyUSB0'
MESSAGE_QUEUE_SIZE_BEFORE_HTTP_429: int = 10
VALKEY_HOST: str = 'localhost'
VALKEY_PORT: int = 6379

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(module)s:%(lineno)d]: %(message)s'
)


class DetailResponse(BaseModel):
    """FastAPI error response schema."""

    detail: str


class RadioErrorResponse(BaseModel):
    detail: str = Field(default='Meshtastic radio problem')


class QueueErrorResponse(BaseModel):
    detail: str = Field(default=http_exceptions.QUEUE_FULL_429.detail)


SEND_MESSAGE_EXTRA_ERROR_RESPONSES: dict = {
    503: {
        'model':
        RadioErrorResponse,
        'description':
        'Meshtastic radio problem. Different errors can be returned.',
    },
    http_exceptions.QUEUE_FULL_429.status_code: {
        'model':
        QueueErrorResponse,
        'description':
        'Unable to handle more requests because the FIFO queue is full',
    }
}


# https://fastapi.tiangolo.com/advanced/events/#lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    # The modem Meshtastic instance.
    app.state.radio = None

    # The modem device path.
    app.state.radio_serial_dev = MESHTASTIC_SERIAL_DEV
    app.state.running: bool = True

    # Main event loop.
    app.state.fastapi_loop = asyncio.get_running_loop()

    # Cache.
    # Avoid using raw bytes with decode_responses=True.
    app.state.valkey_client = valkey_asyncio.Valkey(host='localhost',
                                                    port=6379,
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


app = FastAPI(title='restmesh',
              description='Stateless thread-safe REST API for Meshtastic.',
              version=__version__,
              lifespan=lifespan)


def apply_regex_truncate_mtu(cls: Any, data: Any) -> Any:
    r"""Type validation is applied after this method."""
    if isinstance(data, dict):
        text: str = data.get('text')
        regex: dict = data.get('regex_subst', {'pattern': None, 'subst': None})
        pattern: str = regex.get('pattern', None)
        subst: str = regex.get('subst', None)

        if isinstance(text, str):
            if (isinstance(regex, dict) and pattern is not None
                    and subst is not None and isinstance(pattern, str)
                    and isinstance(subst, str)):
                try:
                    text = re.sub(pattern, subst, text)
                except re.error:
                    # Delegate error to the RegexSubst field validator.
                    pass

            data['text'] = data_types.truncate_to_meshtastic_mtu(text)

    return data


class CommonTextPayload(BaseModel):
    regex_subst: Optional[data_types.RegexSubst] = None
    save_in_cache: data_types.SaveInCache = True
    cache_label: data_types.CacheLabel = 'default'
    cache_ttl_seconds: data_types.CacheTTLSeconds = 86400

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


class AppriseCommonTextPayload(CommonTextPayload):
    version: data_types.AppriseJsonSchemaVersion
    title: data_types.AppriseNotificationTitle = ''
    message: data_types.TextMessagePayload
    type: data_types.AppriseNotificationType = 'info'
    attachment: list = Field(default=[], description='Unused parameter')
    want_ack: data_types.WantAck = True
    port_num: data_types.PortNum = 1


class AppriseJsonChannelBroadcastPayload(AppriseCommonTextPayload):
    pass


class AppriseJsonNodeDirectPayload(AppriseCommonTextPayload):
    want_response: data_types.WantResponse = False


class MotdPayload(BaseModel):
    message: data_types.TextMessagePayload

    @model_validator(mode='before')
    @classmethod
    def truncate_to_mtu(cls, data: Any) -> Any:
        data['message'] = data_types.truncate_to_meshtastic_mtu(
            data['message'])
        return data


# Response schemas.
class MeshPacketDetails(BaseModel):
    id: int
    from_node: int | str = Field(alias='from')
    to_node: int | str = Field(alias='to')
    channel: data_types.ChannelIndex
    port_num: data_types.PortNum
    text: str = Field(description='The message sent to the mesh')
    want_ack: data_types.WantAck
    want_response: data_types.WantResponse


class MeshActionResponse(BaseModel):
    status: data_types.MeshActionResponseStatus
    routing_mode: data_types.MeshActionResponseRoutingMode
    packet: MeshPacketDetails = Field(description='Packet data from radios')
    on_response_callback_payload: dict[str, Any] | None = None
    truncated: data_types.MeshActionResponseTruncated = False


class DbMOTDResponse(BaseModel):
    status: data_types.DbMOTDResponseStatus
    message: str = Field(description='The MOTD')
    truncated: data_types.MeshActionResponseTruncated = False


@app.post('/api/v1/channels/{channel_index}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          summary='Send a message to a channel',
          response_model=MeshActionResponse,
          responses=SEND_MESSAGE_EXTRA_ERROR_RESPONSES,
          tags=['Core Send'])
async def send_text_to_channel(
        payload: ChannelBroadcastPayload, request: Request,
        channel_index: data_types.ChannelIndex) -> MeshActionResponse:
    """Broadcast a text message to a specific mesh channel."""
    is_truncated: bool = data_types.truncated_message.get()
    data_types.truncated_message.set(False)

    packet, _ = await meshtastic.meshtastic_send_text(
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
    return MeshActionResponse(status='success',
                              routing_mode='broadcast',
                              packet=MeshPacketDetails(**packet),
                              truncated=is_truncated)


@app.post('/api/v1/nodes/{node_target}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=MeshActionResponse,
          responses=SEND_MESSAGE_EXTRA_ERROR_RESPONSES,
          tags=['Core Send'])
async def send_text_to_node(
        payload: NodeDirectPayload, request: Request,
        node_target: data_types.NodeTarget) -> MeshActionResponse:
    """Send a DM text to a node via nodeId string or nodeNum integer."""
    is_truncated: bool = data_types.truncated_message.get()
    data_types.truncated_message.set(False)

    packet, _ = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.text,
        destination_id=node_target,
        channel_index=0,
        want_ack=payload.want_ack,
        want_response=payload.want_response,
        port_num=payload.port_num)
    return MeshActionResponse(status='success',
                              routing_mode='direct',
                              packet=MeshPacketDetails(**packet),
                              truncated=is_truncated)


@app.post('/api/v1/integrations/apprise/channels/{channel_index}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=MeshActionResponse,
          responses=SEND_MESSAGE_EXTRA_ERROR_RESPONSES,
          tags=['Integrations'])
async def apprise_gateway_adapter_send_text_channel(
        payload: AppriseJsonChannelBroadcastPayload,
        channel_index: data_types.ChannelIndex) -> MeshActionResponse:
    """Adapter gateway."""
    is_truncated: bool = data_types.truncated_message.get()
    data_types.truncated_message.set(False)

    packet, _ = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.message,
        destination_id=0xffffffff,
        channel_index=channel_index,
        want_ack=payload.want_ack,
        want_response=False,
        port_num=payload.port_num)
    return MeshActionResponse(status='success',
                              routing_mode='broadcast',
                              packet=MeshPacketDetails(**packet),
                              truncated=is_truncated)


@app.post('/api/v1/integrations/apprise/nodes/{node_target}/messages',
          status_code=status.HTTP_202_ACCEPTED,
          response_model=MeshActionResponse,
          responses=SEND_MESSAGE_EXTRA_ERROR_RESPONSES,
          tags=['Integrations'])
async def apprise_gateway_adapter_send_text_node(
        payload: AppriseJsonNodeDirectPayload, request: Request,
        node_target: data_types.NodeTarget) -> MeshActionResponse:
    """Adapter gateway."""
    is_truncated: bool = data_types.truncated_message.get()
    data_types.truncated_message.set(False)

    packet, _ = await meshtastic.meshtastic_send_text(
        app=app,
        text=payload.message,
        destination_id=node_target,
        channel_index=0,
        want_ack=payload.want_ack,
        want_response=payload.want_response,
        port_num=payload.port_num)
    return MeshActionResponse(status='success',
                              routing_mode='direct',
                              packet=MeshPacketDetails(**packet),
                              truncated=is_truncated)


@app.put(
    '/api/v1/motd',
    status_code=status.HTTP_200_OK,
    summary='Set the Message Of The Day',
    response_model=DbMOTDResponse,
    responses={
        status.HTTP_200_OK: {
            'description': 'MOTD updated',
            'content': {
                'application/json': {
                    'example': {
                        'status': 'updated',
                        'message': 'string',
                        'truncated': False,
                    }
                }
            },
        },
        status.HTTP_201_CREATED: {
            'description': 'MOTD created',
            'model': DbMOTDResponse,
            'content': {
                'application/json': {
                    'example': {
                        'status': 'created',
                        'message': 'string',
                        'truncated': False,
                    }
                }
            },
        },
    },
    tags=['Message Of The Day'],
)
async def set_motd(
    payload: MotdPayload,
    request: Request,
    response: Response,
) -> DbMOTDResponse:
    """Set a fixed MOTD in the cache."""
    is_truncated: bool = data_types.truncated_message.get()
    data_types.truncated_message.set(False)

    is_created: bool = await cache.valkey_set_motd(payload.message,
                                                   is_truncated, app)
    if is_created:
        response.status_code = status.HTTP_201_CREATED

    return DbMOTDResponse(status='created' if is_created else 'updated',
                          message=payload.message,
                          truncated=is_truncated)


@app.get(
    '/api/v1/motd',
    status_code=status.HTTP_200_OK,
    summary='Get the Message Of The Day',
    response_model=DbMOTDResponse,
    responses={
        status.HTTP_200_OK: {
            'description': 'MOTD retrieved',
            'content': {
                'application/json': {
                    'example': {
                        'status': 'retrieved',
                        'message': 'string',
                        'truncated': False,
                    }
                }
            },
        },
        status.HTTP_404_NOT_FOUND: {
            'description': 'No MOTD currently set',
        },
    },
    tags=['Message Of The Day'],
)
async def get_motd(request: Request, ) -> DbMOTDResponse:
    """Retrieve the current MOTD from the cache."""
    message: str | None
    is_truncated: bool
    message, is_truncated = await cache.valkey_get_motd(app)

    if message is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='No MOTD currently set',
        )

    return DbMOTDResponse(
        status='retrieved',
        message=message,
        truncated=is_truncated,
    )


@app.delete(
    '/api/v1/motd',
    status_code=status.HTTP_204_NO_CONTENT,
    summary='Delete the Message Of The Day',
    responses={
        status.HTTP_204_NO_CONTENT: {
            'description': 'MOTD deleted or already unset',
        },
    },
    tags=['Message Of The Day'],
)
async def remove_motd(request: Request) -> None:
    """Remove the current MOTD from the cache."""
    await cache.valkey_delete_motd(app)


def cli(argv: list[str] | None = None):
    global MESHTASTIC_SERIAL_DEV
    global VALKEY_HOST
    global VALKEY_PORT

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
        default='127.0.0.1',
        help='server host listening address (default: 127.0.0.1)')
    parser.add_argument('--port',
                        type=int,
                        default=8000,
                        help='server listening port (default: 8000)')
    parser.add_argument(
        '--radio-serial-path',
        type=str,
        default=MESHTASTIC_SERIAL_DEV,
        help=
        f'path of the USB serial device radio (default: {MESHTASTIC_SERIAL_DEV})'
    )
    parser.add_argument(
        '--valkey-host',
        type=str,
        default=VALKEY_HOST,
        help=f'host of the valkey server (default: {VALKEY_HOST})')
    parser.add_argument(
        '--valkey-port',
        type=int,
        default=VALKEY_PORT,
        help=f'port of the valkey server (default: {VALKEY_PORT})')

    args = parser.parse_args(argv)

    MESHTASTIC_SERIAL_DEV = args.radio_serial_path
    VALKEY_HOST = args.valkey_host
    VALKEY_PORT = args.valkey_port

    logging.info(f'restmesh version {__version__}')
    uvicorn.run('restmesh.main:app',
                host=args.host,
                port=args.port,
                reload=False)


if __name__ == '__main__':
    cli()
