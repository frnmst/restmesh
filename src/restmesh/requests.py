# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bastic data types."""

from pydantic import BaseModel, Field

from . import data_types


# Get parameters.
class MessagesFilterParams(BaseModel):
    model_config = {'extra': 'forbid'}

    limit: int = Field(
        strict=False,
        default=5,
        ge=0,
        description='Total number of latest messages to retrieve')
    cache_label: data_types.CommonCacheLabel = 'default'
