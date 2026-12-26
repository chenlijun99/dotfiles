{ self, ... }:
{
  flake.modules.homeManager.clj-openshell-guest =
    { pkgs, lib, ... }:
    let
      # Zim uses zargs to install plugins and caches the output of fzf --zsh.
      # Both scripts save and restore all Zsh options. Restoring PRIVILEGED=off
      # makes Zsh call setresgid even when all group IDs already match.
      # OpenShell blocks that call, so omit only this redundant assignment.
      # Revisit after https://github.com/ai-openshell/openshell/issues/4102
      # and test both a fresh Zim install and subsequent shell startups.
      filterOptions =
        snapshot:
        let
          filtered = "\${" + snapshot + "/privileged off/}";
        in
        "--replace-fail ${lib.escapeShellArg snapshot} ${lib.escapeShellArg filtered}";
      integrations = pkgs.runCommand "zsh-integrations" { } ''
        mkdir -p $out/functions
        substitute ${pkgs.zsh}/share/zsh/*/functions/zargs $out/functions/zargs \
          ${filterOptions "\${(j: :kv)options[@]}"}
        ${pkgs.fzf}/bin/fzf --zsh > $out/fzf.zsh
        substituteInPlace $out/fzf.zsh \
          ${filterOptions "\${(j: :)\${(kv)options[@]}}"}
      '';
      fzf = pkgs.writeShellScriptBin "fzf" ''
        if [[ $# == 1 && $1 == --zsh ]]; then
          exec ${pkgs.coreutils}/bin/cat ${integrations}/fzf.zsh
        fi
        exec ${pkgs.fzf}/bin/fzf "$@"
      '';
    in
    {
      imports = [ self.modules.homeManager.clj-preset-development ];
      home = {
        username = "sandbox";
        homeDirectory = "/sandbox";
        stateVersion = "26.11";
        packages = [
          pkgs.herdr-core
          pkgs.procps
          pkgs.tmux
          (lib.hiPrio fzf)
        ];
        file.".zshenv".text = ''
          export LANG=C.UTF-8
          export DISABLE_TMUX_AUTOSTART=true
          fpath=(${integrations}/functions $fpath)
          typeset -U path
          path=("$HOME/.local/bin" "$HOME/.cargo/bin" $path)
        '';
      };
      nix.settings = {
        # Despite my Nix development preset already registers nixpkgs locally,
        # Nix tries to load the global registry from channels.nixos.org.
        # OpenShell blocks that host, so disable the global registry and
        # use the our Nix development preset's # pinned entry.
        flake-registry = "";
        # Nix's network check misses OpenShell's proxied connection and treats
        # the guest as offline. By setting `substitute = true`, we explicitly
        # enable binary cache downloads from cache.nixos.org, which the
        # policy allows. Nix still prints the warning.
        substitute = true;
      };
      programs.codex.settings.sandbox_mode = lib.mkDefault "danger-full-access";
      nixpkgs.config.allowUnfree = true;
      clj = {
        impermanence.enable = false;
        dotfiles.editable = true;
        programs = {
          # The desktop module installs a GUI. Only herdr-core runs in the VM.
          herdr.enable = false;
          neovim.gui.enable = false;
          # Skip X11 clipboard helpers and the host agent popup.
          tmux.enable = false;
        };
      };
      home.file.".gitconfig".source = lib.mkForce (
        pkgs.writeText "sandbox-gitconfig" ''
          [core]
            editor = nvim
          [push]
            autoSetupRemote = true
        ''
      );
    };
}
