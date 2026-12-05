#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Two disposable management listeners for the H7 lifecycle lab."""
import socket
import threading


def serve(port: int) -> None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(64)
    while True:
        c, _ = s.accept()
        c.close()


for p in (2222, 4443):
    threading.Thread(target=serve, args=(p,), daemon=True).start()
threading.Event().wait()
