"""Exercise declarative updates against the OpenShell CLI boundary."""

import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import CommandRunner
from planning import make_plan, normal_profile
from reconcile import apply
from state import BASE_ANNOTATION, ApplyError, Inventory, state_path


class Gateway:
    def __init__(self, manifest):
        self.manifest = manifest
        self.sandbox = None
        self.other_sandboxes = {}
        self.other_attachments = {}
        self.fail_create = False
        self.profiles = {}
        self.providers = {}
        self.attached = set()
        self.calls = []
        self.policy = None
        self.policy_version = 1
        self.policy_status = "loaded"
        self.fail_policy_wait = False
        self.fail_activation = False
        self.fail_bootstrap = False
        self.fail_provider_operation = None
        self.fail_status = False
        self.provider_wait_output = None

    def run(self, args, *, step, capture=False):
        self.calls.append(args)
        match args:
            case ["openshell", "sandbox", "list", "-o", "json"]:
                rows = list(self.other_sandboxes.values())
                if self.sandbox is not None:
                    rows.append(self.sandbox)
                return json.dumps({"sandboxes": rows})
            case ["openshell", "sandbox", "delete", name]:
                if name == "dev":
                    self.sandbox = None
                    self.attached.clear()
                else:
                    del self.other_sandboxes[name]
                    self.other_attachments.pop(name, None)
            case ["openshell", "sandbox", "get", "dev", "-o", "json"]:
                return json.dumps(self.sandbox)
            case ["openshell", "profile", "list", "-o", "json"]:
                return json.dumps(list(self.profiles.values()))
            case ["openshell", "profile", "export", profile, "-o", "json"]:
                return json.dumps(self.profiles[profile])
            case ["openshell", "profile", "import", "-f", file]:
                profile = json.loads(Path(file).read_text())
                profile.update(resource_version=1, scope="workspace", source="user")
                self.profiles[profile["id"]] = profile
            case ["openshell", "profile", "update", profile_id, "-f", file]:
                profile = json.loads(Path(file).read_text())
                assert (
                    profile["resource_version"]
                    == self.profiles[profile_id]["resource_version"]
                )
                profile["resource_version"] += 1
                profile.update(scope="workspace", source="user")
                self.profiles[profile_id] = profile
                if self.fail_provider_operation == "profile-save":
                    raise ApplyError("saved, but readiness timed out")
            case ["openshell", "provider", "list", "-o", "json"]:
                return json.dumps({"providers": list(self.providers.values())})
            case ["openshell", "provider", "delete", name]:
                self.providers.pop(name)
            case ["openshell", "profile", "delete", name]:
                self.profiles.pop(name)
            case ["create-test-provider"]:
                self.providers["test"] = {
                    "id": "test-provider-id",
                    "name": "test",
                    "type": "custom",
                    "credential_keys": ["TOKEN"],
                }
                if self.fail_create:
                    raise ApplyError("saved provider before OAuth configuration failed")
            case ["refresh-test-provider"]:
                assert "test" in self.providers
            case ["openshell", "sandbox", "create", *rest]:
                self.sandbox = {
                    "id": "test-sandbox-id",
                    "name": rest[rest.index("--name") + 1],
                    "phase": "Ready",
                    "current_policy_version": self.policy_version,
                    "annotations": {
                        BASE_ANNOTATION: rest[rest.index("--annotation") + 1].split(
                            "=", 1
                        )[1]
                    },
                }
                self.policy = json.loads(
                    Path(rest[rest.index("--policy") + 1]).read_text()
                )
                self.attached = {
                    rest[i + 1] for i, arg in enumerate(rest) if arg == "--provider"
                }
            case ["openshell", "policy", "get", "dev", "--base", "-o", "json"]:
                return json.dumps(
                    {
                        "policy": self.policy,
                        "version": self.policy_version,
                        "active_version": self.policy_version,
                    }
                )
            case [
                "openshell",
                "policy",
                "get",
                "dev",
                "--rev",
                version,
                "--base",
                "-o",
                "json",
            ]:
                assert int(version) == self.policy_version
                return json.dumps(
                    {
                        "policy": self.policy,
                        "version": self.policy_version,
                        "active_version": self.sandbox["current_policy_version"],
                        "status": self.policy_status,
                    }
                )
            case ["openshell", "policy", "lint", _]:
                pass
            case ["openshell", "policy", "set", "dev", "--policy", path, "--wait"]:
                self.policy = json.loads(Path(path).read_text())
                self.policy_version += 1
                if self.fail_policy_wait:
                    self.policy_status = "pending"
                    raise ApplyError("policy saved, but readiness timed out")
                self.sandbox["current_policy_version"] = self.policy_version
            case ["openshell", "sandbox", "provider", "list", name, "-o", "json"]:
                attached = (
                    self.attached
                    if name == "dev"
                    else self.other_attachments.get(name, set())
                )
                return json.dumps({"providers": [{"name": item} for item in attached]})
            case [
                "openshell",
                "sandbox",
                "provider",
                "attach",
                "dev",
                name,
                "--wait",
                "-o",
                "json",
            ]:
                self.attached.add(name)
                if self.fail_provider_operation == "attach":
                    raise ApplyError(
                        "saved, but readiness timed out",
                        output=self.provider_wait_output,
                    )
            case [
                "openshell",
                "sandbox",
                "provider",
                "detach",
                "dev",
                name,
                "--wait",
                "-o",
                "json",
            ]:
                self.attached.remove(name)
                if self.fail_provider_operation == "detach":
                    raise ApplyError(
                        "saved, but readiness timed out",
                        output=self.provider_wait_output,
                    )
            case [
                "openshell",
                "sandbox",
                "provider",
                "status",
                "dev",
                _,
                "--wait",
                "-o",
                "json",
            ]:
                if self.fail_status:
                    raise ApplyError(
                        "saved, but readiness timed out",
                        output=self.provider_wait_output,
                    )
                return "{}"
            case ["nix", "copy", "--to", _, _]:
                pass
            case ["openshell", "sandbox", "upload", "--no-git-ignore", "dev", _, _]:
                pass
            case [
                "openshell",
                "sandbox",
                "exec",
                "dev",
                "--no-tty",
                "--no-login-shell",
                "--",
                *remote,
            ]:
                if remote == ["refresh-client"] and self.fail_refresh:
                    raise ApplyError("refresh failed")
                if remote[:2] == ["mktemp", "-d"]:
                    return "/sandbox/.clj-openshell-home.TEST"
                if remote[-1].endswith("/activate") and self.fail_activation:
                    raise ApplyError("activation failed")
            case ["bootstrap-test", "dev"]:
                if self.fail_bootstrap:
                    raise ApplyError("bootstrap failed")
            case _:
                raise AssertionError(args)
        return ""


class ApplyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, {"XDG_STATE_HOME": str(self.root / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.policy = self.root / "policy.json"
        self.policy.write_text(
            json.dumps(
                {
                    "version": 1,
                    "filesystem_policy": {"read_only": ["/"]},
                    "network_policies": {},
                }
            )
        )
        self.profile = self.root / "profile.json"
        self.profile.write_text(
            json.dumps(
                {
                    "id": "custom",
                    "credentials": [
                        {"name": "token", "env_vars": ["TOKEN"], "required": True}
                    ],
                    "endpoints": [{"host": "example.test", "port": 443}],
                    "binaries": ["/**"],
                }
            )
        )
        self.spec = {
            "rootfs": "/nix/store/base.tar",
            "home": "/nix/store/home-one",
            "policy": str(self.policy),
            "environment": {},
            "providers": ["test"],
            "refreshCommand": [],
            "bootstrapCommand": ["bootstrap-test"],
        }
        self.manifest = {
            "version": 2,
            "target": {"gateway": "local", "workspace": "tests"},
            "unmanaged": {"sandboxes": [], "providers": [], "profiles": []},
            "sandboxes": {"dev": self.spec},
            "providers": {
                "test": {
                    "profile": str(self.profile),
                    "createCommand": ["create-test-provider"],
                    "refreshCommand": ["refresh-test-provider"],
                }
            },
        }
        self.gateway = Gateway(self.manifest)

    def apply(self, name="dev", **kwargs):
        apply(self.manifest, name, command=self.gateway.run, **kwargs)

    def plan(self, name=None, refresh=None):
        return make_plan(self.manifest, Inventory(self.gateway.run), name, refresh)

    def writes(self):
        return [
            args
            for args in self.gateway.calls
            if args[:3]
            in (
                ["openshell", "profile", "update"],
                ["openshell", "profile", "import"],
                ["openshell", "sandbox", "create"],
                ["openshell", "sandbox", "exec"],
                ["openshell", "policy", "set"],
                ["openshell", "sandbox", "delete"],
                ["openshell", "provider", "delete"],
                ["openshell", "profile", "delete"],
            )
            or args[0]
            in (
                "nix",
                "create-test-provider",
                "refresh-test-provider",
                "bootstrap-test",
            )
            or args[:4]
            in (
                ["openshell", "sandbox", "provider", "attach"],
                ["openshell", "sandbox", "provider", "detach"],
            )
        ]

    def test_create_then_repeated_apply_performs_no_writes(self):
        self.apply()
        self.assertEqual(self.gateway.attached, {"test"})
        self.assertIn(BASE_ANNOTATION, self.gateway.sandbox["annotations"])
        receipt = state_path("test-sandbox-id.json")
        modified = receipt.stat().st_mtime_ns
        self.gateway.calls.clear()
        self.apply()
        self.assertEqual(self.writes(), [])
        self.assertEqual(receipt.stat().st_mtime_ns, modified)
        self.assertFalse(
            any(
                args[:4] == ["openshell", "sandbox", "provider", "status"]
                for args in self.gateway.calls
            )
        )

    def test_guest_refresh_after_activation_and_provider_changes(self):
        self.spec["refreshCommand"] = ["refresh-client"]
        self.gateway.fail_refresh = False
        self.apply()
        self.assertEqual(self.gateway.calls[-1][-1], "refresh-client")
        self.gateway.calls.clear()
        self.apply()
        self.assertFalse(any(call[-1] == "refresh-client" for call in self.gateway.calls))
        self.spec["home"] = "/nix/store/home-two"
        self.apply()
        self.assertEqual(self.gateway.calls[-1][-1], "refresh-client")
        self.gateway.calls.clear()
        self.gateway.fail_refresh = True
        with self.assertRaisesRegex(ApplyError, "refresh failed"):
            self.apply(refresh={"test"})
        self.assertIn("Run refresh command in dev", self.plan().describe())
        self.gateway.fail_refresh = False
        self.gateway.calls.clear()
        self.apply()
        self.assertEqual(self.gateway.calls[-1][-1], "refresh-client")
        self.assertNotIn(["refresh-test-provider"], self.gateway.calls)
        self.assertIn("No changes.", self.plan().describe())

    def test_home_update_copies_and_activates_without_recreating_vm(self):
        self.apply()
        self.gateway.calls.clear()
        self.spec["home"] = "/nix/store/home-two"
        self.apply()
        self.assertTrue(
            any(
                args[-1] == "/nix/store/home-two/activate"
                for args in self.gateway.calls
            )
        )
        self.assertFalse(
            any(
                args[:3] == ["openshell", "sandbox", "create"]
                for args in self.gateway.calls
            )
        )

    def test_policy_and_profile_changes_update_live_resources(self):
        self.apply()
        self.gateway.calls.clear()
        profile = json.loads(self.profile.read_text())
        profile["endpoints"] = [{"host": "changed.test", "port": 443}]
        self.profile.write_text(json.dumps(profile))
        policy = json.loads(self.policy.read_text())
        policy["network_policies"] = {"new-rule": {}}
        self.policy.write_text(json.dumps(policy))
        self.apply()
        self.assertEqual(self.gateway.profiles["custom"]["resource_version"], 2)
        self.assertEqual(self.gateway.policy["network_policies"], {"new-rule": {}})

    def test_server_filesystem_expansion_is_a_noop(self):
        self.apply()
        self.gateway.policy["filesystem_policy"]["read_only"] += [
            "/usr",
            "/lib",
            "/etc",
            "/var/log",
            "/proc",
            "/dev/urandom",
        ]
        self.gateway.calls.clear()
        self.apply()
        self.assertEqual(self.writes(), [])

    def test_saved_policy_is_checked_until_the_guest_loads_it(self):
        self.apply()
        policy = json.loads(self.policy.read_text())
        policy["network_policies"] = {"new-rule": {}}
        self.policy.write_text(json.dumps(policy))
        self.gateway.fail_policy_wait = True
        with self.assertRaisesRegex(ApplyError, "policy saved"):
            self.apply()
        self.gateway.fail_policy_wait = False
        self.gateway.calls.clear()
        with self.assertRaisesRegex(ApplyError, "policy revision 2 is pending"):
            self.apply()
        self.assertEqual(self.writes(), [])
        self.assertIn(
            ["openshell", "policy", "get", "dev", "--rev", "2", "--base", "-o", "json"],
            self.gateway.calls,
        )
        self.gateway.policy_status = "loaded"
        self.gateway.sandbox["current_policy_version"] = self.gateway.policy_version
        self.gateway.calls.clear()
        self.apply()
        self.assertEqual(self.writes(), [])

    def test_profile_defaults_do_not_hide_required_false(self):
        expected = normal_profile({"credentials": [{"required": False}]})
        actual = normal_profile({"credentials": [{"required": True}]})
        self.assertNotEqual(expected, actual)

    def test_omitted_required_defaults_to_false(self):
        omitted = normal_profile({"credentials": [{"name": "key"}]})
        optional = normal_profile({"credentials": [{"name": "key", "required": False}]})
        required = normal_profile({"credentials": [{"name": "key", "required": True}]})
        self.assertEqual(omitted, optional)
        self.assertNotEqual(omitted, required)

    def test_wrong_provider_type_requires_an_explicit_fix(self):
        self.gateway.providers["test"] = {
            "name": "test",
            "type": "other",
            "credential_keys": ["TOKEN"],
        }
        with self.assertRaisesRegex(ApplyError, "expected custom"):
            self.apply()
        self.assertIsNone(self.gateway.sandbox)

    def test_missing_provider_key_requires_explicit_rotation(self):
        self.gateway.providers["test"] = {
            "name": "test",
            "type": "custom",
        }
        with self.assertRaisesRegex(ApplyError, "missing declared credentials"):
            self.apply()
        self.assertNotIn(["create-test-provider"], self.gateway.calls)

    def test_required_credential_accepts_any_declared_env_alias(self):
        profile = json.loads(self.profile.read_text())
        profile["credentials"][0]["env_vars"] = ["TOKEN", "OTHER_TOKEN"]
        self.profile.write_text(json.dumps(profile))
        self.gateway.providers["test"] = {
            "name": "test",
            "type": "custom",
            "credential_keys": ["OTHER_TOKEN"],
        }
        self.apply()
        self.assertEqual(self.gateway.attached, {"test"})
        self.assertNotIn(["create-test-provider"], self.gateway.calls)

    def test_base_changes_stop_before_any_write(self):
        for key, value in (
            ("rootfs", "/nix/store/new-base.tar"),
            ("environment", {"EXAMPLE": "changed"}),
        ):
            with self.subTest(key=key):
                self.apply()
                original = copy.deepcopy(self.spec[key])
                self.spec[key] = value
                self.gateway.calls.clear()
                with self.assertRaisesRegex(ApplyError, "requires a new base"):
                    self.apply()
                self.assertEqual(self.writes(), [])
                self.spec[key] = original

    def test_provider_removal_detaches_without_deleting_shared_provider(self):
        self.apply()
        self.spec["providers"] = []
        self.apply()
        self.assertEqual(self.gateway.attached, set())
        self.assertIn("test", self.gateway.providers)

    def test_saved_provider_changes_wait_again_until_ready(self):
        for operation in ("attach", "detach", "profile", "profile-save"):
            with self.subTest(operation=operation):
                self.spec["providers"] = ["test"]
                self.apply()
                if operation == "attach":
                    self.gateway.attached.clear()
                elif operation == "detach":
                    self.spec["providers"] = []
                else:
                    profile = json.loads(self.profile.read_text())
                    profile["endpoints"][0]["host"] = f"{operation}.test"
                    self.profile.write_text(json.dumps(profile))
                self.gateway.fail_provider_operation = operation
                self.gateway.fail_status = operation == "profile"
                with self.assertRaisesRegex(ApplyError, "readiness timed out"):
                    self.apply()
                receipt = state_path("test-sandbox-id.json")
                self.assertEqual(
                    json.loads(receipt.read_text())["pending_providers"], ["test"]
                )

                self.gateway.fail_provider_operation = None
                self.gateway.fail_status = True
                self.gateway.calls.clear()
                with self.assertRaisesRegex(ApplyError, "readiness timed out"):
                    self.apply()
                self.assertEqual(self.writes(), [])
                self.assertEqual(
                    json.loads(receipt.read_text())["pending_providers"], ["test"]
                )

                self.gateway.fail_status = False
                self.gateway.calls.clear()
                self.apply()
                self.assertIn(
                    [
                        "openshell",
                        "sandbox",
                        "provider",
                        "status",
                        "dev",
                        "test",
                        "--wait",
                        "-o",
                        "json",
                    ],
                    self.gateway.calls,
                )
                self.assertNotIn("pending_providers", json.loads(receipt.read_text()))
                self.gateway.calls.clear()
                modified = receipt.stat().st_mtime_ns
                self.apply()
                self.assertEqual(self.writes(), [])
                self.assertFalse(
                    any(
                        args[:4] == ["openshell", "sandbox", "provider", "status"]
                        for args in self.gateway.calls
                    )
                )
                self.assertEqual(receipt.stat().st_mtime_ns, modified)

    def test_expired_attached_provider_explains_sandbox_readiness_failure(self):
        self.apply()
        self.gateway.attached = {"aws"}
        self.spec["providers"].append("aws")
        self.manifest["unmanaged"]["providers"].append("aws")
        for name in ("aws", "unattached"):
            self.gateway.providers[name] = {
                "id": f"{name}-id",
                "name": name,
                "type": "custom",
                "credential_expires_at_ms": {"TOKEN": 1_000},
            }
        self.gateway.providers["test"]["credential_expires_at_ms"] = {"TOKEN": 3_000}
        self.gateway.fail_provider_operation = "attach"
        self.gateway.provider_wait_output = json.dumps(
            {
                "targets": [
                    {
                        "state": "withheld",
                        "reason": "credential_expired",
                        "receipt": {"persisted_time": "2026-01-01T00:00:00Z"},
                    }
                ],
            }
        )

        with patch("reconcile.time_ns", return_value=2_000_000_000):
            with self.assertRaisesRegex(
                ApplyError, "saved the provider change for test"
            ) as failed:
                self.apply("dev")
            self.assertIn("expired credentials from aws.", str(failed.exception))
            receipt = state_path("test-sandbox-id.json")
            self.assertEqual(
                json.loads(receipt.read_text())["pending_providers"], ["test"]
            )

            self.gateway.fail_provider_operation = None
            self.gateway.fail_status = True
            self.gateway.calls.clear()
            with self.assertRaisesRegex(ApplyError, "expired credentials from aws"):
                self.apply("dev")
            self.assertEqual(self.writes(), [])

        self.gateway.fail_status = False
        self.apply("dev")
        self.assertNotIn("pending_providers", json.loads(receipt.read_text()))

    def test_incomplete_provider_creation_resumes_before_sandbox_creation(self):
        self.gateway.fail_create = True
        with self.assertRaisesRegex(ApplyError, "OAuth configuration failed"):
            self.apply()
        self.assertIsNone(self.gateway.sandbox)
        self.assertIn("test", self.gateway.providers)
        self.gateway.calls.clear()
        self.apply()
        self.assertIn(["refresh-test-provider"], self.gateway.calls)
        self.assertNotIn(["create-test-provider"], self.gateway.calls)
        self.assertEqual(self.gateway.attached, {"test"})

    def test_activation_failure_is_retried_and_keeps_disk(self):
        self.gateway.fail_activation = True
        with self.assertRaisesRegex(ApplyError, "activation failed"):
            self.apply()
        receipt = state_path("test-sandbox-id.json")
        self.assertFalse(receipt.exists())
        self.assertIn(BASE_ANNOTATION, self.gateway.sandbox["annotations"])
        self.gateway.fail_activation = False
        self.gateway.calls.clear()
        self.apply()
        self.assertEqual(json.loads(receipt.read_text())["home"], self.spec["home"])
        self.assertFalse(
            any(
                args[:3] == ["openshell", "sandbox", "create"]
                for args in self.gateway.calls
            )
        )

    def test_bootstrap_failure_retries_without_reactivating_home(self):
        self.gateway.fail_bootstrap = True
        with self.assertRaisesRegex(ApplyError, "bootstrap failed"):
            self.apply()
        self.gateway.fail_bootstrap = False
        self.gateway.calls.clear()
        self.apply()
        self.assertIn(["bootstrap-test", "dev"], self.gateway.calls)
        self.assertFalse(
            any(
                args[-1] == f"{self.spec['home']}/activate"
                for args in self.gateway.calls
            )
        )
        self.assertFalse(
            any(args[:2] == ["nix", "copy"] for args in self.gateway.calls)
        )
        self.assertFalse(
            any(
                args[:3] == ["openshell", "sandbox", "upload"]
                for args in self.gateway.calls
            )
        )

    def test_existing_unknown_base_stops_even_with_a_legacy_host_receipt(self):
        self.apply()
        annotations = self.gateway.sandbox["annotations"]
        receipt = state_path("test-sandbox-id.json")
        state = json.loads(receipt.read_text())
        state["base"] = annotations.pop(BASE_ANNOTATION)
        previous = json.dumps(state)
        receipt.write_text(previous)
        self.gateway.calls.clear()
        with self.assertRaisesRegex(ApplyError, "no recorded base fingerprint"):
            self.apply()
        self.assertEqual(
            self.gateway.calls,
            [["openshell", "sandbox", "list", "-o", "json"]],
        )
        self.assertEqual(receipt.read_text(), previous)

    def add_orphans(self):
        self.gateway.other_sandboxes["old-vm"] = {"name": "old-vm", "id": "old-id"}
        self.gateway.other_attachments["old-vm"] = {"old-provider"}
        self.gateway.providers["old-provider"] = {
            "name": "old-provider",
            "id": "old-provider-id",
            "type": "old-profile",
            "credential_keys": [],
        }
        self.gateway.profiles["old-profile"] = {
            "id": "old-profile",
            "scope": "workspace",
            "source": "user",
            "resource_version": 1,
        }

    def test_plan_previews_callbacks_and_pruning_without_changes(self):
        self.add_orphans()
        plan = self.plan()
        self.assertIn(
            "Create provider test using its configured command", plan.describe()
        )
        self.assertIn("Delete sandbox old-vm and its writable disk", plan.describe())
        self.assertEqual(self.writes(), [])
        self.assertFalse(state_path("apply.lock").exists())
        self.assertIn("old-provider", self.gateway.providers)

    def test_named_apply_skips_pruning_and_unrelated_providers(self):
        self.add_orphans()
        self.manifest["providers"]["spare"] = {
            "profile": str(self.profile),
            "createCommand": ["create-spare-provider"],
        }
        self.assertEqual(self.plan("dev").deletions, [])
        self.apply()
        self.assertIn("old-vm", self.gateway.other_sandboxes)
        self.assertNotIn(["create-spare-provider"], self.gateway.calls)

    def test_full_apply_confirms_and_prunes_in_dependency_order(self):
        self.add_orphans()
        confirmed = []
        self.apply(None, confirm=lambda plan: confirmed.extend(plan.deletions) or True)
        self.assertEqual(
            [item.name for item in confirmed], ["old-vm", "old-provider", "old-profile"]
        )
        self.assertEqual(
            [
                args[1:]
                for args in self.gateway.calls
                if args[:1] == ["openshell"] and args[2:3] == ["delete"]
            ],
            [
                ["sandbox", "delete", "old-vm"],
                ["provider", "delete", "old-provider"],
                ["profile", "delete", "old-profile"],
            ],
        )
        self.assertIn("test", self.gateway.providers)
        self.assertIn("custom", self.gateway.profiles)
        self.assertIsNotNone(self.gateway.sandbox)

    def test_declined_prune_cancels_reconciliation_before_writes(self):
        self.add_orphans()
        with self.assertRaisesRegex(ApplyError, "cancelled"):
            self.apply(None, confirm=lambda plan: False)
        self.assertEqual(self.writes(), [])

    def test_failed_reconciliation_does_not_prune(self):
        self.add_orphans()
        self.gateway.fail_activation = True
        with self.assertRaisesRegex(ApplyError, "activation failed"):
            self.apply(None, confirm=lambda plan: True)
        self.assertIn("old-vm", self.gateway.other_sandboxes)
        self.assertIn("old-provider", self.gateway.providers)
        self.assertIn("old-profile", self.gateway.profiles)

    def test_unmanaged_sandbox_preserves_its_provider_and_profile(self):
        self.add_orphans()
        self.manifest["unmanaged"]["sandboxes"].append("old-vm")
        self.assertEqual(self.plan().deletions, [])

    def test_unmanaged_provider_can_be_attached_without_updating_it(self):
        self.add_orphans()
        self.manifest["unmanaged"]["providers"].append("old-provider")
        self.spec["providers"] = ["old-provider"]
        self.apply()
        self.assertEqual(self.gateway.attached, {"old-provider"})
        self.assertNotIn(["create-test-provider"], self.gateway.calls)

    def test_plan_rejects_conflicting_ownership(self):
        self.manifest["unmanaged"]["providers"].append("test")
        with self.assertRaisesRegex(ApplyError, "both managed and unmanaged"):
            self.plan()
        self.assertEqual(self.writes(), [])

    def test_prune_preserves_resources_added_or_replaced_after_confirmation(self):
        self.add_orphans()

        def change_after_plan(plan):
            self.gateway.other_sandboxes["old-vm"]["id"] = "replacement-id"
            self.gateway.other_sandboxes["new-vm"] = {"name": "new-vm", "id": "new-id"}
            return True

        self.apply(None, confirm=change_after_plan)
        self.assertEqual(set(self.gateway.other_sandboxes), {"new-vm", "old-vm"})
        self.assertIn("old-provider", self.gateway.providers)
        self.assertIn("old-profile", self.gateway.profiles)

    def test_workspace_without_sandboxes_still_provisions_declared_providers(self):
        self.add_orphans()
        self.manifest["sandboxes"].clear()
        self.apply(None, confirm=lambda plan: True)
        self.assertIsNone(self.gateway.sandbox)
        self.assertEqual(set(self.gateway.providers), {"test"})
        self.assertEqual(set(self.gateway.profiles), {"custom"})

    def test_targeted_provider_refresh_waits_for_attached_sandbox(self):
        self.apply()
        self.gateway.calls.clear()
        self.assertIn("Refresh provider test", self.plan("dev", {"test"}).describe())
        self.assertEqual(self.writes(), [])
        self.apply(refresh={"test"})
        self.assertIn(["refresh-test-provider"], self.gateway.calls)
        self.assertIn(
            [
                "openshell",
                "sandbox",
                "provider",
                "status",
                "dev",
                "test",
                "--wait",
                "-o",
                "json",
            ],
            self.gateway.calls,
        )

    def test_command_runner_pins_target_even_for_callbacks(self):
        with patch.dict(
            os.environ,
            {
                "OPENSHELL_GATEWAY": "other",
                "OPENSHELL_WORKSPACE": "other",
                "OPENSHELL_GATEWAY_ENDPOINT": "https://example.invalid",
                "OPENSHELL_GATEWAY_INSECURE": "true",
            },
        ):
            runner = CommandRunner(self.manifest["target"])
        with patch("main.subprocess.run") as run:
            runner(["create-test-provider"], step="Creating provider")
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["OPENSHELL_GATEWAY"], "local")
        self.assertEqual(env["OPENSHELL_WORKSPACE"], "tests")
        self.assertNotIn("OPENSHELL_GATEWAY_ENDPOINT", env)
        self.assertNotIn("OPENSHELL_GATEWAY_INSECURE", env)

    def test_command_runner_retains_captured_output_on_failure(self):
        runner = CommandRunner(self.manifest["target"])
        args = [
            "openshell",
            "sandbox",
            "provider",
            "status",
            "dev",
            "test",
            "--wait",
            "-o",
            "json",
        ]
        failure = subprocess.CalledProcessError(1, args, output='{"targets":[]}')
        with (
            patch("main.subprocess.run", side_effect=failure),
            self.assertRaises(ApplyError) as failed,
        ):
            runner(args, step="Waiting for provider", capture=True)
        self.assertEqual(failed.exception.output, '{"targets":[]}')


if __name__ == "__main__":
    unittest.main()
