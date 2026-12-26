{ pkgs, fragments }:
let
  python = pkgs.python3.withPackages (ps: [ ps.ruamel-yaml ]);
in
pkgs.runCommand "openshell-policy.yaml" { } ''
  ${python}/bin/python - ${
    pkgs.lib.escapeShellArgs (map (path: "${path}") ([ ./policies/base.yaml ] ++ fragments))
  } > "$out" <<'PY'
  import sys
  from pathlib import Path
  from ruamel.yaml import YAML

  yaml = YAML(typ="safe")
  policy = yaml.load(Path(sys.argv[1]))
  rules = policy["network_policies"] = {}
  for path in map(Path, sys.argv[2:]):
      fragment = yaml.load(path)
      if set(fragment) != {"network_policies"}:
          sys.exit(f"{path} must contain only network_policies")
      entries = fragment["network_policies"]
      conflicts = rules.keys() & entries.keys()
      if conflicts:
          sys.exit(f"{path} repeats network policies {sorted(conflicts)}")
      rules.update(entries)

  yaml.default_flow_style = False
  yaml.dump(policy, sys.stdout)
  PY
''
