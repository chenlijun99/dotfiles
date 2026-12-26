# Codex CLI (reusable, company-neutral home-manager module)
#
# Thin wrapper over the upstream `programs.codex` module. It fixes the one
# thing that is broken for codex: home-manager symlinks user config files
# read-only into /nix/store, but codex rewrites them at runtime (trust_level,
# model/effort selection, notices).
# See https://github.com/nix-community/home-manager/issues/9397 and the
# workaround pattern in https://github.com/holidayworking/core/pull/433.
# Upstream #10000 fixed this for config.toml only. A comment on #9397 notes
# that --profile makes Codex write to the profile config instead, and Home
# Manager still symlinks those profile files into the store.
#
# Approach: disable the generated symlink for config.toml and every profile
# config, then on activation merge the nix-generated (static) settings with any
# previous *writable* copy (codex state) into a plain file. Static settings win;
# untouched codex state (e.g. `[projects.*]` trust, notices) is carried over.
{ ... }: {
  flake.modules.homeManager.clj-codex =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      cfg = config.clj.programs.codex;
      codexMutableConfig = pkgs.writers.writePython3Bin "codex-mutable-config" {
        libraries = [ pkgs.python3Packages.tomli-w ];
      } (builtins.readFile ./mutable_config.py);
      # Same attribute name the upstream module uses for the generated file:
      # relative (`.codex/config.toml`) unless XDG dirs are preferred. Using the
      # absolute path here would create a *second* (undefined) entry whose
      # `source` has no default in home-manager and access would fail.
      configDir = if config.home.preferXdgDirectories then "${config.xdg.configHome}/codex" else ".codex";
      fileKey = "${configDir}/config.toml";
      agentsMdKey = "${configDir}/AGENTS.md";
      homePath = key: if lib.hasPrefix "/" key then key else "${config.home.homeDirectory}/${key}";
      configFile = homePath fileKey;
      tomlFormat = pkgs.formats.toml { };
      profileConfigs = lib.mapAttrsToList (
        name: settings:
        let
          key = "${configDir}/${name}.config.toml";
        in
        {
          inherit key;
          static = tomlFormat.generate "codex-${name}-config" settings;
          output = homePath key;
        }
      ) (config.programs.codex.profiles or { });
      hasProfiles = profileConfigs != [ ];
      roleDefinitions = {
        implementer = {
          name = "implementer";
          description = "Implementation delegate. Own the code and tests for the assigned task, then report changes, checks and limitations.";
          developer_instructions = ''
            Implement the assigned task and its tests. Follow the applicable repository guidance and shared engineering principles. Keep the change focused. Report what changed, what you verified and any known limitations before pausing for review.
          '';
        };
        reviewer = {
          name = "reviewer";
          description = "Independent code reviewer. Examine the assigned change without editing it and prove defects against source or a run.";
          developer_instructions = ''
            Review the assigned change as an independent reviewer. Do not edit the implementation. Read the requested review skill, scope and repository guidance. Try to break the change and require concrete evidence for every defect. Distinguish proven findings from unverified concerns.
          '';
        };
        reviewer-secondary = {
          name = "reviewer-secondary";
          description = "Second independent reviewer for complex or high-risk changes. Use the same scope as the primary reviewer.";
          developer_instructions = ''
            Review the assigned change independently as a second reviewer. Do not edit the implementation. Use the same scope and intent as the primary reviewer. Try to break the change and require concrete evidence for every defect. Report findings that the primary reviewer may miss, and distinguish proven findings from unverified concerns.
          '';
        };
      };
      roleAgents = lib.mapAttrs (
        name: spec:
        let
          role = cfg.agentRoles.${name};
        in
        spec
        // {
          inherit (role) model model_reasoning_effort;
        }
      ) roleDefinitions;
      configuredRoleAgents = lib.filterAttrs (_name: agent: agent.model != null) roleAgents;
      allAgents = cfg.agents // configuredRoleAgents;
      agentFiles = lib.mapAttrs' (
        name: agent:
        let
          key = "${configDir}/agents/${name}.toml";
        in
        lib.nameValuePair key {
          source = tomlFormat.generate "codex-agent-${name}.toml" agent;
          output = homePath key;
        }
      ) allAgents;
      hasAgentFiles = agentFiles != { };
      # Only run the writable-config machinery when there is an actual static
      # config to seed; otherwise `config.home.file."${fileKey}".source` (which
      # has no default in home-manager) must not be evaluated.
      hasSettings = (config.programs.codex.settings or { }) != { };
    in
    {
      options.clj.programs.codex = {
        enable = lib.mkEnableOption "codex CLI" // {
          default = true;
        };
        agentsMdSource = lib.mkOption {
          type = lib.types.path;
          default = config.lib.clj.linkDotfile "src/nixos/modules/ai/codex/AGENTS.md";
          description = "Global AGENTS.md installed for Codex.";
        };
        agents = lib.mkOption {
          type = lib.types.attrsOf tomlFormat.type;
          default = { };
          description = ''
            Custom Codex subagents written to `CODEX_HOME/agents/<name>.toml`.
            Each value uses the Codex custom-agent schema.
          '';
        };
        agentRoles = lib.mkOption {
          type = lib.types.submodule {
            options = {
              implementer = lib.mkOption {
                type = lib.types.submodule {
                  options = {
                    model = lib.mkOption {
                      type = lib.types.nullOr lib.types.str;
                      default = null;
                      description = "Model for the implementation delegate.";
                    };
                    model_reasoning_effort = lib.mkOption {
                      type = lib.types.str;
                      default = "high";
                      description = "Reasoning effort for the implementation delegate.";
                    };
                  };
                };
                default = { };
              };
              reviewer = lib.mkOption {
                type = lib.types.submodule {
                  options = {
                    model = lib.mkOption {
                      type = lib.types.nullOr lib.types.str;
                      default = null;
                      description = "Model for the primary reviewer.";
                    };
                    model_reasoning_effort = lib.mkOption {
                      type = lib.types.str;
                      default = "high";
                      description = "Reasoning effort for the primary reviewer.";
                    };
                  };
                };
                default = { };
              };
              reviewer-secondary = lib.mkOption {
                type = lib.types.submodule {
                  options = {
                    model = lib.mkOption {
                      type = lib.types.nullOr lib.types.str;
                      default = null;
                      description = "Model for the secondary reviewer. Leave null to omit this agent.";
                    };
                    model_reasoning_effort = lib.mkOption {
                      type = lib.types.str;
                      default = "high";
                      description = "Reasoning effort for the secondary reviewer.";
                    };
                  };
                };
                default = { };
              };
            };
          };
          default = { };
          description = ''
            Shared role presets for the implementation and review skills.
            The module supplies names and instructions; hosts supply models.
          '';
        };
      };

      config = lib.mkIf cfg.enable {
        assertions = [
          {
            assertion = cfg.agentRoles.implementer.model != null;
            message = "Set clj.programs.codex.agentRoles.implementer.model.";
          }
          {
            assertion = cfg.agentRoles.reviewer.model != null;
            message = "Set clj.programs.codex.agentRoles.reviewer.model.";
          }
          {
            assertion = (builtins.intersectAttrs cfg.agents configuredRoleAgents) == { };
            message = "clj.programs.codex.agents and agentRoles define the same agent name.";
          }
        ];

        # Persist the whole codex home so auth.json, logs, and the writable
        # config.toml (state) survive reboots on impermanence-based systems.
        home.persistence.${config.clj.impermanence.persistDir} = {
          directories = [
            {
              directory = ".codex";
              mode = "0700";
            }
          ];
        };

        programs.codex.enable = true;

        home.file = {
          ${agentsMdKey}.source = cfg.agentsMdSource;
        }
        // lib.optionalAttrs hasSettings {
          ${fileKey}.enable = false;
        }
        // lib.listToAttrs (map (profile: lib.nameValuePair profile.key { enable = false; }) profileConfigs)
        // lib.mapAttrs (_: _: { enable = false; }) agentFiles;

        # Shared TUI defaults (machines can override via `lib.mkForce`-style
        # settings, or just set `settings.tui.*` themselves).
        #
        # See
        # https://learn.chatgpt.com/docs/config-file/config-sample
        # for a reference of all config options
        programs.codex.settings = {
          tui = {
            status_line = lib.mkDefault [
              "project-name"
              "model-with-reasoning"
              "thread-title"
              "context-remaining"
            ];
            status_line_use_colors = lib.mkDefault true;
            # Put the thread title in the terminal/pane title: the tmux agent
            # popup (src/tmux/agents) reads it to name each session, since an
            # agent's session files carry a cwd, not a pane. project-name comes
            # first so that the thread id Codex prints for a session that has no
            # title yet is the part that gets truncated.
            terminal_title = lib.mkDefault [
              "activity"
              "project-name"
              "thread-title"
            ];
            theme = lib.mkDefault "gruvbox-dark";
            # Save some money...
            auto_recap = lib.mkDefault false;
            # ~Use terminal scrollback (makes working in tmux nicer)~
            # Now I use the codex TUI to benefit from `collapse_turn_details`.
            # See https://github.com/openai/codex/issues/18396
            # `<leader> [` select mode is pretty good. Close to tmux copy-mode.
            fullscreen_transcript = lib.mkDefault true;
            collapse_turn_details = lib.mkDefault true;
          };
          features = {
            # Enable hooks
            hooks = lib.mkDefault true;
            # Side conversation pane UI (introduced in Codex 0.168.0)
            # Allows having multiple /side conversation
            tui_workspace = lib.mkDefault true;
          };
          # Enable subagents
          agents = {
            enabled = lib.mkDefault true;
          };
        };

        # 2. On activation, merge static settings with the previous writable copy.
        home.activation.codexMutableConfig = lib.mkIf hasSettings (
          lib.hm.dag.entryAfter
            [
              "linkGeneration"
            ]
            ''
              ${lib.getExe codexMutableConfig} \
                --static ${lib.escapeShellArg config.home.file.${fileKey}.source} \
                --output ${lib.escapeShellArg configFile}
            ''
        );

        home.activation.codexMutableProfiles = lib.mkIf hasProfiles (
          lib.hm.dag.entryAfter [ "linkGeneration" ] (
            lib.concatMapStringsSep "\n" (profile: ''
              ${lib.getExe codexMutableConfig} \
                --static ${lib.escapeShellArg profile.static} \
                --output ${lib.escapeShellArg profile.output}
            '') profileConfigs
          )
        );

        # Codex opens agent role files with O_NOFOLLOW, so Home Manager's store
        # symlinks make every custom agent unavailable. Install plain copies
        # after link generation has removed the disabled symlink entries.
        home.activation.codexAgentFiles = lib.mkIf hasAgentFiles (
          lib.hm.dag.entryAfter [ "linkGeneration" ] (
            lib.concatStringsSep "\n" (
              lib.mapAttrsToList (_key: agent: ''
                rm -f ${lib.escapeShellArg agent.output}
                ${lib.getExe' pkgs.coreutils "install"} -D -m 0444 \
                  ${lib.escapeShellArg (toString agent.source)} \
                  ${lib.escapeShellArg agent.output}
              '') agentFiles
            )
          )
        );
      };
    };
}
