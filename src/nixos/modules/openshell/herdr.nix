{ ... }:
{
  flake.modules.homeManager.clj-openshell-herdr =
    { lib, pkgs, ... }:
    {
      home.packages = [
        (pkgs.writeShellScriptBin "openshell-herdr-connect" (
          lib.removePrefix "#!/bin/sh\n" (builtins.readFile ./_herdr-connect.sh)
        ))
      ];
    };
}
