# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bastic data types."""

from typing import Any

from fastapi import status
from pydantic import BaseModel, Field

from . import data_types, http_exceptions


class DetailResponse(BaseModel):
    """FastAPI error response schema."""

    detail: str


class RadioErrorResponse(BaseModel):
    detail: str = Field(default='Meshtastic radio problem')


class QueueErrorResponse(BaseModel):
    detail: str = Field(default=http_exceptions.QUEUE_FULL_429.detail)


class ValkeyErrorResponse(BaseModel):
    detail: str = Field(
        default=http_exceptions.VALKEY_CACHE_UNAVAILABLE_503.detail)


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
    extra_error: str = ''
    routing_mode: data_types.MeshActionResponseRoutingMode
    packet: MeshPacketDetails = Field(description='Packet data from radios')
    on_response_callback_payload: dict[str, Any] | None = None
    truncated: data_types.MeshActionResponseTruncated = False
    saved_in_cache: data_types.SavedInCache


class DbMOTDResponse(BaseModel):
    status: data_types.DbMOTDResponseStatus
    message: str = Field(description='The MOTD')
    truncated: data_types.MeshActionResponseTruncated = False


class ChannelResponse(BaseModel):
    index: data_types.ChannelIndex
    role: data_types.ChannelRole
    name: data_types.ChannelName


RADIO_EXTRA_ERROR_RESPONSES: dict = {
    status.HTTP_503_SERVICE_UNAVAILABLE: {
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

GET_CACHED_MESSAGES_EXTRA_ERROR_RESPONSES: dict = {
    http_exceptions.VALKEY_CACHE_UNAVAILABLE_503.status_code: {
        'model':
        ValkeyErrorResponse,
        'description':
        'Valkey cache service is currently unreachable or unavailable.',
    },
}

GET_MOTD_RESPONSES: dict = {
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
    }
}

PUT_MOTD_RESPONSES: dict = {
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
    }
}

DELETE_MOTD_RESPONSES: dict = {
    status.HTTP_204_NO_CONTENT: {
        'description': 'MOTD deleted or already unset',
    }
}
