# Codex

The `clj-codex` Home Manager module enables Codex by default. Configure
Codex through the upstream `programs.codex` options. Set
`clj.programs.codex.agentsMdSource` to select the global `AGENTS.md`.

## Custom agents

`clj.programs.codex.agents` is the generic layer for arbitrary Codex custom
subagents. Each attribute name becomes the agent name and is written to
`$CODEX_HOME/agents/<name>.toml`.

`clj.programs.codex.agentRoles` is a preset layer for the roles used by the
shared implementation and review skills. The module supplies the role names,
descriptions and developer instructions. Hosts supply only the model and
reasoning effort.

```nix
clj.programs.codex.agentRoles = {
  implementer = {
    model = "implementation-model-id";
    model_reasoning_effort = "high";
  };
  reviewer = {
    model = "review-model-id";
    model_reasoning_effort = "high";
  };
  reviewer-secondary = {
    model = "secondary-review-model-id";
    model_reasoning_effort = "high";
  };
};
```

`implementer` and `reviewer` require a model. `reviewer-secondary` is optional:
leave its model null to omit the agent. Agent names cannot overlap between
`agents` and `agentRoles`.

The work and home modules can define the same roles with different models. The
shared skills only refer to the role names.

## Mutable Codex configuration

Codex updates `~/.codex/config.toml` and the active profile config
(`~/.codex/<name>.config.toml`) at runtime. The module keeps both as writable
files and merges declarative Home Manager settings into them during activation.
Home Manager settings take precedence. Codex keeps runtime settings such
as project trust decisions for keys that Home Manager does not set.

## References

- [OpenAI agent approvals and security](https://learn.chatgpt.com/docs/agent-approvals-security)
- [OpenAI Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)
