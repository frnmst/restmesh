# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bastic data types."""

import datetime
from typing import Annotated, Literal

from fastapi import Path
from pydantic import AwareDatetime, BeforeValidator, Field, PlainSerializer

from . import models, validators

NodeTarget = Annotated[
    str | int,
    BeforeValidator(validators.parse_and_validate_node),
    Path(
        description=
        'Target destination: can be a lowercase hex string NodeId (e.g. !2c3b4f5a) or a numeric NodeNum < 2^32 (e.g. 60).'
    ),
    Field(
        description=
        'Target destination: can be a lowercase hex string NodeId (e.g. !2c3b4f5a) or a numeric NodeNum < 2^32 (e.g. 60).',
        json_schema_extra={
            'examples': [{
                'summary': 'Hexadecimal NodeId',
                'description':
                "The 8-character lowercase hex string node ID starting with '!'",
                'value': '!2c3b4f5a'
            }, {
                'summary': 'Decimal NodeNum',
                'description': 'The 32-bit integer node number',
                'value': 123456789
            }]
        })]

# Channels are from 0 to 7.
# See:
# https://python.meshtastic.org/node.html
ChannelIndex = Annotated[
    int,
    Path(description='The channel index (0 to 7)'),
    Field(ge=0, le=7, description='The channel index (0 to 7)')]

# Maximum of 11 bytes.
# FIXME: Assume 1 byte per char so this might be wrong.
# See:
# https://meshtastic.org/docs/configuration/radio/channels/#name
ChannelName = Annotated[
    str,
    Field(default='',
          min_length=0,
          max_length=11,
          description='The channel name. The empty string `'
          '` defaults to the active modem preset name',
          examples=['PrivateGroup', 'Home'])]

ChannelRole = Annotated[
    Literal['primary', 'secondary', 'disabled'],
    Field(default='primary',
          description='Lower case string of the three possible channel roles')]

# See
# https://github.com/meshtastic/protobufs/blob/master/meshtastic/portnums.proto
PortNum = Annotated[int,
                    Field(strict=True,
                          ge=0,
                          le=511,
                          description='Protobuf application port number')]

TextMessagePayload = Annotated[
    str,
    Field(
        strict=True,
        description=
        'UTF-8 text to the mesh. This API limits it to 200 bytes for safety, although [the default Meshtastic MTU is 237 bytes](https://buf.build/meshtastic/protobufs/docs/86640f20db7b9b5be42949d18e8d96ad10d47a68%3Ameshtastic#meshtastic.Constants)'
    )]

SaveInCache = Annotated[
    bool,
    Field(
        strict=True,
        default=True,
        description=
        'If `True`, save messages to the Valkey cache. Sensitive message should have this value set to `False`. Deafults to `True`. This parameter is tied to the `!msg` BBS command'
    )]

CommonCacheLabel = Annotated[
    str,
    Field(
        strict=True,
        default='default',
        description=
        'Label used as namespace in Valkey. Defaults to `default`. Use `all` to get all messages. Use `[a-z0-9_]+` (alphanumeric lowercase). This parameter is tied to the `!msg` BBS command'
    )]

CreatableCacheLabel = Annotated[
    CommonCacheLabel,
    BeforeValidator(validators.parse_and_validate_message_label),
    Field(
        strict=True,
        default='default',
        description=
        'Label used as namespace in Valkey. Defaults to `default`. Use `[a-z0-9_]+` (alphanumeric lowercase) and avoid reserved labels such as `all`. This parameter is tied to the `!msg` BBS command'
    )]

CacheTTLSeconds = Annotated[
    int,
    Field(
        ge=0,
        strict=True,
        default=86400,
        description=
        'TTL seconds for Valkey cache before the message is evicted. Defaults to `86400`. This parameter is tied to the `!msg` BBS command'
    )]

WantAck = Annotated[
    bool,
    Field(
        strict=True,
        default=False,
        description=
        "`true` if you want the message sent in a reliable manner (with retries and ack/nak provided for delivery). Meshtastic's firmware will handle the retries. will [See this also](https://python.meshtastic.org/mesh_interface.html#meshtastic.mesh_interface.MeshInterface.sendText)"
    )]

WantResponse = Annotated[
    bool,
    Field(
        strict=True,
        default=True,
        description=
        '`true` if you want the service on the other side to send an application layer response. [See this also](https://python.meshtastic.org/mesh_interface.html#meshtastic.mesh_interface.MeshInterface.sendText)'
    )]

# See
# https://github.com/caronc/apprise/blob/4162f39efba5481bad2b61c2e85e05061542f470/apprise/plugins/custom_json.py#L89
AppriseJsonSchemaVersion = Annotated[
    str, Field(description='Apprise JSON schema version')]

AppriseNotificationType = Annotated[
    Literal['info', 'warning', 'success', 'failure', ''] | None,
    Field(default='info', description='Unused parameter')]

AppriseNotificationTitle = Annotated[
    str | None, Field(default='', description='Unused parameter')]

MeshActionResponseStatus = Annotated[
    Literal['success', 'partial'],
    Field(
        description=
        '`success` means no error; `partial` means sent but some non-Meshtastic error has occurred'
    )]

MeshActionResponseRoutingMode = Annotated[
    Literal['broadcast', 'direct'],
    Field(description='Message routing type')]

MeshActionResponseTruncated = Annotated[
    bool,
    Field(
        strict=True,
        default=False,
        description='Message was truncated to Meshtastic MTU before being sent'
    )]

RegexSubst = Annotated[
    models.RegexSubst,
    Field(
        description=
        'Clean the text input using a regex pattern via the safer [google-re2 Python module](https://pypi.org/project/google-re2/) to avoid [catastrophic backtracking](https://www.regular-expressions.info/catastrophic.html). The standard `re` Python module is vulnerable to DoS'
    )]

RePattern = Annotated[
    str,
    Field(description='A regex pattern to be matched against', default='')]

ReSubst = Annotated[
    str,
    Field(description='What to replace the regex pattern with', default='')]

MeshtasticMessageLogLevel = Annotated[
    Literal['debug', 'info', 'warning', 'error', 'critical'],
    Field(strict=True, description='A Meshtastic message log level')]

# Responses.
DbMOTDResponseStatus = Annotated[
    Literal['retrieved', 'created', 'updated', 'deleted'],
    Field(description='Operation status on the MOTD value')]

# Up to minute precision to save space.
MinuteZuluDatetime = Annotated[
    AwareDatetime,
    PlainSerializer(
        lambda d: d.astimezone(datetime.timezone.utc).strftime(
            '%Y-%m-%dT%H:%MZ'),
        return_type=str,
    ),
]

MessageTimestamp = Annotated[
    MinuteZuluDatetime,
    Field(
        description=
        'Message timestamp in ISO 8601 format with Zulu timezone specifier',
        examples=['2026-12-10T21:51Z'],
    ),
]

CachedMessageItem = Annotated[
    tuple[MessageTimestamp, TextMessagePayload],
    Field(
        description=
        'A tuple containing `(iso_timestamp_with_tz, message_text)`',
        examples=[['2026-12-10T21:51Z', 'Hello world']],
    ),
]

CachedMessagesResponse = Annotated[
    list[CachedMessageItem],
    Field(
        description='List of cached messages',
        examples=[[
            ['2026-12-10T21:51Z', 'Hello world'],
            ['2026-12-10T21:55Z', 'Follow-up message'],
        ]],
    ),
]

SavedInCache = Annotated[
    bool,
    Field(
        strict=True,
        description=
        'If `True`, the message was correctly saved in the Valkey cache. This parameter is tied to the `!msg` BBS command'
    )]
