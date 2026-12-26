{ ... }:
{
  flake.flakeModules.openshell = ./_module.nix;
  flake.lib = {
    mkOpenShellImage = import ./_mkOpenShellImage.nix;
    mkOpenShellPolicy = import ./_mkOpenShellPolicy.nix;
    openShellPolicyDir = ./policies;
  };
}
