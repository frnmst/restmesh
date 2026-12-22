# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later


# Valkey cache.
class ValkeyCacheUnavailable(BaseException):
    r"""Valkey cache unavailable."""


class ReservedMessageLabel(BaseException):
    r"""Message label is reserved."""


class LabelExceedsLoraPayload(BaseException):
    r"""Adding this label would exceed the 200-byte LoRa payload."""
