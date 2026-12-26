"""Compare a Nix declaration with the selected OpenShell workspace."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from state import (
    BASE_ANNOTATION,
    ApplyError,
    Inventory,
    base_fingerprint,
    read_receipt,
    read_yaml,
    state_path,
)


@dataclass(frozen=True)
class Profile:
    path: str
    content: dict

    @property
    def id(self) -> str:
        return self.content["id"]


@dataclass(frozen=True)
class ProfileChange:
    profile: Profile
    version: int | None


@dataclass(frozen=True)
class ProviderChange:
    name: str
    action: str
    command: list[str]
    profile: Profile
    receipt: Path


@dataclass
class Sandbox:
    name: str
    spec: dict
    current: dict | None
    attached: set[str]
    state: dict
    policy_changed: bool = False
    refresh_needed: bool = False

    @property
    def desired_providers(self) -> set[str]:
        return set(self.spec["providers"])

    @property
    def home_changed(self) -> bool:
        return self.state.get("home") != self.spec["home"]

    @property
    def bootstrap_changed(self) -> bool:
        return bool(self.spec["bootstrapCommand"]) and (
            self.state.get("bootstrap") != self.spec["bootstrapCommand"]
        )

    @property
    def pending_providers(self) -> set[str]:
        return set(self.state.get("pending_providers", []))

    @property
    def receipt(self) -> Path:
        assert self.current is not None
        return state_path(f"{self.current['id']}.json")


@dataclass(frozen=True)
class Deletion:
    kind: str
    name: str
    identity: str | int

    @property
    def description(self) -> str:
        disk = " and its writable disk" if self.kind == "sandbox" else ""
        return f"Delete {self.kind} {self.name}{disk}"


@dataclass
class Plan:
    target: dict
    profiles: list[ProfileChange]
    providers: list[ProviderChange]
    sandboxes: list[Sandbox]
    deletions: list[Deletion]

    def describe(self) -> str:
        lines = []
        for change in self.profiles:
            action = "Import" if change.version is None else "Update shared"
            lines.append(f"{action} profile {change.profile.id}")
        for change in self.providers:
            lines.append(
                f"{change.action} provider {change.name} using its configured command"
            )
        for sandbox in self.sandboxes:
            name = sandbox.name
            if sandbox.current is None:
                lines.append(f"Create sandbox {name}")
            else:
                if sandbox.policy_changed:
                    lines.append(f"Update policy for {name}")
                for provider in sorted(sandbox.attached - sandbox.desired_providers):
                    lines.append(f"Detach provider {provider} from {name}")
                for provider in sorted(sandbox.desired_providers - sandbox.attached):
                    lines.append(f"Attach provider {provider} to {name}")
                if sandbox.pending_providers:
                    lines.append(f"Resume provider readiness checks for {name}")
            if sandbox.home_changed:
                lines.append(f"Activate Home Manager in {name}")
            if sandbox.bootstrap_changed:
                lines.append(f"Run bootstrap command for {name}")
            if sandbox.refresh_needed:
                lines.append(f"Run refresh command in {name}")
        lines.extend(deletion.description for deletion in self.deletions)
        target = (
            f"Gateway {self.target['gateway']}, workspace {self.target['workspace']}"
        )
        return "\n".join([target, *(lines or ["No changes."])])


def normal_profile(value: Any) -> Any:
    if isinstance(value, list):
        return [normal_profile(item) for item in value]
    if not isinstance(value, dict):
        return value
    ignored = {"resource_version", "source", "scope"}
    result = {
        key: normal_profile(item)
        for key, item in value.items()
        if key not in ignored and item not in (None, "", [], {})
    }
    if result.get("category") == "other":
        del result["category"]
    if result.get("required") is False:
        del result["required"]
    if result.get("inference_capable") is False:
        del result["inference_capable"]
    return result


def _profiles_by_provider(manifest: dict) -> dict[str, Profile]:
    files = {}
    ids = {}
    result = {}
    for name, spec in manifest["providers"].items():
        path = spec["profile"]
        if path not in files:
            files[path] = Profile(path, read_yaml(path))
        profile = files[path]
        previous = ids.setdefault(profile.id, profile)
        if normal_profile(previous.content) != normal_profile(profile.content):
            raise ApplyError(f"Conflicting declarations for profile {profile.id}.")
        result[name] = previous
    return result


def _check_ownership(manifest: dict, profiles: dict[str, Profile]) -> None:
    names = {
        "sandboxes": set(manifest["sandboxes"]),
        "providers": set(manifest["providers"]),
        "profiles": {profile.id for profile in profiles.values()},
    }
    for kind, declared in names.items():
        conflict = declared.intersection(manifest["unmanaged"][kind])
        if conflict:
            raise ApplyError(
                f"{kind.capitalize()} declared both managed and unmanaged: {', '.join(sorted(conflict))}."
            )


def _check_base(name: str, spec: dict, current: dict) -> None:
    actual = current.get("annotations", {}).get(BASE_ANNOTATION)
    if actual is None:
        raise ApplyError(
            f"Sandbox {name} has no recorded base fingerprint. Declare a new sandbox with a different name, or save your work and remove this sandbox before applying again."
        )
    if actual != base_fingerprint(spec):
        raise ApplyError(
            f"Sandbox {name} requires a new base image or creation environment. Its disk is preserved. Create a sandbox with a new name after saving your work."
        )
    if current["phase"] != "Ready":
        raise ApplyError(
            f"Sandbox {name} is {current['phase']}. Start or repair it before applying."
        )


def _normal_policy(value: dict) -> dict:
    # The driver adds these protected paths when it creates a sandbox.
    protected = {"/usr", "/lib", "/etc", "/var/log", "/proc", "/dev/urandom"}
    filesystem = value.get("filesystem_policy", {})
    readonly = filesystem.get("read_only", [])
    if "/" in readonly:
        return {
            **value,
            "filesystem_policy": {
                **filesystem,
                "read_only": sorted(set(readonly) | protected),
            },
        }
    return value


def check_policy_readiness(inventory: Inventory, name: str, version: int) -> None:
    # The default policy view shows the saved revision even before the guest loads it.
    revision = inventory.read("policy", "get", name, "--rev", str(version), "--base")
    if revision["status"] != "loaded":
        raise ApplyError(
            f"Sandbox {name} policy revision {version} is {revision['status']}. Apply again after the guest loads it."
        )


def _sandbox_plan(
    inventory: Inventory, name: str, spec: dict, current: dict | None
) -> Sandbox:
    sandbox = Sandbox(name, spec, current, set(), {})
    if current is None:
        return sandbox
    _check_base(name, spec, current)
    sandbox.state = read_receipt(sandbox.receipt)
    sandbox.attached = inventory.attached(name)
    active = inventory.read("policy", "get", name, "--base")
    sandbox.policy_changed = _normal_policy(active["policy"]) != _normal_policy(
        read_yaml(spec["policy"])
    )
    if (
        not sandbox.policy_changed
        and current["current_policy_version"] != active["version"]
    ):
        check_policy_readiness(inventory, name, active["version"])
    return sandbox


def check_provider(
    name: str, current: dict, profile: Profile, *, check_keys: bool = True
) -> None:
    if current["type"] != profile.id:
        raise ApplyError(
            f"Provider {name} has type {current['type']}, expected {profile.id}."
        )
    if check_keys:
        available = set(current.get("credential_keys", []))
        for credential in profile.content.get("credentials", []):
            aliases = credential.get("env_vars") or [credential["name"]]
            if credential.get("required", False) and available.isdisjoint(aliases):
                raise ApplyError(
                    f"Provider {name} is missing declared credentials. Apply again with --refresh-provider {name}."
                )


def _provider_plan(
    manifest: dict,
    name: str,
    profile: Profile,
    current: dict | None,
    refresh: bool,
) -> ProviderChange | None:
    # A callback can save a provider before failing to finish its authorization.
    # Remember an interrupted creation by workspace and provider name.
    key = hashlib.sha256(
        json.dumps([manifest["target"], name], sort_keys=True).encode()
    ).hexdigest()
    receipt = state_path(f"provider-{key}.json")
    definition = manifest["providers"][name]
    if current is None:
        command = definition.get("createCommand", [])
        if not command:
            raise ApplyError(f"Provider {name} is missing and has no createCommand.")
        return ProviderChange(name, "Create", command, profile, receipt)
    actions = refresh or receipt.exists()
    check_provider(name, current, profile, check_keys=not actions)
    if actions:
        command = definition.get("refreshCommand", [])
        if not command:
            if receipt.exists() and not refresh:
                check_provider(name, current, profile)
                return ProviderChange(name, "Verify", [], profile, receipt)
            raise ApplyError(f"Provider {name} has no refreshCommand.")
        return ProviderChange(name, "Refresh", command, profile, receipt)
    return None


def pruning_candidates(
    manifest: dict,
    inventory: Inventory,
    sandboxes: dict[str, dict],
    providers: dict[str, dict],
    profiles: dict[str, dict],
    declared_profiles: set[str],
) -> list[Deletion]:
    unmanaged = manifest["unmanaged"]
    kept_providers = set(manifest["providers"]) | set(unmanaged["providers"])
    for name in sorted(sandboxes.keys() & set(unmanaged["sandboxes"])):
        kept_providers.update(inventory.attached(name))
    kept_profiles = declared_profiles | set(unmanaged["profiles"])
    kept_profiles.update(
        providers[name]["type"] for name in providers.keys() & kept_providers
    )
    extra_sandboxes = (
        sandboxes.keys() - manifest["sandboxes"].keys() - set(unmanaged["sandboxes"])
    )
    return [
        *(
            Deletion("sandbox", name, sandboxes[name]["id"])
            for name in sorted(extra_sandboxes)
        ),
        *(
            Deletion("provider", name, providers[name]["id"])
            for name in sorted(providers.keys() - kept_providers)
        ),
        *(
            Deletion("profile", name, profiles[name]["resource_version"])
            for name in sorted(profiles.keys() - kept_profiles)
            if profiles[name]["source"] == "user"
        ),
    ]


def make_plan(
    manifest: dict,
    inventory: Inventory,
    name: str | None = None,
    refresh: set[str] | None = None,
) -> Plan:
    desired_sandboxes = manifest["sandboxes"]
    if name is not None and name not in desired_sandboxes:
        raise ApplyError(f"Sandbox {name} is absent from the Nix declaration.")
    profile_by_provider = _profiles_by_provider(manifest)
    _check_ownership(manifest, profile_by_provider)

    sandbox_records = inventory.sandboxes()
    chosen = (name,) if name is not None else sorted(desired_sandboxes)
    sandboxes = [
        _sandbox_plan(
            inventory, name, desired_sandboxes[name], sandbox_records.get(name)
        )
        for name in chosen
    ]
    selected = set(manifest["providers"]) if name is None else set()
    needed = set().union(*(sandbox.desired_providers for sandbox in sandboxes))
    selected.update(needed & manifest["providers"].keys())
    refresh = refresh or set()
    if refresh - selected:
        raise ApplyError(
            f"Select a managed provider in the apply scope: {', '.join(sorted(refresh - selected))}."
        )

    providers = inventory.providers()
    for external in sorted(needed - selected):
        if external not in manifest["unmanaged"]["providers"]:
            raise ApplyError(
                f"Provider {external} is missing from the Nix declaration."
            )
        if external not in providers:
            raise ApplyError(
                f"Unmanaged provider {external} does not exist in this workspace."
            )
    provider_changes = [
        change
        for provider in sorted(selected)
        if (
            change := _provider_plan(
                manifest,
                provider,
                profile_by_provider[provider],
                providers.get(provider),
                provider in refresh,
            )
        )
        is not None
    ]

    profiles = inventory.profiles()
    desired_profiles = {
        item.id: item
        for provider, item in profile_by_provider.items()
        if provider in selected
    }
    profile_changes = []
    for profile_id, profile in sorted(desired_profiles.items()):
        installed = profiles.get(profile_id)
        if installed is None:
            profile_changes.append(ProfileChange(profile, None))
        elif normal_profile(installed) != normal_profile(profile.content):
            if installed["source"] != "user":
                raise ApplyError(f"Profile {profile_id} is managed by the gateway.")
            profile_changes.append(
                ProfileChange(profile, installed["resource_version"])
            )

    changed_profiles = {
        change.profile.id for change in profile_changes if change.version is not None
    }
    affected = {
        name for name, row in providers.items() if row["type"] in changed_profiles
    }
    affected.update(c.name for c in provider_changes if c.action == "Refresh")
    for sandbox in sandboxes:
        sandbox.refresh_needed = bool(sandbox.spec["refreshCommand"]) and bool(
            sandbox.state.get("refresh_pending")
            or sandbox.home_changed
            or sandbox.pending_providers
            or sandbox.attached != sandbox.desired_providers
            or sandbox.attached & affected
        )

    deletions = (
        pruning_candidates(
            manifest,
            inventory,
            sandbox_records,
            providers,
            profiles,
            set(desired_profiles),
        )
        if name is None
        else []
    )
    return Plan(
        manifest["target"],
        profile_changes,
        provider_changes,
        sandboxes,
        deletions,
    )
