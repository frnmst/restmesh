# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import logging
from typing import Any, Literal

import meshtastic.serial_interface
import re2
from fastapi import FastAPI
from google.protobuf.json_format import MessageToDict
from meshtastic.mesh_interface import MeshInterface
from pubsub import pub

from . import __about__, cache, http_exceptions

MESHTASTIC_SERIAL_DEV_RECONNECTION_TIMEOUT_SEC: int = 5
MESSAGE_QUEUE_TIMEOUT_BETWEEN_SENT_PACKETS_SEC: int = 3


class MessageQueueTask:
    """A FIFO queue that handles all the outbound Meshtastic messages."""

    def __init__(self, params: dict[str, Any]):
        self.params = params
        self.future: asyncio.Future = asyncio.get_running_loop().create_future(
        )


def prepend_loglevel(
    message: str,
    level: Literal['debug', 'info', 'warning', 'error',
                   'critical'] = '') -> str:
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


def reply_to_mesh_command(text_reply: str,
                          app,
                          destination_node: int,
                          loglevel: str = ''):
    r"""Send a reply to a mesh-received command."""
    asyncio.run_coroutine_threadsafe(
        meshtastic_send_text(
            app=app,
            text=prepend_loglevel(text_reply, loglevel),
            destination_id=destination_node,
            channel_index=0,
            want_ack=True,
            want_response=False,
            port_num=1,

            # Avoid loops.
            save_in_cache=False),
        app.state.fastapi_loop)


def get_supported_commands() -> list[str]:
    return ['!api', '!chan', '!help', '!motd', '!msg', '!ping']


def get_command_manual(command: str) -> str:
    manual: str = ''

    match command:
        case 'help':
            manual = 'print top level help'
        case 'api':
            manual = 'show API info'
        case 'chan':
            manual = 'show stored channels'
        case 'motd':
            manual = 'show Message Of The Day'
        case 'msg':
            manual = 'show sent messages by label'
        case 'ping':
            manual = 'return `pong` with telemetry'

    return manual


def onReceive(app, packet, interface):
    r"""pub-sub on receive callback."""
    logging.debug('packet received')
    payload_object: dict = packet.get('decoded', {})
    this_nodeinfo: dict = interface.getMyNodeInfo()

    # Text messages input only.
    if payload_object.get('portnum', '') == 'TEXT_MESSAGE_APP':
        # Filter by node connected to this computer.
        if packet.get('to', -1) == this_nodeinfo.get('num', -1):
            logging.info(f'text packet sent to this node: {packet}')
            text_message: str = payload_object.get('text', '').strip()

            destination_node: int = packet.get('from', -1)

            # Simple commands.
            if text_message in ['!help', '/help']:
                commands: str = '\n'.join(get_supported_commands())
                reply_to_mesh_command(
                    f'!help:{{cmd}} for detail help\n\n{commands}', app,
                    destination_node, 'info')
            elif re2.match(r'^[!/]help:.*', text_message):
                help_match = re2.match(r'[!/]help:([\w]+)', text_message)
                if help_match:
                    # Force lowercase.
                    help_command: str = help_match.group(1).lower()

                    logging.info(f'matched help command: {help_command}')

                    reply_to_mesh_command(get_command_manual(help_command),
                                          app, destination_node, 'info')
            elif text_message in ['!api', '/api']:
                software_name: str = 'restmesh'
                final_string: str = '\n'.join([
                    f'API: {software_name} {__about__.__version__}',
                    __about__.__description__, __about__.__homepage__
                ])
                reply_to_mesh_command(final_string, app, destination_node,
                                      'info')
            elif text_message in ['!chan', '/chan']:
                reply_to_mesh_command('not implemented', app, destination_node,
                                      'warning')
            elif text_message in ['!motd', '/motd']:
                motd: str | None = None
                future = asyncio.run_coroutine_threadsafe(
                    cache.valkey_get_motd(app),
                    app.state.fastapi_loop,
                )
                motd, _ = future.result(timeout=5.0)

                logging.info(f'retrieved MOTD: {motd}')
                if motd:
                    reply_to_mesh_command(motd, app, destination_node)
                else:
                    reply_to_mesh_command('motd not set', app,
                                          destination_node, 'warning')
            elif text_message in ['!ping', '/ping']:
                reply_to_mesh_command(
                    f'pong\n{get_ping_telemetry(packet, payload_object)}', app,
                    destination_node)
            elif text_message in ['!msg', '/msg']:
                valkey_available: bool = True
                if valkey_available:
                    final_string = ['msg labels syntax:', '!msg:{label}']
                    public_labels: list[str]
                    future = asyncio.run_coroutine_threadsafe(
                        cache.get_public_labels(),
                        app.state.fastapi_loop,
                    )
                    public_labels = future.result(timeout=5.0)

                    if public_labels:
                        final_string += ['']
                        final_string += public_labels
                    else:
                        final_string += ['no labels available']
                    labels: str = '\n'.join(final_string)

                    reply_to_mesh_command(labels, app, destination_node,
                                          'info')
                else:
                    reply_to_mesh_command('service unavailable', app,
                                          destination_node, 'warning')

            # Multi arg commands.
            elif re2.match(r'^[!/]msg:.*', text_message):
                msg_match = re2.match(r'[!/]msg:([\w]+)', text_message)
                if msg_match:
                    # Force lowercase.
                    msg_label: str = msg_match.group(1).lower()

                    logging.info(f'matched message label: {msg_label}')

                    messages: list[tuple[str]]
                    future = asyncio.run_coroutine_threadsafe(
                        cache.get_messages(msg_label, app=app),
                        app.state.fastapi_loop,
                    )
                    messages = future.result(timeout=5.0)

                    logging.info(f'total messages: {len(messages)}')

                    if messages:
                        # FIXME: this might overwhelm the queue!
                        # FIXME: the queue should be done with valkey instead.
                        [
                            reply_to_mesh_command('\n'.join([m[0], m[1]]), app,
                                                  destination_node)
                            for m in messages
                        ]

                        logging.info(messages)
                    else:
                        reply_to_mesh_command('no messages for this label',
                                              app, destination_node, 'info')
                else:
                    reply_to_mesh_command('invalid message label', app,
                                          destination_node, 'warning')

            else:
                commands: str = '\n'.join([
                    'cmds start with ! or /', '!help:{cmd} for detail help',
                    '', ''
                ] + get_supported_commands())
                reply_to_mesh_command(commands, app, destination_node,
                                      'warning')
                logging.info(f'unknown command: {text_message}')


async def meshtastic_packet_worker(app: FastAPI):
    r"""Manage outbound messages thread."""
    logging.info('Meshtastic message packet background worker started')

    # Enable receive commands.
    def callback_wrapper(packet, interface):
        onReceive(app, packet, interface)

    pub.subscribe(callback_wrapper, 'meshtastic.receive')

    while True:
        task: MessageQueueTask = await app.state.packet_queue.get()
        p: dict = task.params

        def handle_on_response(packet):
            r"""Radio returned NAK or wantResponse was set to true, need to retry with new attempt."""
            logging.info(f'NAK or wants response for packet {packet}')
            routing_error: str = packet.get('decoded',
                                            {}).get('routing', {}).get(
                                                'errorReason', 'unknown')

            if p['want_response'] and not p['want_ack']:
                logging.info(
                    'WantAck was set to false: unable to determine if packet was routed or not'
                )
            elif p['want_response'] and p[
                    'want_ack'] and routing_error == 'NO_RESPONSE':
                logging.info(
                    'unable to determine if packet was routed or not (normal behavior)'
                )
                logging.debug(
                    "Radio reports: 'NO_RESPONSE' but it's meaningless in this context"
                )
                logging.debug(
                    'onResponse callback was called immediately because WantResponse=True so radio did not have time to correctly check for routing'
                )
            elif routing_error not in ['unknown', 'NONE']:
                logging.warning(
                    f"radio reports a routing error '{routing_error}' for packet id {packet.get('requestId', 0)}"
                )
                logging.debug('retry strategy not implemented')
                # TODO
                # Some kind of retry strategy could be implemented here by
                # re-enqueueing the same packet and increasing the attempts
                # counter.

        try:
            radio_interface = app.state.radio
            if radio_interface is None:
                raise RuntimeError('Radio is still not ready. Retry later.')

            # See:
            # https://meshtastic.org/docs/overview/mesh-algo/#layer-2-reliable-zero-hop-messaging
            # for wantAck.
            # If WantAck is set, the following documentation from mesh.proto applies:
            # This packet is being sent as a reliable message, we would prefer
            # it to arrive at the destination. We would like to receive an ACK packet in response.
            raw_packet: meshtastic.protobuf.mesh_pb2.MeshPacket = radio_interface.sendText(
                text=p['text'],
                destinationId=p['destination_id'],
                wantAck=p['want_ack'],
                wantResponse=p['want_response'],
                channelIndex=p['channel_index'],
                portNum=p['port_num'],
                onResponse=handle_on_response)
            # onResponse -- A closure of the form funct(packet), that will be
            # called when a response packet arrives (or the transaction
            # is NAKed due to non receipt)

            # Decode protobuf to Python dict.
            decoded_packet: dict[str, Any] = MessageToDict(
                raw_packet, preserving_proto_field_name=True)

            logging.info('Full raw packet:')
            logging.info('')
            logging.info(f'{decoded_packet}')
            logging.info('')

            packet_id: int = decoded_packet.get('id', 0)
            from_node_raw: int = getattr(decoded_packet, 'from_', 0)
            to_node_raw: int = getattr(decoded_packet, 'to', 0)
            channel_raw: int = getattr(decoded_packet, 'channel', 0)

            sent_packet: dict[str, Any] = {
                'id': packet_id,
                'from': from_node_raw,
                'to': to_node_raw,
                'channel': channel_raw,
                'port_num': p['port_num'],
                'text': p['text'],
                'want_ack': p['want_ack'],
                'want_response': p['want_response'],
                'attempts': p['attempts']
            }

            logging.info('radio returned:')
            logging.info(f'  Packet transmitted with ID: {packet_id}')
            logging.info(f'  text                      : \'{p["text"]}\'')
            logging.info(
                f'  destinationId             : {p["destination_id"]}')
            logging.info(f'  channelIndex              : {p["channel_index"]}')
            logging.info(f'  portNum                   : {p["port_num"]}')
            logging.info('')

            if not task.future.done():
                # No callback data for the moment.
                task.future.set_result((sent_packet, None))

            # Do not overwhelm the mesh.
            # FIXME: there are probably better ways to do this.
            await asyncio.sleep(MESSAGE_QUEUE_TIMEOUT_BETWEEN_SENT_PACKETS_SEC)

        except MeshInterface.MeshInterfaceError as e:
            logging.error(f'Meshtastic protocol error: {e}')
            task.future.set_exception(e)
        except Exception as e:
            logging.error(f'Local USB/Serial communication failure: {e}')
            task.future.set_exception(e)
        finally:
            app.state.packet_queue.task_done()


async def meshtastic_reconnector(app: FastAPI):
    while app.state.running:
        if app.state.radio is None:
            logging.info('Connecting to radio')

            try:
                loop = asyncio.get_running_loop()

                # Connect to the radio in a background thread so FastAPI can
                # continue working.
                interface = await loop.run_in_executor(
                    None, lambda: meshtastic.serial_interface.SerialInterface(
                        devPath=app.state.radio_serial_dev))
                app.state.radio = interface

                logging.info(
                    f'Connected to radio via serial on {app.state.radio_serial_dev}'
                )
            except FileNotFoundError as e:
                app.state.radio = None
                logging.error(e)
                logging.warning(
                    f'Radio serial device {app.state.radio_serial_dev} not found'
                )
            except Exception as e:
                app.state.radio = None
                logging.error(e)
                logging.warning(
                    f'Radio serial device {app.state.radio_serial_dev} unavailable'
                )
        else:
            try:
                if hasattr(app.state.radio,
                           'stream') and app.state.radio.stream is None:
                    raise Exception('Serial stream interrupted')
            except Exception as e:
                logging.error(e)
                logging.warning(
                    'Detected radio disconnection in background, forcing quit')
                try:
                    app.state.radio.close()
                except Exception as e:
                    logging.info('Unhandled exception, continuing')
                    logging.warning(e)
                app.state.radio = None

        await asyncio.sleep(MESHTASTIC_SERIAL_DEV_RECONNECTION_TIMEOUT_SEC)


async def meshtastic_send_text(
    app: FastAPI,
    text: str,
    destination_id: int | str,
    channel_index: int,
    want_ack: bool,
    want_response: bool,
    port_num: int,
    save_in_cache: bool = True,
    cache_label: str = 'default',
    cache_ttl_seconds: int = 86400
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Interface with Python Meshtastic interface.sendText() method."""
    if (not hasattr(app.state, 'radio')
            or not getattr(app.state, 'radio', None)):
        raise http_exceptions.RADIO_UNAVAILABLE_503
    if app.state.packet_queue.qsize() >= app.state.packet_queue.maxsize:
        raise http_exceptions.QUEUE_FULL_429

    params: dict = {
        'text': text,
        'destination_id': destination_id,
        'channel_index': channel_index,
        'want_ack': want_ack,
        'want_response': want_response,
        'port_num': port_num,
        'attempts': 0,
    }
    task = MessageQueueTask(params)
    await app.state.packet_queue.put(task)

    try:
        sent_packet, callback_data = await task.future

        # Only store messages on success, if set to save and if valkey is available TODO FIXME with exception handling.
        if save_in_cache:
            await cache.add_sent_message(text,
                                         cache_label=cache_label,
                                         cache_ttl_seconds=cache_ttl_seconds,
                                         app=app)

        return sent_packet, callback_data
    except MeshInterface.MeshInterfaceError as e:
        logging.error(f'Meshtastic protocol error: {e}')
        raise http_exceptions.RADIO_PROTOCOL_ERROR_503
    except Exception as e:
        logging.error(f'Local USB/Serial communication or other failure: {e}')
        raise http_exceptions.RADIO_USB_OR_SERIAL_FAILURE_503


if __name__ == '__main__':
    pass
