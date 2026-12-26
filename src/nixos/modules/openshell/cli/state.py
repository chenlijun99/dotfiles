"""Runtime inventory and completion receipts for OpenShell configuration."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from ruamel.yaml import YAML

BASE_ANNOTATION = "clj.openshell/base"


class ApplyError(RuntimeError):
    """The declared state cannot be planned or applied safely."""

    def __init__(self, message: str, *, output: str | None = None):
        super().__init__(message)
        self.output = output


def read_yaml(path: str) -> dict:
    return YAML(typ="safe").load(Path(path))


def base_fingerprint(spec: dict) -> str:
    base = {key: spec[key] for key in ("rootfs", "environment")}
    return hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()


def state_path(name: str) -> Path:
    root = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return root / "clj-openshell" / name


def read_receipt(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def save_receipt(path: Path, state: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(state, stream)
        temporary = Path(stream.name)
    temporary.replace(path)


class Inventory:
    def __init__(self, command: Callable):
        self.command = command

    def read(self, *args: str):
        step = f"Reading OpenShell {' '.join(args[:2])}"
        return json.loads(
            self.command(["openshell", *args, "-o", "json"], step=step, capture=True)
        )

    def paged(self, kind: str, field: str) -> dict[str, dict]:
        result = {}
        token = ""
        while True:
            args = ("--page-token", token) if token else ()
            page = self.read(kind, "list", *args)
            result.update((record["name"], record) for record in page[field])
            token = page.get("next_page_token")
            if not token:
                return result

    def sandboxes(self) -> dict[str, dict]:
        return self.paged("sandbox", "sandboxes")

    def providers(self) -> dict[str, dict]:
        return self.paged("provider", "providers")

    def profiles(self) -> dict[str, dict]:
        return {
            row["id"]: row
            for row in self.read("profile", "list")
            if row["scope"] == "workspace"
        }

    def attached(self, sandbox: str) -> set[str]:
        return {
            row["name"]
            for row in self.read("sandbox", "provider", "list", sandbox)["providers"]
        }
