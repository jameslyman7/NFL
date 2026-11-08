"""Windows SSL bootstrap — import before any HTTPS downloads."""

from __future__ import annotations

import os
import socket
import sys

# Seconds a download may go without receiving any data before it fails.
# Without this, a stalled GitHub/nflverse connection waits forever. It limits
# each read, not the whole download, so a large file that keeps arriving is
# fine. Code that passes its own timeout (e.g. urlopen(..., timeout=45)) keeps it.
DOWNLOAD_TIMEOUT_SECONDS = 120


def configure() -> None:
    socket.setdefaulttimeout(DOWNLOAD_TIMEOUT_SECONDS)

    if sys.platform != "win32":
        return

    # Norton/LifeLock and similar tools set this and break OpenSSL on Windows.
    os.environ.pop("SSLKEYLOGFILE", None)

    # Use the Windows certificate store (includes AV SSL inspection roots).
    # The .pth auto-loader may not run under all IDE launchers (e.g. PyCharm).
    try:
        from pip_system_certs.wrapt_requests import inject_truststore

        inject_truststore()
    except ImportError:
        import ssl

        _ = ssl.OPENSSL_VERSION


configure()
