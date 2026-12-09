# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

import datetime
import json
import math
import time

import valkey

from . import http_exceptions

ALL_KEY = 'msg:__all__'
LABELS_KEY = 'msg:__labels__'
MAX_LABELS_PAYLOAD = 190


async def set_motd(message: str, is_truncated: bool, app) -> bool:
    """Set the MOTD and its truncation status.

    Returns True if newly created, False if updated.
    """
    payload = json.dumps({'message': message, 'truncated': is_truncated})
    previous_value: str | None = await app.state.valkey_client.set('motd',
                                                                   payload,
                                                                   get=True)
    return previous_value is None


async def get_motd(app) -> tuple[str | None, bool]:
    """Get the MOTD.

    Returns the MOTD string and the truncation status.
    """
    raw_value: str | None = await app.state.valkey_client.get('motd')
    if raw_value is None:
        return None, False

    data = json.loads(raw_value)
    return data['message'], bool(data['truncated'])


async def delete_motd(app) -> bool:
    """Delete the MOTD.

    Returns True if deleted, False if it did not exist.
    """
    deleted_count: int = await app.state.valkey_client.delete('motd')
    return deleted_count == 1


async def get_public_labels(app) -> list[str]:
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
                           app=None) -> None:
    if cache_label in ['__all__', '__labels__', 'all']:
        raise ValueError(f"Reserved label: {cache_label}")

    now_dt: datetime.datetime = datetime.datetime.now(datetime.timezone.utc)
    now: float = now_dt.timestamp()
    expires_at: float = now + cache_ttl_seconds
    # Round up to the nearest second.
    expire_unix: int = math.ceil(expires_at)

    # separators: for the most compact JSON, specify (',', ':') to eliminate
    # whitespace.
    entry: list[str] = json.dumps(
        [now_dt.isoformat(timespec='minutes'), message],
        separators=(',', ':'),
    )

    targets: list[tuple] = [
        (f"msg:{cache_label}", max_per_label),
        (ALL_KEY, max_global),
    ]

    async with app.state.valkey_client.pipeline() as pipe:

        # If label not in cache...
        if not await app.state.valkey_client.sismember(LABELS_KEY,
                                                       cache_label):

            # ...Check if there is more space for a new label
            active = await get_public_labels(app)
            projected_bytes = sum(
                len(lbl) for lbl in active) + len(active) + len(cache_label)
            if projected_bytes > MAX_LABELS_PAYLOAD:
                raise ValueError(
                    'Adding this label would exceed the 200-byte LoRa label list limit'
                )

        # Add label to label key set.
        pipe.sadd(LABELS_KEY, cache_label)
        pipe.expireat(LABELS_KEY, expire_unix, gt=True)

        # print("~~~")
        for key, max_items in targets:
            # print(f'key={key}')
            # print(f'entry={entry}')
            # print(expires_at)
            # print("===")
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
        # print("-----")


async def get_messages(cache_label: str,
                       limit: int = 5,
                       app=None) -> list[tuple[str, str]]:
    key = ALL_KEY if cache_label in ['*', 'all'] else f"msg:{cache_label}"
    now = time.time()

    async with app.state.valkey_client.pipeline() as pipe:
        pipe.zremrangebyscore(key, '-inf', now)

        # Get all messages from oldest to newest.
        pipe.zrange(key, 0, -1)

        _, raw_entries = await pipe.execute()

    # FIXME.


#    print(raw_entries)
#    print(type(raw_entries))

    return [tuple(json.loads(item)) for item in raw_entries[:limit]]


async def valkey_set_motd(message: str, is_truncated: bool, app) -> bool:
    is_created: bool = False
    try:
        is_created = await set_motd(message, is_truncated, app)
    except valkey.exceptions.ValkeyError as e:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503 from e

    return is_created


async def valkey_get_motd(app) -> tuple[str | None, bool]:
    motd: str = None
    is_truncated: bool = False
    try:
        motd, is_truncated = await get_motd(app)
    except valkey.exceptions.ValkeyError as e:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503 from e

    return motd, is_truncated


async def valkey_delete_motd(app) -> bool:
    ok: bool = False
    try:
        ok = await delete_motd()
    except valkey.exceptions.ValkeyError as e:
        raise http_exceptions.VALKEY_CACHE_UNAVAILABLE_503 from e

    return ok
