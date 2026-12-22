# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime
import json
from types import SimpleNamespace

import pytest
from fastapi import status

from .meshtastic import MeshInterface


###########
# Channel #
###########
# TODO
# send msgs: check Valkey cache:
#   normal cases
#   reserved label
#   label too long
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_channel_text_message_ok_radio(client_radio_ok, mock_radio_ok,
                                              valkey_client,
                                              valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
            'want_ack': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': 'Foo',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


# We only test regex subst here since the code is the same in each text_message
# endpoint.
@pytest.mark.parametrize('pattern_result', [
    ['Bar', 'Foo'],
    ['.*Foo.*', 'Bar'],
    [r'\s*Foo.*', 'Bar'],
])
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_channel_text_message_regexsubst_ok_radio(
        client_radio_ok, mock_radio_ok, pattern_result, valkey_client,
        valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
            'want_ack': False,
            'port_num': 1,
            'regex_subst': {
                'pattern': pattern_result[0],
                'subst': 'Bar'
            },
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': pattern_result[1],
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


def test_create_channel_text_message_regexsubst_fail_ok_radio(
        client_radio_ok, mock_radio_ok):
    r"""Pass an invalid escape sequence in JSON to trigger an error."""
    payload: str = r"""{
        "text": "Foo",
        "want_ack': False,
        "port_num': 1,
        "regex_subst": {
            "pattern": ".*\s*Foo.*",
            "subst": "Bar"
        }
    }"""
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        content=payload,
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.parametrize('mock_radio_ok', [0x0], indirect=True)
@pytest.mark.parametrize('valid_node_target', [
    '!00000000',
    '0',
])
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_node_text_message_ok_radio(client_radio_ok, mock_radio_ok,
                                           valid_node_target, valkey_client,
                                           valkey_valid_values):
    response = client_radio_ok.post(
        f'/api/v1/nodes/{valid_node_target}/messages',
        json={
            'text': 'Foo',
            'want_ack': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'direct',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': 'Foo',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


@pytest.mark.parametrize('mock_radio_ok', [0x0], indirect=True)
@pytest.mark.parametrize(
    'invalid_node_target',
    [
        # Valid hex string too short.
        '!0123456',

        # Valid hex string too long.
        '!012345678',

        # Invalid hex.
        '!abcdeffg',
        '-a',

        # Out of bounds nodenum.
        f'{-1}',
        f'{2**32}'
    ])
def test_create_node_text_message_invalid_node_target_ok_radio(
        client_radio_ok, mock_radio_ok, invalid_node_target):
    response = client_radio_ok.post(
        f'/api/v1/nodes/{invalid_node_target}/messages',
        json={
            'text': 'Foo',
            'want_ack': False,
            'port_num': 1
        },
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.parametrize('mock_radio_ok', [0x0123456], indirect=True)
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_channel_text_message_minimal_ok_radio(client_radio_ok,
                                                      mock_radio_ok,
                                                      valkey_client,
                                                      valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': 'Foo',
            'want_ack': True,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


@pytest.mark.parametrize('mock_radio_ok', [0x0123456], indirect=True)
def test_create_channel_text_message_minimal_garbage_ok_radio(
        client_radio_ok, mock_radio_ok):
    r"""Invalid payload key."""
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'tExt': 'Foo',
        },
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.parametrize('mock_radio_ok', [0x0], indirect=True)
@pytest.mark.parametrize('valid_node_target', [
    '!00000000',
    '0',
])
def test_create_node_text_message_minimal_garbage_ok_radio(
        client_radio_ok, mock_radio_ok, valid_node_target):
    r"""Invalid payload key."""
    response = client_radio_ok.post(
        f'/api/v1/nodes/{valid_node_target}/messages',
        json={
            'tExt': 'Foo',
        },
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_channel_text_message_truncated_ok_radio(
        client_radio_ok, mock_radio_ok, valkey_client, valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': '0' * 201,
            'want_ack': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': f'{"0"*191}<|TRUNC|>',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': True,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


@pytest.mark.parametrize('valid_node_target', [
    '!00000000',
    '0',
])
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_node_text_message_truncated_ok_radio(client_radio_ok,
                                                     mock_radio_ok,
                                                     valid_node_target,
                                                     valkey_client,
                                                     valkey_valid_values):
    response = client_radio_ok.post(
        f'/api/v1/nodes/{valid_node_target}/messages',
        json={
            'text': '0' * 201,
            'want_ack': False,
            'want_response': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'direct',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': f'{"0"*191}<|TRUNC|>',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': True,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_channel_text_message_maximum_mtu_ok_radio(
        client_radio_ok, mock_radio_ok, valkey_client, valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': '0' * 200,
            'want_ack': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': f'{"0"*200}',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3]
    }


@pytest.mark.parametrize('valid_node_target', [
    '!00000000',
    '0',
])
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_create_node_text_message_maximum_mtu_ok_radio(client_radio_ok,
                                                       mock_radio_ok,
                                                       valid_node_target,
                                                       valkey_client,
                                                       valkey_valid_values):
    response = client_radio_ok.post(
        f'/api/v1/nodes/{valid_node_target}/messages',
        json={
            'text': '0' * 200,
            'want_ack': False,
            'want_response': False,
            'port_num': 1,
            'save_in_cache': valkey_valid_values[0],
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'direct',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': f'{"0"*200}',
            'want_ack': False,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3],
    }


@pytest.mark.parametrize(
    'invalid_channel',
    [
        # Out of bounds.
        -10**6,
        -1,
        8,
        10**6,

        # Junk.
        'a',
        'foo',
        None,
        True,
        [],
    ])
def test_create_channel_text_message_invalid_channel_ok_radio(
        client_radio_ok, mock_radio_ok, invalid_channel):
    response = client_radio_ok.post(
        f'/api/v1/channels/{invalid_channel}/messages',
        json={
            'text': 'Foo',
            'want_ack': False,
            'port_num': 1
        },
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.parametrize(
    'invalid_port_num',
    [
        # Out of bounds.
        -1,
        512,

        # Junk.
        'a',
        None,
        True,
        [],
    ])
def test_create_channel_text_message_invalid_porntnum_ok_radio(
        client_radio_ok, mock_radio_ok, invalid_port_num):
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
            'port_num': invalid_port_num
        },
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


def test_create_channel_message_disconnected_radio(client_radio_disconnected):
    response = client_radio_disconnected.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
        },
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail':
        'Meshtastic radio interface is not initialized or unavailable.'
    }


def test_create_channel_message_protocol_error(client_radio_ok, mock_radio_ok):
    mock_radio_ok.sendText.side_effect = MeshInterface.MeshInterfaceError(
        'Meshtastic error')
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
        },
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {'detail': 'Radio hardware protocol error.'}


def test_create_channel_message_generic_error(client_radio_ok, mock_radio_ok):
    mock_radio_ok.sendText.side_effect = Exception('Meshtastic error')
    response = client_radio_ok.post(
        '/api/v1/channels/0/messages',
        json={
            'text': 'Foo',
        },
    )
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail':
        'Local serial device communication failed. Check USB physical connection.'
    }


################
# Integrations #
################
@pytest.mark.parametrize(
    'valid_payload',
    [
        # message, type, title, version, want_ack, port_num, attachment
        ['Foo', 'info', '0', '', True, 1, []],
        ['Foo', '', '', '', True, 1, []],
    ])
@pytest.mark.parametrize(
    'valkey_client, valkey_valid_values',
    [
        # (valkey_status, [save_in_cache, status, extra_error, saved_in_cache])
        ('healthy', [False, 'success', '', False]),
        ('healthy', [True, 'success', '', True]),
        ('unreachable',
         [True, 'partial', 'Queued but Valkey cache unavailable', False]),
        ('unreachable', [False, 'success', '', False]),
    ],
    # Pass the parameterized values `healthy` `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
def test_integration_apprise_create_channel_text_message_ok_radio(
        client_radio_ok, mock_radio_ok, valid_payload, valkey_client,
        valkey_valid_values):
    response = client_radio_ok.post(
        '/api/v1/integrations/apprise/channels/0/messages',
        json={
            'message': valid_payload[0],
            'type': valid_payload[1],
            'title': valid_payload[2],
            'version': valid_payload[3],
            'want_ack': valid_payload[4],
            'port_num': valid_payload[5],
            'save_in_cache': valkey_valid_values[0]
        },
    )
    assert response.status_code == status.HTTP_202_ACCEPTED
    assert response.json() == {
        'status': valkey_valid_values[1],
        'routing_mode': 'broadcast',
        'packet': {
            'id': 12345,
            'from': 0,
            'to': 0,
            'channel': 0,
            'port_num': 1,
            'text': 'Foo',
            'want_ack': True,
            'want_response': False
        },
        'on_response_callback_payload': None,
        'truncated': False,
        'extra_error': valkey_valid_values[2],
        'saved_in_cache': valkey_valid_values[3],
    }


############
# Channels #
############
def make_channel(index=0, role=1, name='MediumFast'):
    # role can be {0, 1, 2}
    return SimpleNamespace(index=index,
                           role=role,
                           settings=SimpleNamespace(name=name))


def test_get_channels_some_ok_radio(client_radio_ok, mock_radio_ok):
    mock_radio_ok.localNode.channels = [
        # idx; [primary, secondary, disabled], name
        make_channel(0, 1, 'MediumFast'),
        make_channel(1, 2, 'test'),
        make_channel(2, 0, 'Disabled'),
    ]
    response = client_radio_ok.get('/api/v1/channels')
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == [{
        'index': 0,
        'role': 'primary',
        'name': 'MediumFast'
    }, {
        'index': 1,
        'role': 'secondary',
        'name': 'test'
    }]


def test_get_channels_no_primary_ok_radio(client_radio_ok, mock_radio_ok):
    mock_radio_ok.localNode.channels = [
        # idx; [primary, secondary, disabled], name
        make_channel(0, 2, 'MediumFast'),
    ]
    response = client_radio_ok.get('/api/v1/channels')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Issues with stored radio information.'
    }


def test_get_channels_empty_ok_radio(client_radio_ok, mock_radio_ok):
    response = client_radio_ok.get('/api/v1/channels')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Issues with stored radio information.'
    }


def test_get_channels_invalid_roles(client_radio_ok, mock_radio_ok):
    mock_radio_ok.localNode.channels = [
        make_channel(0, role=4),
        make_channel(1, role=-1),
    ]
    response = client_radio_ok.get('/api/v1/channels')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Issues with stored radio information.'
    }


def test_get_channels_disconnected_radio(client_radio_disconnected):
    response = client_radio_disconnected.get('/api/v1/channels')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail':
        'Meshtastic radio interface is not initialized or unavailable.'
    }


########
# MOTD #
########
# See
# https://fastapi.tiangolo.com/advanced/async-tests/
@pytest.mark.asyncio
async def test_get_motd_ok(async_client_radio_ok, mock_radio_ok,
                           valkey_client):
    await valkey_client.set(
        'motd', json.dumps({
            'message': 'test motd',
            'truncated': False
        }))
    response = await async_client_radio_ok.get('/api/v1/motd')
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        'message': 'test motd',
        'status': 'retrieved',
        'truncated': False
    }


@pytest.mark.asyncio
async def test_get_motd_truncated(async_client_radio_ok, mock_radio_ok,
                                  valkey_client):
    # Note: we can't simulate truncation here. See the test_put_motd_* functions
    await valkey_client.set(
        'motd', json.dumps({
            'message': '0' * 201,
            'truncated': True
        }))
    response = await async_client_radio_ok.get('/api/v1/motd')
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        'message': '0' * 201,
        'status': 'retrieved',
        'truncated': True
    }


@pytest.mark.asyncio
async def test_get_motd_not_found(async_client_radio_ok, mock_radio_ok,
                                  valkey_client):
    response = await async_client_radio_ok.get('/api/v1/motd')
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'valkey_client',
    [
        # (valkey_status)
        ('unreachable')
    ],
    # Pass the parameterized value `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
async def test_get_motd_valkey_unavailable(async_client_radio_ok,
                                           mock_radio_ok, valkey_client):
    response = await async_client_radio_ok.get('/api/v1/motd')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Valkey cache unavailable',
    }


@pytest.mark.asyncio
async def test_put_motd_ok(async_client_radio_ok, mock_radio_ok,
                           valkey_client):
    response = await async_client_radio_ok.put('/api/v1/motd',
                                               json={'message': 'test motd'})
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json() == {
        'status': 'created',
        'message': 'test motd',
        'truncated': False
    }


@pytest.mark.asyncio
async def test_put_motd_updated(async_client_radio_ok, mock_radio_ok,
                                valkey_client):
    response = await async_client_radio_ok.put('/api/v1/motd',
                                               json={'message': 'test motd'})
    response = await async_client_radio_ok.put(
        '/api/v1/motd', json={'message': 'test motd update'})
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        'status': 'updated',
        'message': 'test motd update',
        'truncated': False
    }


@pytest.mark.asyncio
async def test_put_motd_truncated(async_client_radio_ok, mock_radio_ok,
                                  valkey_client):
    response = await async_client_radio_ok.put('/api/v1/motd',
                                               json={'message': '0' * 201})
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json() == {
        'status': 'created',
        'message': f'{"0"*191}<|TRUNC|>',
        'truncated': True
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'valkey_client',
    [
        # (valkey_status)
        ('unreachable')
    ],
    # Pass the parameterized value `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
async def test_put_motd_valkey_unavailable(async_client_radio_ok,
                                           mock_radio_ok, valkey_client):
    response = await async_client_radio_ok.put('/api/v1/motd',
                                               json={'message': 'test motd'})
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Valkey cache unavailable',
    }


@pytest.mark.asyncio
async def test_delete_motd_ok(async_client_radio_ok, mock_radio_ok,
                              valkey_client):
    response = await async_client_radio_ok.delete('/api/v1/motd')
    assert response.status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'valkey_client',
    [
        # (valkey_status)
        ('unreachable')
    ],
    # Pass the parameterized value `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
async def test_delete_motd_valkey_unavailable(async_client_radio_ok,
                                              mock_radio_ok, valkey_client):
    response = await async_client_radio_ok.delete('/api/v1/motd')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Valkey cache unavailable',
    }


############
# Messages #
############
@pytest.mark.asyncio
async def test_get_messages_ok(async_client_radio_ok, mock_radio_ok,
                               valkey_client):
    now_dt: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
    now: float = now_dt.timestamp()
    expires_at: float = now + 1
    message: str = 'test'

    d_zulu: datetime.datetime = now_dt.isoformat(timespec='minutes')
    entry: str = json.dumps(
        [d_zulu, message],
        separators=(',', ':'),
    )
    # Add to Valkey.
    await valkey_client.zadd('msg:default', {entry: expires_at})

    response = await async_client_radio_ok.get(
        '/api/v1/messages?cache_label=default&limit=1', )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == [
        [d_zulu.replace('+00:00', 'Z'), message],
    ]


@pytest.mark.asyncio
async def test_get_messages_ok_multiple_sequential(async_client_radio_ok,
                                                   mock_radio_ok,
                                                   valkey_client):
    now_dt: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
    now: float = now_dt.timestamp()
    message: str = 'test'

    for i in range(0, 10):
        expires_at: float = now + 10 + i
        entry: str = json.dumps(
            [(now_dt + datetime.timedelta(seconds=i + 10)).isoformat(
                timespec='minutes'), f'{i}: {message}'],
            separators=(',', ':'),
        )

        # Add to Valkey.
        await valkey_client.zadd('msg:default', {entry: expires_at})

    response = await async_client_radio_ok.get('/api/v1/messages?limit=10', )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == [[
        (now_dt + datetime.timedelta(seconds=i + 10)).isoformat(
            timespec='minutes').replace('+00:00', 'Z'), f'{i}: {message}'
    ] for i in range(0, 10)]


# TODO: async def test_get_messages_ok_multiple_duplicates


@pytest.mark.asyncio
async def test_get_messages_label_not_matches(async_client_radio_ok,
                                              mock_radio_ok, valkey_client):
    now_dt: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
    now: float = now_dt.timestamp()
    expires_at: float = now + 1
    message: str = 'test'

    d_zulu: datetime.datetime = now_dt.isoformat(timespec='minutes')
    entry: str = json.dumps(
        [d_zulu, message],
        separators=(',', ':'),
    )
    # Add to Valkey.
    await valkey_client.zadd('msg:weather', {entry: expires_at})

    response = await async_client_radio_ok.get(
        '/api/v1/messages?cache_label=default&limit=1', )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'valkey_client',
    [
        # (valkey_status)
        ('unreachable')
    ],
    # Pass the parameterized value `unreachable` into the
    # valkey_client fixture defined in conftest.py.
    indirect=['valkey_client'],
)
async def test_get_messages_valkey_unavailable(async_client_radio_ok,
                                               mock_radio_ok, valkey_client):
    response = await async_client_radio_ok.get('/api/v1/messages')
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        'detail': 'Valkey cache unavailable',
    }


@pytest.mark.asyncio
async def test_get_messages_empty(async_client_radio_ok, mock_radio_ok,
                                  valkey_client):
    response = await async_client_radio_ok.get('/api/v1/messages', )
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []
