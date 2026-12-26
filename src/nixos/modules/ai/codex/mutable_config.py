"""Merge Home Manager settings into a writable Codex config."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path
from typing import Any

import tomli_w
import tomllib


class ConfigError(RuntimeError):
    """Raised when merging would risk corrupting the configuration."""


def parse_toml(text: str, source: str) -> dict[str, Any]:
    if not text.strip():
        return {}
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"cannot parse {source}: {error}") from error


def deep_merge(
    base: dict[str, Any],
    override: dict[str, Any],
) -> dict[str, Any]:
    """Recursively merge dictionaries, with override values winning."""
    result = dict(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(current, dict) and isinstance(value, dict):
            result[key] = deep_merge(current, value)
        else:
            result[key] = value
    return result


def merge_config(existing: str, static: str) -> str:
    existing_settings = parse_toml(existing, "existing config")
    static_settings = parse_toml(static, "static config")
    merged = deep_merge(existing_settings, static_settings)
    return tomli_w.dumps(merged)


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()

    static = arguments.static.read_bytes().decode("utf-8")
    existing = ""
    if arguments.output.is_file() and not arguments.output.is_symlink():
        existing = arguments.output.read_bytes().decode("utf-8")

    try:
        merged = merge_config(existing, static)
    except ConfigError as error:
        parser.error(str(error))
    atomic_write(arguments.output, merged)


if __name__ == "__main__":
    main()
