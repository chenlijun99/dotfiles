{ ... }:
{
  flake.modules.homeManager.clj-openshell-gateway =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      source = config.clj.openshell.gateway.configFile;
      installConfig = pkgs.writeShellScript "install-openshell-gateway-config" ''
        set -eu
        target=$1
        ${pkgs.coreutils}/bin/mkdir -p -m 0700 -- "''${target%/*}"
        staged=$(${pkgs.coreutils}/bin/mktemp -- "$target.XXXXXX")
        trap '${pkgs.coreutils}/bin/rm -f -- "$staged"' EXIT
        ${pkgs.coreutils}/bin/install -m 0600 -- ${lib.escapeShellArg "${source}"} "$staged"
        ${pkgs.coreutils}/bin/mv -fT -- "$staged" "$target"
      '';
    in
    {
      options.clj.openshell.gateway.configFile = lib.mkOption {
        type = lib.types.nullOr lib.types.path;
        default = null;
        description = "Native OpenShell gateway TOML file to install on the host.";
      };

      config = lib.mkIf (source != null) {
        # OpenShell rejects a symlinked gateway.toml.
        home.activation.installOpenShellGatewayConfig = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          run ${installConfig} ${lib.escapeShellArg "${config.xdg.configHome}/openshell/gateway.toml"}
        '';
      };
    };
}
