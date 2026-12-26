"""Apply an approved OpenShell configuration plan."""

from __future__ import annotations

import fcntl
import json
import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from time import time_ns

from planning import (
    Plan,
    Sandbox,
    check_policy_readiness,
    check_provider,
    make_plan,
)
from state import (
    BASE_ANNOTATION,
    ApplyError,
    Inventory,
    base_fingerprint,
    save_receipt,
    state_path,
)

LOG = logging.getLogger(__name__)


def _guest(name: str, *args: str) -> list[str]:
    return [
        "openshell",
        "sandbox",
        "exec",
        name,
        "--no-tty",
        "--no-login-shell",
        "--",
        *args,
    ]


def _home(name: str, generation: str, command: Callable) -> None:
    with tempfile.TemporaryDirectory(prefix="openshell-home-") as directory:
        cache = Path(directory) / "cache"
        command(
            [
                "nix",
                "copy",
                "--to",
                f"file://{cache}?compression=zstd",
                generation,
            ],
            step="Preparing the Home Manager closure",
        )
        remote = command(
            _guest(name, "mktemp", "-d", "/sandbox/.clj-openshell-home.XXXXXX"),
            step="Preparing the guest transfer directory",
            capture=True,
        )
        try:
            # Native upload has flow control. Exec stdin can overflow when Nix
            # streams a large closure directly through the SSH store protocol.
            command(
                [
                    "openshell",
                    "sandbox",
                    "upload",
                    "--no-git-ignore",
                    name,
                    str(cache),
                    f"{remote}/",
                ],
                step="Uploading Home Manager to the guest",
            )
            # This cache contains the host's local builds. It is transferred
            # through OpenShell's authenticated upload without a public server.
            command(
                _guest(
                    name,
                    "nix",
                    "copy",
                    "--no-check-sigs",
                    "--from",
                    f"file://{remote}/cache",
                    generation,
                ),
                step="Importing Home Manager in the guest",
            )
        finally:
            try:
                command(
                    _guest(name, "rm", "-rf", "--", remote),
                    step="Removing guest transfer files",
                )
            except (RuntimeError, OSError):
                LOG.warning("Could not remove the guest transfer directory %s.", remote)
    command(
        _guest(name, "env", "USER=sandbox", f"{generation}/activate"),
        step="Activating guest Home Manager",
    )


def _save_pending(sandbox: Sandbox, pending: set[str]) -> None:
    if pending:
        sandbox.state["pending_providers"] = sorted(pending)
    else:
        sandbox.state.pop("pending_providers", None)
    save_receipt(sandbox.receipt, sandbox.state)


def _remember_changes(sandbox: Sandbox, providers: set[str]) -> None:
    previous = sandbox.pending_providers
    if providers - previous:
        _save_pending(sandbox, previous | providers)


def _apply_profiles(plan: Plan, inventory: Inventory) -> None:
    if not plan.profiles:
        return
    providers = inventory.providers()
    command = inventory.command
    for change in plan.profiles:
        profile = change.profile
        if change.version is None:
            command(
                ["openshell", "profile", "import", "-f", profile.path],
                step=f"Importing profile {profile.id}",
            )
            continue
        affected = {
            name for name, row in providers.items() if row["type"] == profile.id
        }
        for sandbox in plan.sandboxes:
            _remember_changes(sandbox, sandbox.attached & affected)
        with tempfile.TemporaryDirectory(prefix="openshell-profile-") as directory:
            update = Path(directory) / "profile.json"
            update.write_text(
                json.dumps({**profile.content, "resource_version": change.version})
            )
            command(
                ["openshell", "profile", "update", profile.id, "-f", str(update)],
                step=f"Updating shared profile {profile.id}",
            )


def _apply_providers(plan: Plan, inventory: Inventory) -> None:
    for change in plan.providers:
        if change.action == "Create":
            save_receipt(change.receipt, {"creation_pending": True})
        elif change.action == "Refresh":
            for sandbox in plan.sandboxes:
                _remember_changes(sandbox, sandbox.attached & {change.name})
        if change.command:
            inventory.command(
                change.command,
                step=f"Running {change.action.lower()} command for provider {change.name}",
            )
        current = inventory.providers().get(change.name)
        if current is None:
            raise ApplyError(
                f"Provider {change.name} is missing after its configured command."
            )
        check_provider(change.name, current, change.profile)
        change.receipt.unlink(missing_ok=True)


def _create_sandbox(sandbox: Sandbox, inventory: Inventory) -> None:
    name, spec = sandbox.name, sandbox.spec
    args = [
        "openshell",
        "sandbox",
        "create",
        "--name",
        name,
        "--detach",
        "--no-auto-providers",
        "--approval-mode",
        "manual",
        "--from",
        spec["rootfs"],
        "--policy",
        spec["policy"],
        "--annotation",
        f"{BASE_ANNOTATION}={base_fingerprint(spec)}",
    ]
    for key, value in spec["environment"].items():
        args += ["--env", f"{key}={value}"]
    for provider in spec["providers"]:
        args += ["--provider", provider]
    # OpenShell runs one main command. Keep it alive independently of exec shells.
    inventory.command(
        [*args, "--", "sleep", "infinity"], step=f"Creating sandbox {name}"
    )
    sandbox.current = inventory.read("sandbox", "get", name)
    sandbox.attached = sandbox.desired_providers


def _expired_providers(inventory: Inventory, sandbox: str) -> list[str]:
    attached = inventory.attached(sandbox)
    now_ms = time_ns() // 1_000_000
    return sorted(
        name
        for name, provider in inventory.providers().items()
        if name in attached
        and any(
            expiry <= now_ms
            for expiry in provider.get("credential_expires_at_ms", {}).values()
        )
    )


def _wait_for_provider(
    inventory: Inventory, action: str, sandbox: str, provider: str
) -> None:
    step = (
        f"Waiting for provider {provider} in {sandbox}"
        if action == "status"
        else f"{action.capitalize()} provider {provider} for {sandbox}"
    )
    LOG.info("%s", step)
    try:
        inventory.command(
            [
                "openshell",
                "sandbox",
                "provider",
                action,
                sandbox,
                provider,
                "--wait",
                "-o",
                "json",
            ],
            step=step,
            capture=True,
        )
    except ApplyError as error:
        try:
            (target,) = json.loads(error.output or "{}")["targets"]
            state, reason = target["state"], target["reason"]
        except (ValueError, KeyError, TypeError):
            raise error from None
        if reason != "credential_expired":
            raise ApplyError(
                f"{error} OpenShell readiness returned {state} ({reason})."
            ) from None

        # The readiness reason covers all providers attached to the sandbox.
        try:
            expired = _expired_providers(inventory, sandbox)
        except (ApplyError, OSError, ValueError, KeyError, TypeError):
            expired = []
        source = f" from {', '.join(expired)}" if expired else ""
        message = (
            f"Sandbox {sandbox} readiness is blocked by expired credentials{source}."
        )
        if action != "status" and (target.get("receipt") or {}).get("persisted_time"):
            message = f"OpenShell saved the provider change for {provider}. {message}"
        raise ApplyError(
            f"{message} Refresh the credentials and rerun apply."
        ) from None


def _apply_sandbox(sandbox: Sandbox, inventory: Inventory) -> None:
    command = inventory.command
    name, spec = sandbox.name, sandbox.spec
    if sandbox.current is None:
        _create_sandbox(sandbox, inventory)
    elif sandbox.policy_changed:
        command(
            ["openshell", "policy", "set", name, "--policy", spec["policy"], "--wait"],
            step=f"Updating sandbox policy for {name}",
        )
        active = inventory.read("policy", "get", name, "--base")
        check_policy_readiness(inventory, name, active["version"])

    desired = sandbox.desired_providers
    affected = bool(sandbox.pending_providers) or sandbox.attached != desired
    if sandbox.refresh_needed and not sandbox.state.get("refresh_pending"):
        sandbox.state["refresh_pending"] = True
        save_receipt(sandbox.receipt, sandbox.state)
    for action, providers in (
        ("detach", sandbox.attached - desired),
        ("attach", desired - sandbox.attached),
    ):
        for provider in sorted(providers):
            _remember_changes(sandbox, {provider})
            _wait_for_provider(inventory, action, name, provider)
            _save_pending(sandbox, sandbox.pending_providers - {provider})
    for provider in sorted(sandbox.pending_providers):
        _wait_for_provider(inventory, "status", name, provider)
        _save_pending(sandbox, sandbox.pending_providers - {provider})

    if sandbox.home_changed:
        _home(name, spec["home"], command)
        sandbox.state["home"] = spec["home"]
        save_receipt(sandbox.receipt, sandbox.state)
    if sandbox.bootstrap_changed:
        command(
            [*spec["bootstrapCommand"], name],
            step=f"Initializing guest checkouts in {name}",
        )
        sandbox.state["bootstrap"] = spec["bootstrapCommand"]
        save_receipt(sandbox.receipt, sandbox.state)
    if sandbox.refresh_needed:
        command(
            _guest(name, *spec["refreshCommand"]),
            step=f"Refreshing clients in {name}",
        )
        del sandbox.state["refresh_pending"]
        save_receipt(sandbox.receipt, sandbox.state)
    elif affected:
        LOG.info(
            "Provider settings changed for %s. Refresh long-lived clients.",
            name,
        )


def _delete_confirmed(
    plan: Plan, inventory: Inventory, kind: str, identities: dict[str, str | int]
) -> None:
    for deletion in plan.deletions:
        if deletion.kind != kind:
            continue
        if identities.get(deletion.name) == deletion.identity:
            inventory.command(
                ["openshell", deletion.kind, "delete", deletion.name],
                step=deletion.description,
            )
        else:
            LOG.info(
                "Skipping %s %s because it changed, is in use, or is absent. Run plan again.",
                deletion.kind,
                deletion.name,
            )


def _prune(plan: Plan, inventory: Inventory) -> None:
    kinds = {item.kind for item in plan.deletions}
    if "sandbox" in kinds:
        _delete_confirmed(
            plan,
            inventory,
            "sandbox",
            {name: row["id"] for name, row in inventory.sandboxes().items()},
        )
    if "provider" in kinds:
        # Include sandboxes created since confirmation and ones that could not be deleted.
        in_use = set().union(
            *(inventory.attached(name) for name in inventory.sandboxes())
        )
        _delete_confirmed(
            plan,
            inventory,
            "provider",
            {
                name: row["id"]
                for name, row in inventory.providers().items()
                if name not in in_use
            },
        )
    if "profile" in kinds:
        in_use = {row["type"] for row in inventory.providers().values()}
        _delete_confirmed(
            plan,
            inventory,
            "profile",
            {
                name: row["resource_version"]
                for name, row in inventory.profiles().items()
                if row["source"] == "user" and name not in in_use
            },
        )


def apply(
    manifest: dict,
    name: str | None = None,
    *,
    command: Callable,
    refresh: set[str] | None = None,
    confirm: Callable[[Plan], bool] | None = None,
) -> None:
    # Serialize local applies, including shared provider changes and host receipts.
    directory = state_path("apply.lock").parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "apply.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        inventory = Inventory(command)
        plan = make_plan(manifest, inventory, name, refresh)
        if plan.deletions and (confirm is None or not confirm(plan)):
            raise ApplyError("Apply cancelled. The workspace has not changed.")
        for sandbox in plan.sandboxes:
            if sandbox.current is None or sandbox.policy_changed:
                command(
                    ["openshell", "policy", "lint", sandbox.spec["policy"]],
                    step=f"Validating sandbox policy for {sandbox.name}",
                )
        _apply_profiles(plan, inventory)
        _apply_providers(plan, inventory)
        for sandbox in plan.sandboxes:
            _apply_sandbox(sandbox, inventory)
        _prune(plan, inventory)
        LOG.info("Applied configuration for %s.", name or plan.target["workspace"])
