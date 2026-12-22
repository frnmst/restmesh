# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validators."""

from contextvars import ContextVar
from typing import Annotated

import re2
from pydantic import Field, TypeAdapter, ValidationError

# Thread safe variable.
truncated_message: ContextVar[bool] = ContextVar('truncated_message',
                                                 default=False)

# See:
# https://github.com/meshtastic/protobufs/blob/master/meshtastic/mesh.proto
NodeNum = Annotated[int,
                    Field(strict=True,
                          ge=0,
                          le=(2**32) - 1,
                          description='The 32-bit integer node number')]

# Should be an 8 char HEX integer.
NodeId = Annotated[
    str,
    Field(strict=True,
          pattern=r'^![0-9a-f]{8}$',
          description=
          "The 8-character lowercase hex string node ID starting with '!'")]

node_id_adapter = TypeAdapter(NodeId)
node_num_adapter = TypeAdapter(NodeNum)


def parse_and_validate_node(v: any) -> str | int:
    r"""Validate and transform the incoming route string using strict NodeId or NodeNum rules."""
    v_str = str(v).strip()

    # Parse as NodeId if it starts with the '!' character.
    if v_str.startswith('!'):
        try:
            return node_id_adapter.validate_python(v_str)
        except ValidationError:
            raise ValueError(
                f'Invalid NodeId format: \'{v_str}\'. Must be an 8-character lowercase hex string starting with \'!\'.'
            )

    # Parse as NodeNum if it consists only of digits.
    if v_str.isdigit():
        try:
            return node_num_adapter.validate_python(int(v_str))
        except ValidationError:
            raise ValueError(
                f'Invalid NodeNum value: \'{v_str}\'. Must be a 32-bit integer between 0 and {(2 * 32) - 1}.'
            )

    # Fallback error if the input format matches neither type pattern.
    raise ValueError(
        f'Invalid node target structure: \'{v_str}\'. Provide a hex NodeId or a numeric NodeNum.'
    )


def parse_and_validate_message_label(v: any) -> str:
    r"""Validate message labels by checking for stray chars and reserved keywords."""
    v_str: str = str(v).strip()

    if v_str in ['all', '__labels__', '__all__']:
        raise ValueError('Message label is a reserved keyword')
    elif len(v_str) == 0:
        raise ValueError('Message label cannot be empty')
    elif re2.match(r'^[a-z0-9_]+$', v_str):
        # Only lowercase labels are possible.
        return v_str
    else:
        raise ValueError(
            'Message label contains one or more invalid characters')


def truncate_to_meshtastic_mtu(v: str) -> str:
    """Truncate the string to 200 bytes (237 bytes is the theoretical limit)."""
    # Safe limit.
    MAX_BYTES: int = 200
    SUFFIX: str = '<|TRUNC|>'
    suffix_len = len(SUFFIX.encode('utf-8'))

    if len(v.encode('utf-8')) <= MAX_BYTES:
        # v is not truncated.
        return v

    # v is truncated from now on.
    allowed_bytes: int = MAX_BYTES - suffix_len

    # Avoid truncating at a multi-byte character.
    encoded = v.encode('utf-8')[:allowed_bytes]
    truncated_str: str = encoded.decode('utf-8', errors='ignore')

    truncated_message.set(True)

    return f'{truncated_str}{SUFFIX}'
