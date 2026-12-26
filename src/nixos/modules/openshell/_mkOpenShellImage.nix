{
  pkgs,
  homeActivationPackage ? null,
  name ? "clj-dev",
}:
let
  # The VM extracts a filesystem without running a NixOS account activation.
  # Give libc and Home Manager a passwd/group entry for the OpenShell user.
  account = pkgs.dockerTools.fakeNss.override {
    extraPasswdLines = [ "sandbox:x:1000:1000:OpenShell:/sandbox:/bin/zsh" ];
    extraGroupLines = [ "sandbox:x:1000:" ];
  };

  # This mostly mirrors NixOS's programs.nix-ld module.
  # https://github.com/NixOS/nixpkgs/blob/master/nixos/modules/programs/nix-ld.nix
  #
  # Nix-built binaries usually name their ELF interpreter in /nix/store.
  # Prebuilt tools such as mise's rustc expect /lib64/ld-linux-x86-64.so.2.
  # In extraCommands below, we install nix-ld at that conventional path.
  # When Linux starts rustc, nix-ld passes control to glibc's dynamic linker
  # (ld.so) and adds the runtime directory to its library search path.
  #
  # NixOS puts this directory under /run/current-system. OpenShell mounts
  # a fresh tmpfs on /run and ignores OCI environment variables when loading
  # the flat root filesystem. Compile /lib/nix-ld into nix-ld as the default
  # so this also works for commands that skip shell initialization.
  nixLd = pkgs.nix-ld.overrideAttrs {
    postPatch = "substituteInPlace src/main.rs --replace-fail /run/current-system/sw/share/nix-ld/lib /lib/nix-ld";
  };

  # getLib selects each package's library output. buildEnv merges their lib
  # directories into a tree of symlinks, and postBuild adds glibc's ld.so.
  # The image exposes that tree at /lib/nix-ld. If a tool needs another
  # shared library, add its package to this buildEnv's paths list.
  runtime = pkgs.buildEnv {
    name = "nix-ld-libraries";
    pathsToLink = [ "/lib" ];
    paths = map pkgs.lib.getLib (
      with pkgs;
      [
        stdenv.cc.cc
        zlib
        openssl
      ]
    );
    postBuild = ''
      ln -s ${pkgs.stdenv.cc.bintools.dynamicLinker} $out/lib/ld.so
    '';
  };
  activate = pkgs.writeShellScriptBin "activate-home" ''
    export USER=sandbox
    exec ${homeActivationPackage}/activate
  '';
  image = pkgs.dockerTools.buildLayeredImage {
    inherit name;
    compressor = "none";
    includeNixDB = true;
    contents =
      with pkgs;
      [
        zsh
        bashInteractive
        coreutils
        findutils
        gnugrep
        gnused
        gnutar
        gzip
        nix
        dockerTools.usrBinEnv
        dockerTools.caCertificates
      ]
      ++ pkgs.lib.optional (homeActivationPackage != null) activate;
    # ldpath gives the absolute interpreter path for this architecture.
    # The leading dot makes the link destination relative to the image root.
    extraCommands = ''
      mkdir -p etc/nix nix/store usr/local sandbox tmp
      mkdir -p lib lib64
      ln -s ${nixLd}/libexec/nix-ld ".$(cat ${nixLd}/nix-support/ldpath)"
      ln -s ${runtime}/lib lib/nix-ld
      cp -L ${account}/etc/* etc/
      chmod u+w etc/{passwd,group}
      echo 'experimental-features = nix-command flakes' > etc/nix/nix.conf
      # OpenShell provides isolation and blocks Nix's nested namespaces and seccomp.
      echo 'sandbox = false' >> etc/nix/nix.conf
      echo 'filter-syscalls = false' >> etc/nix/nix.conf
      # VM exec ignores OCI Env and non-login commands skip shell startup.
      # /usr/local/bin is on the driver's PATH even for those commands.
      ln -s /sandbox/.nix-profile/bin usr/local/bin
    '';
    fakeRootCommands = ''
      chmod 1777 tmp
      chown -R 1000:1000 nix sandbox
    '';
    config = {
      User = "1000:1000";
      WorkingDir = "/sandbox";
      Env = [
        "HOME=/sandbox"
        "PATH=/usr/local/bin:/bin:/usr/bin"
      ];
      Cmd = [ "/bin/zsh" ];
    };
  };
in
{
  # dockerTools emits a layered Docker archive. The VM takes a flat tar.
  rootfs = pkgs.runCommand "${name}-rootfs.tar" { } ''
    set -o pipefail
    # Remove duplicate root-owned directory entries from lower Nix layers.
    ${pkgs.crane}/bin/crane export - - < ${image} | \
      tar --delete --absolute-names --no-recursion /nix /nix/store > "$out"
  '';
}
