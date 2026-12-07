# Vim-style terminal selection for Herdr Desktop. Pinned upstream with the
# local behavior patches in herdr-copy-mode-patches/.
{
  lib,
  stdenvNoCC,
  fetchFromGitHub,
  nodejs,
}:
stdenvNoCC.mkDerivation (finalAttrs: {
  pname = "herdr-copy-mode";
  version = "0.1.0-unstable-2026-11-19";

  src = fetchFromGitHub {
    owner = "willfish";
    repo = "herdr-copy-mode";
    rev = "3cacfbcd6743041420ea574b20de156edfd5747b";
    hash = "sha256-00fhElKIPos3lgS2s/Izce6DQmiQxD3WdJSAHboNTVo=";
  };

  patches = [
    ./herdr-copy-mode-patches/0001-stay-after-yank.patch
    ./herdr-copy-mode-patches/0002-allow-pane-navigation.patch
    ./herdr-copy-mode-patches/0003-ux-improvements.patch
  ];

  nativeCheckInputs = [ nodejs ];
  doCheck = true;

  dontConfigure = true;
  dontBuild = true;

  checkPhase = ''
    runHook preCheck
    node --test scripts/*.test.mjs
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p $out
    cp -r mods/copy-mode $out/copy-mode
    cp LICENSE $out/copy-mode/LICENSE
    runHook postInstall
  '';

  meta = {
    description = "Vim-style keyboard copy mode for Herdr Desktop";
    homepage = "https://github.com/willfish/herdr-copy-mode";
    license = lib.licenses.mit;
    platforms = lib.platforms.all;
  };
})
