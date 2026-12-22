# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime
import json
import math
import time

import valkey
from fastapi import FastAPI

from . import exceptions

ALL_KEY: str = 'msg:__all__'
LABELS_KEY: str = 'msg:__labels__'
MAX_LABELS_PAYLOAD: int = 190


async def set_motd(message: str, is_truncated: bool, app: FastAPI) -> bool:
    """Set the MOTD and its truncation status.

    Returns True if newly created, False if updated.
    """
    payload = json.dumps({'message': message, 'truncated': is_truncated})
    previous_value: str | None = await app.state.valkey_client.set('motd',
                                                                   payload,
                                                                   get=True)
    return previous_value is None


async def get_motd(app: FastAPI) -> tuple[str | None, bool]:
    """Get the MOTD.

    Returns the MOTD string and the truncation status.
    """
    raw_value: str | None = await app.state.valkey_client.get('motd')
    if raw_value is None:
        return None, False

    data = json.loads(raw_value)
    return data['message'], bool(data['truncated'])


async def delete_motd(app: FastAPI) -> bool:
    r"""Delete the MOTD.

    Returns True if deleted, False if it did not exist.
    """
    deleted_count: int = await app.state.valkey_client.delete('motd')
    return deleted_count == 1


async def get_public_labels(app: FastAPI) -> list[str]:
    r"""Get message labels."""
    labels = sorted(await app.state.valkey_client.smembers(LABELS_KEY))
    if not labels:
        return []

    now: float = time.time()
    async with app.state.valkey_client.pipeline() as pipe:
        for label in labels:
            key = f'msg:{label}'
            pipe.zremrangebyscore(key, '-inf', now)
            pipe.zcard(key)
        results = await pipe.execute()

    # Only extract cardinality results with results[1::2]. Ignore retvals of
    # zremrangebyscore.
    active: list[str] = [
        lbl for lbl, count in zip(labels, results[1::2]) if count > 0
    ]

    stale: set = set(labels) - set(active)
    if stale:
        # Remove expired labels from global list.
        await app.state.valkey_client.srem(LABELS_KEY, *stale)

    return active


async def add_sent_message(message: str,
                           cache_label: str = 'default',
                           cache_ttl_seconds: int = 86400,
                           max_per_label: int = 20,
                           max_global: int = 100,
                           app: FastAPI = None) -> None:
    r"""Add sent message to cache."""
    if cache_label in ['__all__', '__labels__', 'all']:
        raise exceptions.ReservedMessageLabel

    now_dt: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
    now: float = now_dt.timestamp()
    expires_at: float = now + cache_ttl_seconds
    # Round up to the nearest second.
    expire_unix: int = math.ceil(expires_at)

    # Explicit separators eliminate whitespace.
    entry: list[str] = json.dumps(
        [now_dt.isoformat(timespec='minutes'), message],
        separators=(',', ':'),
    )

    targets: list[tuple] = [
        (f'msg:{cache_label}', max_per_label),
        (ALL_KEY, max_global),
    ]

    async with app.state.valkey_client.pipeline() as pipe:
        # If label not in cache...
        if not await app.state.valkey_client.sismember(LABELS_KEY,
                                                       cache_label):

            # ...Check if there is more space for a new label
            active: list[str] = await get_public_labels(app)
            projected_bytes: int = sum(
                len(lbl) for lbl in active) + len(active) + len(cache_label)
            if projected_bytes > MAX_LABELS_PAYLOAD:
                raise exceptions.LabelExceedsLoraPayload

        # Add label to label key set.
        pipe.sadd(LABELS_KEY, cache_label)
        pipe.expireat(LABELS_KEY, expire_unix, gt=True)

        for key, max_items in targets:
            # Add message to sorted label set.
            pipe.zadd(key, {entry: expires_at})

            # Evict old messages by date that expired in the past or just
            # expired.
            pipe.zremrangebyscore(key, '-inf', now)

            # Evict old mesages so that at most max_items are kept.
            # -(max_items + 1) is the last inclusive index to keep,
            # going backwards.
            pipe.zremrangebyrank(key, 0, -(max_items + 1))

            # Update expiration timestamp of the current label.
            pipe.expireat(key, expire_unix, gt=True)
        await pipe.execute()


async def get_messages(cache_label: str,
                       limit: int = 5,
                       app: FastAPI = None) -> list[tuple[str, str]]:
    r"""Get messages from a label."""
    key = ALL_KEY if cache_label in ['*', 'all'] else f'msg:{cache_label}'
    now = time.time()

    async with app.state.valkey_client.pipeline() as pipe:
        pipe.zremrangebyscore(key, '-inf', now)

        # Get all messages from oldest to newest.
        pipe.zrange(key, 0, -1)

        _, raw_entries = await pipe.execute()

    return [tuple(json.loads(item)) for item in raw_entries[:limit]]


# Valkey interfaces.
async def valkey_set_motd(message: str, is_truncated: bool,
                          app: FastAPI) -> bool:
    r"""Set MOTD."""
    is_created: bool = False
    try:
        is_created = await set_motd(message, is_truncated, app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e

    return is_created


async def valkey_get_motd(app: FastAPI) -> tuple[str | None, bool]:
    r"""Get MOTD."""
    motd: str = None
    is_truncated: bool = False
    try:
        motd, is_truncated = await get_motd(app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e

    return motd, is_truncated


async def valkey_delete_motd(app: FastAPI) -> bool:
    r"""Delete MOTD."""
    ok: bool = False
    try:
        ok = await delete_motd(app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e

    return ok


async def valkey_get_public_labels(app: FastAPI) -> list[str]:
    r"""Get message labels."""
    try:
        labels: list[str] = await get_public_labels(app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e

    return labels


async def valkey_add_sent_message(message: str,
                                  cache_label: str,
                                  cache_ttl_seconds: int,
                                  max_per_label: int = 20,
                                  max_global: int = 100,
                                  app: FastAPI = None):
    r"""Add sent messages via API into the Valkey cache."""
    try:
        await add_sent_message(message, cache_label, cache_ttl_seconds,
                               max_per_label, max_global, app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e
    except (exceptions.ReservedMessageLabel,
            exceptions.LabelExceedsLoraPayload):
        raise


async def valkey_get_messages(cache_label: str,
                              limit: int = 5,
                              app=None) -> list[tuple[str, str]]:
    r"""Get sent messages via API from the Valkey cache."""
    try:
        messages: list[tuple[str, str]] = await get_messages(
            cache_label, limit, app)
    except valkey.exceptions.ValkeyError as e:
        raise exceptions.ValkeyCacheUnavailable from e

    return messages
