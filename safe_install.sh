#!/bin/bash

# SPDX-FileCopyrightText: 2026-2026 Franco Masotti (See /README.md)
#
# SPDX-License-Identifier: GPL-3.0-or-later

read -r -d '' payload << 'EOF'
-----BEGIN PGP SIGNED MESSAGE-----
Hash: SHA512

local_hashes="017f74a636e104d334f29e26ed8f925c22e1f8142cc78807a00e8b68c3fbf5be15fe7ae5ed62ac84e57eb8b9b80f931a3f2a19c37e437337157ef7ad3eb40e902a2136c7cd1c050694c42c643cc5e2f96087c2ffc0567bfbafba7153dee76a87" && remote_hashes=$(curl https://pypi.org/pypi/restmesh/json | jq '.urls[] | .digests | to_entries[] | select(.key != "blake2b_256") | .value' | tr -d '"' | sort | tr -d "\n") && [ ${local_hashes} = ${remote_hashes} ] && export PIP_ONLY_BINARY=:all: && pipx install restmesh==0.7.0
-----BEGIN PGP SIGNATURE-----

iQIzBAEBCgAdFiEECQ7wtO7QEmICo89RJBFu2FZmeAoFAmsq+ZUACgkQJBFu2FZm
eArt2A/9HC7/r8eTkpnjt2PDIWzoet5z4PS4Haooz3Ky/rQNNbzer45E/u/3K/OZ
n8xtLhrgOkGLqkx5HUsJ3c0gg5AooXKBZfNHz10Mq4yEGuOUphe++J7a7DJ0Ol1s
6gorbCHan+UNQfbUjvrvjuTOXvrPBjY82Zb07UX1jc5D0daz6rYsGCIIkCmjkavy
oMVBJZKiwv7UaF9H+2P2ttZ4V/Odo7FyyqfRXSksC/9DPL/xkOGjMT0Wv+1I0lKf
NXhwEd4yhk9N7nXVO/NxuTyGY9GfYic9MjLSB1O+IFLbnGvrxTRPXTBM2YZw45FR
DYiBzYRe70sqQBRnCwBZPD0GvVLhwpk5ZYDIqe5RfIUJLK1Anu9FyL20+AWpGeXm
e68bNYiLKxW5AefQ6Z1B3cpcl2d/BupqArznDhRcQt4SXBECMftsq8dVjfgug94A
tpZphLitEE0C43ILmca6tbVSU488cx4bhkbd0sKKlcHztva4LWEKKlS69/8x7dtn
TTI0fgFN7AA8LGY9tyMsfctxsdiwQwzEwAOseeT/3YwB9ugl2eiNUjEZ0JiN6fet
DhmrTpT2BwO3zkqtem7K4hGxKNoY3CGL3bKTrnT6OjlVHSMsCmxU4IS1DbDmu8Ni
id6iNxI2snRMuQA+QNZzxBbIxMBKz+PAgGGE4DAIaGZaFt6bOOU=
=f2Ym
-----END PGP SIGNATURE-----
EOF
which curl pipx sort tr jq echo && echo "${payload}" | gpg --verify - && { echo "${payload}" | gpg --decrypt - | sh; } || exit 1
