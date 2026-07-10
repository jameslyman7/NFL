"""Windows SSL bootstrap — import before any HTTPS downloads."""

from __future__ import annotations

import os
import sys


def configure() -> None:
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
