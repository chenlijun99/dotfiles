"""Plan and apply an OpenShell configuration declared in Nix."""

from __future__ import annotations

import argparse
import json
import logging
import os
import shlex
import subprocess
from pathlib import Path

from planning import Plan, make_plan
from reconcile import apply
from state import ApplyError, Inventory

LOG = logging.getLogger(__name__)


class CommandRunner:
    def __init__(self, target: dict):
        self.env = os.environ.copy()
        # OpenShell prioritizes an endpoint override over its named gateway.
        self.env.pop("OPENSHELL_GATEWAY_ENDPOINT", None)
        self.env.pop("OPENSHELL_GATEWAY_INSECURE", None)
        self.env.update(
            OPENSHELL_GATEWAY=target["gateway"],
            OPENSHELL_WORKSPACE=target["workspace"],
        )

    def __call__(self, command: list[str], *, step: str, capture: bool = False) -> str:
        if not capture:
            LOG.info("%s", step)
        LOG.debug("Running %s", shlex.join(command))
        try:
            result = subprocess.run(
                command,
                env=self.env,
                check=True,
                text=True,
                stdout=subprocess.PIPE if capture else None,
            )
        except subprocess.CalledProcessError as error:
            raise ApplyError(
                f"{step} failed with exit code {error.returncode}.",
                output=error.stdout,
            ) from None
        return result.stdout.strip() if capture else ""


def confirm_prune(plan: Plan) -> bool:
    print(plan.describe(), flush=True)
    try:
        return input(
            "Apply this plan, including the listed deletions? [y/N] "
        ).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(prog="openshell-config", description=__doc__)
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("plan", "apply"):
        command = commands.add_parser(action)
        command.add_argument(
            "sandbox",
            nargs="?",
            help="Omit to operate on the entire declared workspace",
        )
        command.add_argument(
            "--refresh-provider",
            action="append",
            default=[],
            metavar="NAME",
            help="Run the refresh command for this managed provider (repeatable)",
        )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s"
    )
    try:
        manifest = json.loads(Path(os.environ["OPENSHELL_CONFIG_MANIFEST"]).read_text())
        if manifest.get("version") != 2:
            raise ApplyError("Unsupported OpenShell manifest version.")
        command = CommandRunner(manifest["target"])
        refresh = set(args.refresh_provider)
        if args.action == "plan":
            print(
                make_plan(
                    manifest, Inventory(command), args.sandbox, refresh
                ).describe()
            )
        else:
            apply(
                manifest,
                args.sandbox,
                command=command,
                refresh=refresh,
                confirm=confirm_prune,
            )
    except (ApplyError, OSError, ValueError, KeyError) as error:
        LOG.error("OpenShell configuration failed. %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
