# Herdr Desktop 0.1.20 is newer than the pinned nixpkgs. Override only the
# desktop package so the rest of the system stays on the normal nixpkgs pin.
{
  lib,
  pkgs,
}:
pkgs.herdr-desktop.overrideAttrs (old: rec {
  version = "0.1.20";

  src = pkgs.fetchFromGitHub {
    owner = "herdrdev";
    repo = "herdr-app";
    tag = "v${version}";
    fetchSubmodules = true;
    hash = "sha256-8W9n2DqsIWNDKSKEl9UyW1g81nLw/O4UgGqODqffLk0=";
  };

  cargoHash = "sha256-ppyJ74xOUZKgyooWfIycTFKfdXcWMFebrvklCYjLw3I=";

  doCheck = false;

  # 0.1.20 no longer needs the test-only path substitutions from the older
  # package. Keep the production patches from the nixpkgs master package.
  postPatch =
    lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
      substituteInPlace vendor/ghostty/src/build/GhosttyLibVt.zig \
        --replace-fail 'lib.bundle_compiler_rt = true;' 'lib.bundle_compiler_rt = false;' \
        --replace-fail 'lib.bundle_ubsan_rt = true;' 'lib.bundle_ubsan_rt = false;'

      substituteInPlace src/links.rs \
        --replace-fail '"xdg-open"' '"${lib.getExe' pkgs.xdg-utils "xdg-open"}"'
      substituteInPlace vendor/gpui-pre-linux/src/linux/platform.rs \
        --replace-fail 'new_std_command("xdg-open")' 'new_std_command("${lib.getExe' pkgs.xdg-utils "xdg-open"}")'
    ''
    + lib.optionalString pkgs.stdenv.hostPlatform.isDarwin ''
      substituteInPlace vendor/ghostty/pkg/apple-sdk/native_link.zig \
        --replace-fail '"/usr/bin/xcrun"' '"xcrun"'
      substituteInPlace vendor/ghostty/src/build/GhosttyLibVt.zig \
        --replace-fail '"/bin/ln"' '"ln"'
      substituteInPlace vendor/ghostty/src/build/LibtoolStep.zig \
        --replace-fail '/bin/cp ' 'cp ' \
        --replace-fail '/usr/bin/ranlib ' 'ranlib '
    ''
    + ''
      substituteInPlace src/core_bin.rs \
        --replace-fail 'PathBuf::from("/run/current-system/sw/bin"),' \
          'PathBuf::from("/run/current-system/sw/bin"), PathBuf::from("${pkgs.herdr-core}/bin"),'

      substituteInPlace defaults/frame/settings/main.js \
        --replace-fail '"A build from source: it updates with git, not here."' \
          '"Managed by nix: update it there."'
    '';
})
