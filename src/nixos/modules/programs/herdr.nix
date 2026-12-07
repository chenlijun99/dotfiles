{ ... }: {
  flake.modules.nixos.clj-herdr =
    {
      config,
      lib,
      ...
    }:
    {
      options.clj.programs.herdr.enable = lib.mkEnableOption "Herdr desktop app" // {
        default = true;
      };

      config = lib.mkIf config.clj.programs.herdr.enable {
        # Herdr renders through wgpu. NixOS supplies the Vulkan userspace, but
        # hardware.graphics also enables the driver and graphics integration.
        hardware.graphics.enable = lib.mkDefault true;
      };
    };

  flake.modules.homeManager.clj-herdr =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      herdrDesktop = pkgs.callPackage ../../packages/herdr-desktop.nix { };
      copyMode = pkgs.callPackage ../../packages/herdr-copy-mode.nix { };
    in
    {
      options.clj.programs.herdr.enable = lib.mkEnableOption "Herdr desktop app" // {
        default = true;
      };

      config = lib.mkIf config.clj.programs.herdr.enable {
        home.packages = [
          herdrDesktop
          pkgs.herdr-core
        ];

        # These files are live preferences. In editable dotfiles mode,
        # linkDotfile points at the checkout, so Herdr can persist changes made
        # through its GUI without writing into the Nix store.
        xdg.configFile = {
          "herdr-app/settings.json".source = config.lib.clj.linkDotfile "src/config/herdr-app/settings.json";
          "herdr-app/keys.json".source = config.lib.clj.linkDotfile "src/config/herdr-app/keys.json";
          "herdr-app/layouts/personal.json".source =
            config.lib.clj.linkDotfile "src/config/herdr-app/layouts/personal.json";
          "herdr-app/mods/copy-mode".source = "${copyMode}/copy-mode";
          "herdr-app/mods/copy-mode-search".source =
            config.lib.clj.linkDotfile "src/config/herdr-app/mods/copy-mode-search";
          "herdr-app/mods/focus-history".source =
            config.lib.clj.linkDotfile "src/config/herdr-app/mods/focus-history";
          "herdr-app/mods/session-views".source =
            config.lib.clj.linkDotfile "src/config/herdr-app/mods/session-views";
          "herdr-app/mods/tabs-nopanel".source =
            config.lib.clj.linkDotfile "src/config/herdr-app/mods/tabs-nopanel";
          # Codesmith28/gruvbox-herdr-app's gruvbox-medium theme, pinned by commit.
          "herdr-app/themes/gruvbox-medium.json".source =
            pkgs.runCommand "gruvbox-medium-herdr.json"
              {
                nativeBuildInputs = [ pkgs.jq ];
              }
              ''
                jq '.selection = "#458588" | .colors.selection = "#458588"' \
                  ${
                    pkgs.fetchurl {
                      url = "https://raw.githubusercontent.com/Codesmith28/gruvbox-herdr-app/669fd32be784e0fa0997d39a3c2045b9dc703f55/themes/gruvbox-medium.json";
                      hash = "sha256-YNR2MoToOoCXCabulWDlCYGuafP0HhmOilGbkPYET5c=";
                    }
                  } > $out
              '';
        };

        # Keep app bookkeeping and the core session document across an
        # impermanent home. Config files above remain Home Manager links.
        home.persistence.${config.clj.impermanence.persistDir} = {
          directories = [
            {
              directory = ".config/herdr-app/data";
              mode = "0700";
            }
            {
              directory = ".config/herdr-app/layouts/.state";
              mode = "0700";
            }
            {
              directory = ".local/state/herdr-core";
              mode = "0700";
            }
          ];
          files = [
            ".config/herdr-app/installed.json"
            ".config/herdr-app/seen.json"
            ".config/herdr-app/shared.json"
            ".config/herdr-app/view.json"
            ".config/herdr-app/window.json"
            ".config/herdr-app/windows.json"
          ];
        };
      };
    };
}
