#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Management-listener check used by the H7 lifecycle lab."""
import socket
import sys

for port in (2222, 4443):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=1)
        s.close()
    except OSError:
        sys.exit(1)
sys.exit(0)
