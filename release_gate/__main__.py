# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""Serve the app with uvicorn: `python -m release_gate`. This is what the container runs."""

import os
import sys

import uvicorn

from release_gate.api import create_app
from release_gate.data import DataError
from release_gate.releases import StorageError

# Anyone who reaches the port can promote and roll back, so a run on a laptop listens
# only there. The image sets RELEASE_GATE_HOST=0.0.0.0, which Docker's port mapping needs.
DEFAULT_HOST = "127.0.0.1"
PORT = 8000
# On SIGTERM uvicorn stops accepting connections and lets requests in flight finish for
# this long. Docker kills 10 s after SIGTERM and Kubernetes 30 s, so 5 s fits both; the
# slowest request takes milliseconds.
GRACEFUL_SHUTDOWN_SECONDS = 5


def main() -> None:
    try:
        app = create_app()
    except (DataError, StorageError):
        sys.exit(1)  # create_app has logged why, as one JSON line
    uvicorn.run(
        app,
        host=os.environ.get("RELEASE_GATE_HOST", DEFAULT_HOST),
        port=PORT,
        log_config=None,  # create_app has set up logging; uvicorn's lines go through it
        access_log=False,  # the app writes its own line per request, with the request id
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )


if __name__ == "__main__":
    main()
