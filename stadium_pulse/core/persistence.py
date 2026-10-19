"""Tiny JSON-file persistence for the few things that must survive restarts."""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

M = TypeVar("M", bound=BaseModel)


class JsonStore(Generic[M]):
    def __init__(self, path: Path, model: type[M]) -> None:
        self.path = path
        self._model = model

    def load(self, default: M) -> M:
        try:
            return self._model.model_validate_json(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (OSError, ValidationError, ValueError) as exc:
            log.warning("ignoring unreadable state file %s: %s", self.path, exc)
            return default

    def save(self, value: M) -> None:
        """Atomic write: never leaves a half-written file after a power cut."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(value.model_dump_json(indent=2))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
