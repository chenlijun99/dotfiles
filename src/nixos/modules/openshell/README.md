# OpenShell development guest

The image builder produces a flat root filesystem tar for the OpenShell VM
driver. `openshell-config` plans and applies the declared sandboxes, providers
and profiles for an OpenShell workspace.

## Declare sandboxes

Import `inputs.dotfiles.flakeModules.openshell` in a flake-parts configuration.
Any Home Manager configuration can supply the guest home.

```nix
{ inputs, self, ... }:
{
  imports = [ inputs.dotfiles.flakeModules.openshell ];

  flake.homeConfigurations.mySandbox = inputs.home-manager.lib.homeManagerConfiguration {
    pkgs = inputs.nixpkgs.legacyPackages.x86_64-linux;
    modules = [
      ({ pkgs, ... }: {
        home = {
          username = "sandbox";
          homeDirectory = "/sandbox";
          stateVersion = "26.11";
          packages = [ pkgs.hello ];
        };
      })
    ];
  };

  perSystem = { pkgs, system, lib, ... }: {
    openshell = lib.mkIf (system == "x86_64-linux") {
      target = {
        gateway = "local";
        workspace = "default";
      };
      sandboxes.dev = {
        rootfs = (inputs.dotfiles.lib.mkOpenShellImage { inherit pkgs; }).rootfs;
        home = self.homeConfigurations.mySandbox.activationPackage;
        environment.SHELL = "/bin/zsh";
        policy = inputs.dotfiles.lib.mkOpenShellPolicy {
          inherit pkgs;
          fragments = [ (inputs.dotfiles.lib.openShellPolicyDir + "/nix.yaml") ];
        };
      };
    };
  };
}
```

```sh
nix run .#openshell-config -- plan dev
nix run .#openshell-config -- apply dev
```

Apply creates a missing sandbox and updates a running sandbox. It imports or
updates native provider profiles, reconciles attachments, copies the Home
Manager closure and activates changed generations. Repeating a completed apply
performs no managed writes. A failed activation or bootstrap is retried on the
next apply. Run apply from one host for a given sandbox.

Use the gateway name from `openshell gateway list` and an existing workspace
name. Omit the sandbox name to plan or apply the entire workspace.

```sh
nix run .#openshell-config -- plan
nix run .#openshell-config -- apply
```

Workspace-wide apply also ensures declared providers that have no attachments.
It prunes undeclared sandboxes, providers and custom workspace profiles after
reconciliation succeeds. The CLI shows the deletion list and asks for
confirmation before making changes. Sandbox deletion includes its writable
disk. Named apply reconciles the selected sandbox and its dependencies without
pruning workspace resources.

List existing resources to preserve in `openshell.unmanaged`. An unmanaged
sandbox protects its attached providers. A retained provider protects its
profile. An absent unmanaged resource requires no action. A managed sandbox
can reference an unmanaged provider that already exists.

```nix
openshell.unmanaged = {
  sandboxes = [ "experiment" ];
  providers = [ "manual-api" ];
  profiles = [ "manual-profile" ];
};
```

Keep the `target` declaration even if you want an empty workspace.

The rootfs is independent of Home Manager. Home and policy updates preserve the
disk. A different rootfs or creation environment requires a new sandbox. Apply
reports that change and preserves the existing disk. Apply refuses an existing
sandbox without the base fingerprint it records at creation. Declare a new
sandbox with a different name, or save your work and remove the existing sandbox
before applying again. Apply stores successful activation receipts in the host's
XDG state directory.

For a custom home, use the image's account. Its name is `sandbox`, its home is
`/sandbox`, and its UID and GID are 1000.
[clj-openshell-guest](guest.nix) is a reference configuration based on the
[development preset](../presets/development.nix). It expects an editable dotfiles
checkout at `clj.dotfiles.repoPath` (default `/sandbox/Repositories/personal/dotfiles`).

## Declare providers

Keep provider profiles in native OpenShell YAML. Reference their files and names
in the declaration. `createCommand` runs on the host only when the provider is
missing. It must resolve credentials at runtime. Keep credentials out of Nix
values, command arguments and log output.

```nix
openshell.providers.my-api = {
  profile = ./providers/my-api.yaml;
  createCommand = [ "/path/to/provision-provider" "my-api" ];
  refreshCommand = [ "/path/to/rotate-provider" "my-api" ];
};
openshell.sandboxes.dev.providers = [ "my-api" ];
```

For OAuth, use a host-side sign-in command for creation and refresh. Apply runs
it when creating a missing provider. Approve the sign-in when prompted.
OpenShell handles token renewal after the command configures gateway refresh.
Apply reuses existing credentials. Pass `--refresh-provider my-api` to plan or
apply a rotation or reauthorization for a declared provider in scope. Profile
updates can affect every sandbox that uses the profile. Restart existing clients
after a provider change to load their new environment.

A sandbox can set `environment` for non-secret creation values and
`bootstrapCommand` for an idempotent host command. Apply appends the sandbox
name to that command. It runs after successful home activation and is recorded
only after success. It runs again when its declaration changes.

## Size the VM

OpenShell 0.1.12 uses [gateway-wide VM settings](https://github.com/ai-openshell/openshell/blob/v0.1.12/crates/openshell-driver-vm/src/driver.rs).
Import the gateway module in the **host** Home Manager configuration and point
it at native TOML. Home Manager installs it as a regular file at
`~/.config/openshell/gateway.toml`. Restart the gateway after changing the file.

```nix
imports = [ inputs.dotfiles.modules.homeManager.clj-openshell-gateway ];
clj.openshell.gateway.configFile = ./gateway.toml;
```

These values allocate 8 CPUs, 16 GiB RAM and a 40 GiB writable disk per new VM.

```toml
[openshell]
version = 2

[openshell.gateway]
compute_driver = "vm"

[openshell.drivers.vm]
allow_driver_config = true
vcpus = 8
mem_mib = 16384
overlay_disk_mib = 40960
```

The local tar requires driver configuration. Enable it only on a gateway
whose users you trust to select host paths. There is no live resize command.
To change disk size, push work and create a new VM with the new settings.

## Operate a guest

```sh
openshell sandbox exec dev --no-login-shell -- hello
openshell sandbox exec dev --tty --no-login-shell -- zsh -i
openshell sandbox stop dev
openshell sandbox start dev
openshell logs dev --tail
```

Stop and start preserve the disk. To build a standalone rootfs that supplies an
`activate-home` command, pass `homeActivationPackage` to `mkOpenShellImage`.
The declarative module transfers the home separately with a temporary compressed
Nix cache and OpenShell's native upload protocol.

## Connect Herdr

Import the connector in the host's Home Manager configuration. The guest needs
`hc` and `herdr-core`, which `clj-openshell-guest` installs.

```nix
imports = [ inputs.dotfiles.modules.homeManager.clj-openshell-herdr ];
```

After activating Home Manager and starting the sandbox, register it from the host.

```sh
hc machine add --name dev --via 'openshell-herdr-connect dev'
```

Herdr appends the remote command as the final argument to the connector. The
connector starts the core from an OpenShell exec session so that panes and
`hc exec` inherit its environment. It runs the remote command without a PTY and
keeps the core's startup output off Herdr's protocol stream.

Select the machine when you create a space in Herdr. Herdr uses `SHELL` for new
panes by default. Set `environment.SHELL = "/bin/zsh"` in the sandbox declaration
to start interactive Zsh panes that load `.zshrc`.

### Refresh the core after provider changes

After attaching a provider, rotating a credential, or reauthorizing an MCP
server, run this from the host. Open new panes to use the refreshed environment.

```sh
openshell sandbox exec dev --no-tty --no-login-shell -- hc server restart --fresh
```

## Differences from NixOS

- The guest runs as an unprivileged user without systemd. The VM driver
  sets its own environment and command. Use `exec` to open a new shell.
- The reference configuration installs Zim on first use. Include the
  GitHub policy for plugin downloads. The guest disables tmux autostart.
  Zsh's `zargs` and fzf restore shell options without resetting the group ID.
- The image supplies `nix-ld` for unpatched x86-64 Linux tools. Its loader
  and libraries live in `/lib/nix-ld` because the VM mounts a fresh `/run`.
  Add missing shared libraries to the runtime in [_mkOpenShellImage.nix](_mkOpenShellImage.nix).
- Nested namespaces and system calls are restricted. Nix builds and Codex
  run without inner sandboxing in the reference configuration. Nix can
  report process cleanup warnings.
  This configuration provides no Docker daemon or nested KVM.
- All processes share the writable Nix store, network policy and attached
  providers. Choose policy fragments on the host. A project fragment
  grants access to the entire VM. Keep the gateway socket, host home and
  credential directories out of guest mounts.
- [Base policy](policies/base.yaml) sets filesystem access. Each additional
  YAML file contributes only `network_policies`. The build rejects duplicate
  names. Public download rules use `/**` to match any executable. They still
  restrict hosts, methods and paths. Include `github.yaml` for GitHub-backed
  Nix inputs and release downloads. Attach providers separately.

## Known issues

### Ctrl+C fails to cancel an unknown command in zsh

In OpenShell 0.1.12, if you type an unknown command and press Ctrl+C
before you press Enter, the command can stay on the line.
Use Ctrl+U to clear the line.

`zsh-syntax-highlighting` checks unknown commands in a subshell. When it exits,
[OpenShell returns `EPERM`](https://github.com/ai-openshell/openshell/blob/v0.1.12/crates/openshell-sandbox/src/linux/child_seccomp.rs#L279-L282)
for the process group check `kill(-pgrp, 0)`.
[zsh 5.9.2 expects `ESRCH`](https://github.com/zsh-users/zsh/blob/zsh-5.9.2/Src/jobs.c#L543-L553)
to detect that the group is gone. The terminal keeps the old foreground
process group, so zsh does not receive SIGINT.

The [upstream job control discussion](https://github.com/ai-openshell/openshell/issues/5148#issuecomment-7637666910)
covers the same restriction on signal 0 probes.
