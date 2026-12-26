{ lib, ... }:
{
  perSystem =
    { config, pkgs, ... }:
    let
      inherit (lib) mkOption types;
      cfg = config.openshell;
      providerType = types.submodule {
        options = {
          profile = mkOption { type = types.path; };
          createCommand = mkOption {
            type = types.listOf types.str;
            default = [ ];
            description = "Host command that creates this provider without exposing credentials.";
          };
          refreshCommand = mkOption {
            type = types.listOf types.str;
            default = [ ];
            description = "Host command that rotates credentials or reauthorizes this provider.";
          };
        };
      };
      sandboxType = types.submodule {
        options = {
          rootfs = mkOption { type = types.package; };
          home = mkOption { type = types.package; };
          policy = mkOption { type = types.package; };
          providers = mkOption {
            type = types.listOf types.str;
            default = [ ];
          };
          environment = mkOption {
            type = types.attrsOf types.str;
            default = { };
            description = "Non-secret environment fixed at sandbox creation.";
          };
          refreshCommand = mkOption {
            type = types.listOf types.str;
            default = [ ];
            description = "Guest command to run after provider or Home Manager changes.";
          };
          bootstrapCommand = mkOption {
            type = types.listOf types.str;
            default = [ ];
            description = "Idempotent host command, with the sandbox name appended, run after activation.";
          };
        };
      };
      targetType = types.submodule {
        options = {
          gateway = mkOption {
            type = types.nonEmptyStr;
            description = "Registered OpenShell gateway name.";
          };
          workspace = mkOption {
            type = types.nonEmptyStr;
            description = "OpenShell workspace to reconcile.";
          };
        };
      };
      retain =
        kind:
        mkOption {
          type = types.listOf types.str;
          default = [ ];
          description = "Existing ${kind} to preserve without reconciling them.";
        };
      manifest = pkgs.writeText "openshell-manifest.json" (
        builtins.toJSON {
          version = 2;
          inherit (cfg)
            target
            providers
            sandboxes
            unmanaged
            ;
        }
      );
      python = pkgs.python3.withPackages (ps: [ ps.ruamel-yaml ]);
    in
    {
      options.openshell = {
        target = mkOption {
          type = types.nullOr targetType;
          default = null;
          description = "Explicit gateway and workspace to manage. Set this for a workspace with any number of resources.";
        };
        providers = mkOption {
          type = types.attrsOf providerType;
          default = { };
        };
        sandboxes = mkOption {
          type = types.attrsOf sandboxType;
          default = { };
        };
        unmanaged = {
          sandboxes = retain "sandboxes";
          providers = retain "providers";
          profiles = retain "provider profiles";
        };
      };
      config = lib.mkIf (cfg.target != null) {
        packages.openshell-manifest = manifest;
        packages.openshell-config = pkgs.writeShellApplication {
          name = "openshell-config";
          runtimeInputs = [
            python
            pkgs.nix
            pkgs.openssh
          ];
          text = ''
            export OPENSHELL_CONFIG_MANIFEST=${manifest}
            exec ${python}/bin/python ${./cli}/main.py "$@"
          '';
        };
      };
    };
}
