# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import pathlib
from typing import Annotated, Union

from pydantic import Field, IPvAnyAddress
from pydantic_settings import BaseSettings, SettingsConfigDict

# TCP/IP port.
Port = Annotated[int, Field(gt=0, le=65535)]

# Either a valid IP address or a hostname string.
Host = Union[IPvAnyAddress, str]


class Settings(BaseSettings):
    # Even when using a dotenv file, pydantic will still read
    # environment variables as well as the dotenv file, environment
    # variables will always take priority over values loaded from a
    # dotenv file.
    # See
    # https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/#dotenv-env-support
    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        extra='ignore',
    )

    host: Host = Field(
        default='127.0.0.1',
        description='Bind address or hostname for restmesh',
    )
    port: Port = Field(
        default=8000,
        description='Listening port for restmesh',
    )
    radio_serial_path: pathlib.Path = Field(
        default='/dev/ttyUSB0',
        description='Path to the serial device',
    )
    valkey_host: Host = Field(
        default='localhost',
        description='Hostname or IP address of the Valkey instance',
    )
    valkey_port: Port = Field(
        default=6379,
        description='TCP port of the Valkey instance',
    )


settings_config = Settings()
