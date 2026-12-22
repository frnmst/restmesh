# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime

from . import data_types


def prepend_loglevel(message: str,
                     level: data_types.MeshtasticMessageLogLevel = '') -> str:
    prefix: str = ''

    match level:
        case 'debug':
            prefix = '[d]'
        case 'info':
            prefix = '[i]'
        case 'warning':
            prefix = '[w]'
        case 'error':
            prefix = '[e]'
        case 'critical':
            prefix = '[c]'
        case _:
            prefix = ''

    if prefix:
        return f'{prefix}\n{message}'
    else:
        return message


def get_loglevels() -> list[str]:
    return ['[d]ebug', '[i]nfo', '[w]arning', '[e]rror', '[c]ritical']


def get_ping_telemetry(packet, payload_object: dict) -> str:
    # See:
    # https://github.com/meshtastic/protobufs/blob/master/meshtastic/mesh.proto
    default_data: str = 'unknown or broken telemetry'

    # Ignore MQTT packets.
    if packet.get('viaMqtt', False):
        return default_data

    # Number of maximum possible relaying nodes.
    hop_start: int = packet.get('hopStart', 0)

    # Initially set equal to hop_start and decreased by each relaying node.
    hop_limit: int = packet.get('hopLimit', 0)

    hops: int = 0

    if hop_start > 0:
        # hop_limit can never be more than hop_start.
        if hop_limit > hop_start:
            return default_data

        # When receiving a packet, the difference between
        # hop_start and hop_limit gives how many hops it traveled.
        hops = hop_start - hop_limit
    elif hop_start == 0 and hop_limit == 0:
        # Firmware prior to 2.3.0 never populated hop_start, so
        # a receiver can only trust hop_start == 0 as genuine once
        # it has decoded the packet and confirmed the sender's
        # bitfield is present (added in 2.5.0).
        if payload_object and 'bitfield' in payload_object:
            hops = 0
        else:
            # Treat as unknown hop count (legacy firmware or undecoded packet).
            return default_data
    else:
        # Invalid telemetry.
        return default_data

    # 0-hop (direct).
    if hops == 0:
        return f'hops: {hops}\nRSSI: {packet.get("rxRssi", "undefined")} dBm\nSNR: {packet.get("rxSnr", "undefined")} dB'

    return f'hops: {hops}'


def get_supported_commands() -> list[str]:
    return sorted(['!api', '!help', '!motd', '!msg', '!ping', '!rem'])


def get_datetime_details() -> str:
    now: datetime.datetime = datetime.datetime.now(tz=datetime.timezone.utc)
    local_dt: str = now.strftime('%a %Y-%m-%d %H:%M:%S %Z')
    iso_week: int = now.isocalendar().week
    last_iso_week_year: int = datetime.datetime(year=now.year,
                                                day=31,
                                                month=12).isocalendar().week
    epoch: int = int(now.timestamp())
    year_progress: float = (iso_week / last_iso_week_year) * 100

    return f'{local_dt}\nweek: {iso_week}/{last_iso_week_year}\nepoch: {epoch}\nyear progress: {year_progress:.2f}%'


def get_command_manual(command: str) -> str:
    manual: str = ''

    match command:
        case 'help':
            manual = 'print top level help'
        case 'api':
            manual = 'show API info'
        case 'motd':
            manual = 'show Message Of The Day'
        case 'msg':
            manual = 'show sent messages by label (experimental)'
        case 'now':
            manual = 'get current datetime and other info'
        case 'ping':
            manual = 'return `pong` with telemetry'
        case 'rem':
            manual = 'send a reminder alarm after n minutes'

    return manual


if __name__ == '__main__':
    pass
