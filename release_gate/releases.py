# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Zuhal Karadavut

"""The release history, kept in one JSON file.

The file holds two things:
- `history`: every event in order (the first release, each promotion, each
  rollback). Events are only ever added.
- `active`: the ids of the promotion events that are still live, oldest
  first. The last one is the current release, the one before it the
  previous release. A rollback removes the last id.

Writes go to a temporary file that then replaces the old one, so a crash
cannot leave half a file behind. A lock keeps two requests in one process
from writing at the same time. Several processes sharing one file are not
supported.
"""

import json
import os
import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# A write puts a complete new copy of the file next to the old one before it replaces
# it, so it needs the file's size free, plus the new event. The largest event is under
# 7 KiB: three generated reasons and an override reason of at most 500 characters,
# which JSON writes as up to 12 bytes each (an emoji). 64 KiB is nine of those.
WRITE_HEADROOM_BYTES = 64 * 1024


class ReleaseError(Exception):
    """The requested change to the release history is not allowed."""


class StorageError(Exception):
    """The release history file cannot be read or written."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ReleaseStore:
    def __init__(self, path: Path, initial_variant: str) -> None:
        self._path = path
        self._lock = threading.Lock()
        if path.exists():
            # A history that cannot be read stops the start, instead of failing every request later.
            self.view()
        else:
            first = {
                "id": 1,
                "action": "initial",
                "variant": initial_variant,
                "at": _now(),
                "promoted_by": "initial release",
                "decision": None,
                "baseline": None,
                "reasons": [],
                "override_reason": None,
            }
            self._write({"history": [first], "active": [1]})

    def _read(self) -> dict[str, Any]:
        try:
            state: dict[str, Any] = json.loads(self._path.read_text(encoding="utf-8"))
        except OSError as error:
            raise StorageError(f"the release history cannot be read: {error.strerror}") from error
        except ValueError as error:
            raise StorageError("the release history file is not valid JSON") from error
        try:
            self._view(state)
        except (KeyError, TypeError, IndexError) as error:
            raise StorageError("the release history file does not have the expected shape") from error
        return state

    def _write(self, state: dict[str, Any]) -> None:
        temporary = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
            with temporary.open("r+", encoding="utf-8") as handle:
                os.fsync(handle.fileno())
            temporary.replace(self._path)
        except OSError as error:
            if temporary.exists():
                temporary.unlink()
            raise StorageError(f"the release history cannot be saved: {error.strerror}; nothing was changed") from error

    def problems(self) -> list[str]:
        """Say why the next promotion or rollback would fail. Empty when it would not."""
        try:
            self.view()
        except StorageError as error:
            return [str(error)]
        folder = self._path.parent
        found = []
        if not os.access(folder, os.W_OK):
            found.append("the folder of the release history is not writable")
        needed = self._path.stat().st_size + WRITE_HEADROOM_BYTES
        free = shutil.disk_usage(folder).free
        if free < needed:
            found.append(f"{free} bytes free for the release history; the next write needs {needed}")
        return found

    def view(self) -> dict[str, Any]:
        """Return the current release, the previous release and the whole history, newest first."""
        with self._lock:
            return self._view(self._read())

    @staticmethod
    def _view(state: dict[str, Any]) -> dict[str, Any]:
        events = {event["id"]: event for event in state["history"]}
        active = state["active"]
        return {
            "current": events[active[-1]],
            "previous": events[active[-2]] if len(active) > 1 else None,
            "history": list(reversed(state["history"])),
        }

    def current_variant(self) -> str:
        return str(self.view()["current"]["variant"])

    def promote(
        self,
        variant: str,
        *,
        baseline: str,
        decision: str,
        reasons: list[str],
        override_reason: str | None,
    ) -> dict[str, Any]:
        """Make `variant` the current release.

        The caller has already run the gate. A decision other than "ship" is
        accepted only with an override reason, which is recorded.
        """
        reason = (override_reason or "").strip() or None
        with self._lock:
            state = self._read()
            current = self._view(state)["current"]["variant"]
            if variant == current:
                raise ReleaseError(f"{variant} is already the current release")
            if decision != "ship" and reason is None:
                raise ReleaseError(
                    f'the gate says "{decision}" for {variant}; give an override reason to promote it anyway'
                )
            event = {
                "id": len(state["history"]) + 1,
                "action": "promote",
                "variant": variant,
                "at": _now(),
                "promoted_by": "gate" if decision == "ship" else "override",
                "decision": decision,
                "baseline": baseline,
                "reasons": reasons,
                "override_reason": reason if decision != "ship" else None,
            }
            state["history"].append(event)
            state["active"].append(event["id"])
            self._write(state)
            return self._view(state)

    def rollback(self) -> dict[str, Any]:
        """Return to the previous release."""
        with self._lock:
            state = self._read()
            if len(state["active"]) <= 1:
                raise ReleaseError("there is no previous release to roll back to")
            events = {event["id"]: event for event in state["history"]}
            leaving = events[state["active"].pop()]
            returning = events[state["active"][-1]]
            state["history"].append(
                {
                    "id": len(state["history"]) + 1,
                    "action": "rollback",
                    "variant": returning["variant"],
                    "at": _now(),
                    "promoted_by": "rollback",
                    "decision": None,
                    "baseline": None,
                    "reasons": [f"rolled back from {leaving['variant']} to {returning['variant']}"],
                    "override_reason": None,
                }
            )
            self._write(state)
            return self._view(state)
