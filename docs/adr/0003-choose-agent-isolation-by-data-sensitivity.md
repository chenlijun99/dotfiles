---
status: accepted
date: 2026-12-21
---

# Choose agent isolation based on the sensitivity of the data

## Context and Problem Statement

Opening a project in an editor, installing dependencies or running a build
can execute third-party code. A compromised editor extension or build plugin
can access the same files and credentials as the user who runs it. This risk
exists whether I run a command myself or delegate it to a coding agent.

The choice depends on what I need to protect. Can I keep sensitive data
entirely outside the development environment? Or does the agent need that
data to do its work? In the second case, isolating the host still leaves
the agent free to send the data anywhere the guest can reach.

Simon Willison describes the [lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/).
An agent with private data, untrusted input and a way to communicate
externally can disclose data if it follows malicious instructions. E.g., a
simple research agent that can read private documents and search the web has
all three capabilities, even if it cannot run a shell command.

## Decision Drivers

- Keep unrelated files, credentials and private services out of reach.
- Limit outbound access when a worker handles confidential data.
- Prefer a proxy that can distinguish operations on the same endpoint
  without custom code. HTTP method and path alone cannot distinguish
  a lookup from a write when both use `POST /graphql`.
- Let routine builds run unattended without repeated approval prompts.
- Reuse Nix and Home Manager configuration across environments. A change
  to a project's devenv configuration should not require a new VM image.
- Minimize the security-sensitive integration code I maintain.
- Prefer open-source components for policy enforcement and credential
  injection so I can inspect how they handle sensitive requests.
- Support Docker and nested NixOS VMs where needed.

## Considered Options

- nono for individual commands and shells on the host.
- A general-purpose NixOS VM with public internet access.
- Local Docker Sandboxes with a custom development image.
- OpenShell with a Nix-built guest image and a host-controlled network policy.
- A full NixOS VM with an external credential proxy such as Varlock.

## Decision Outcome

Group agents by the data they need. Keep confidential work in a VM with
restricted outbound access. Give general web access to a separate environment
that has no access to confidential data.

- **Personal side project.** For an open-source project, use a NixOS VM
  with public internet access. The private data I want to protect is
  unrelated to the project and can stay on the host. Give the VM dedicated
  credentials that cannot read my private repositories.
- **Professional project.** Use OpenShell for internal research, planning
  and implementation. Allow selected information sources, development
  services and dependency downloads. Use gateway credential injection
  where supported. Keep web browsing and web search in a separate session
  with no private files, accounts or conversation history.

These are examples. A personal project that processes private records
also needs controls on where that data can go.

A VM lets the editor, builds and long-lived daemons share a private
environment without granting each tool access to host resources. For
confidential work, OpenShell also lets me control which operations agents
can perform on a shared endpoint. I have verified the required Nix workflow
there. Docker Sandboxes is worth testing if I need Docker inside the VM.

### Consequences

- Run project tools, editor extensions, builds and tests in the guest.
  Avoid shared home directories, forwarded SSH agents and access to
  sensitive services on the host or local network.
- Keep checkouts, the writable Nix store and build caches inside the VM.
  Reuse them between sessions. Group projects only if they can also trust
  each other's processes and cached build outputs. Keep the host's Nix and
  Docker daemon sockets out of the guest.
- I review both directions of a public research request. I remove private
  details from the question before sending it out. I check the findings
  for misleading instructions before bringing them back. Reports are
  untrusted input even after review.
- Account for tools that communicate on the agent's behalf. A model
  provider can perform a web search even when the guest cannot reach
  the search engine directly.
- A compromised worker can misuse allowed services or change persistent
  guest state. Gateway injection limits credential theft but cannot prevent
  misuse while the worker has access. Even an allowed request can disclose
  data.
- Keep local state disposable. Push work worth keeping to remote git forges and
  recreate the environment from version-controlled configuration.

### Confirmation

- Recreate a fresh guest and run a representative build and its tests
  without repeated approval prompts.
- Check that the guest cannot read unrelated host files, use the host's SSH
  agent or access private repositories outside its scope.
- For confidential work, fetch a private dependency with an empty cache
  and TLS verification enabled. Check that the proxy keeps the credential
  out of the guest. Verify that even a client that ignores proxy settings
  cannot reach an unapproved destination. Check provider-hosted web search
  separately.
- Verify that the public research agent can consult the web without access
  to private checkouts, authenticated internal tools or prior private sessions.

## Pros and Cons of the Options

### nono on the host

- ✅ I can run a command against an existing checkout without building an
  image. Profiles compose project paths, tool permissions and credentials.
  - `nono why` helped me trace filesystem grants. I verified that
    [proxy injection](https://github.com/nolabs-ai/nono/blob/v0.84.0/docs/cli/features/credential-injection.mdx)
    let the GitHub CLI authenticate with a placeholder token.
- ✅ Optional [Linux namespaces](https://github.com/nolabs-ai/nono/blob/v0.84.0/docs/cli/features/namespace-isolation.mdx)
  give a session a private `/tmp` and isolated TCP loopback. A build
  daemon can ask the kernel for a free port without granting access to
  host services.
  - My test with nono 0.83.0 stopped at namespace creation under Ubuntu's
    AppArmor policy. I have not verified Gradle in this mode.
- ❌ Each tool still needs grants for the host paths it uses, including
  shared Git metadata, editor state and build caches. The grants accumulate
  as more tools run in the session.
- ❌ A build daemon can outlive its session's proxy and trust settings.
  - In an earlier test, `curl` received HTTP 200 from a private registry
    through the proxy. The Gradle JVM rejected the proxy certificate.
    A warm dependency cache initially hid the problem.

### General-purpose NixOS VM

- ✅ I can use normal development tools without maintaining a list of
  download hosts.
- ✅ A full NixOS guest can support Docker and nested KVM.
  - I ran a Docker container and booted a nested NixOS VM to
    `multi-user.target` in a disposable guest.
- ❌ A compromised dependency can send guest data to arbitrary destinations.
  Stolen credentials remain usable after I rebuild the VM, until they
  expire or I revoke them.

### Local Docker Sandboxes

- ✅ The [CLI and local compute](https://docs.docker.com/sandboxes-cli/)
  are free for personal and commercial use.
- ✅ Each [local sandbox](https://docs.docker.com/sandboxes/architecture/)
  has a persistent microVM and its own Docker Engine. I could run Compose
  without exposing the host daemon. On Linux the [standalone CLI](https://docs.docker.com/sandboxes-cli/install/)
  uses KVM and requires no Docker Desktop installation.
  - `sbx run` normally shares the working directory. I would use
    `sbx create` without a workspace and clone inside the guest.
- ✅ The host proxy enforces [outbound network rules](https://docs.docker.com/sandboxes/network-access/)
  and supports [credential injection](https://docs.docker.com/sandboxes/credentials/injection/).
  The [MCP gateway](https://docs.docker.com/sandboxes/mcp-tools/) can limit
  agents to a fixed set of servers. I would select static mode because
  the default allows discovery of other registered servers.
- ❌ Docker distributes the sandbox runtime under a [proprietary license](https://github.com/docker/sbx-releases/blob/main/LICENSE).
  Without the source, I cannot independently review how the proxy enforces
  policy or handles credentials. Future pricing or license changes could
  also affect whether I can keep using it.
- ❌ Even for local use, the CLI requires a [Docker account](https://docs.docker.com/sandboxes/faq/#why-do-i-need-to-sign-in)
  to pull kits and images from Docker.
- ❌ The documented [HTTP rules](https://docs.docker.com/ai-governance/reference/network-rules/)
  match methods, paths and query parameters. I found no documented way
  to distinguish GraphQL queries from mutations on the same endpoint.
- ❌ I would need to adapt the [base image](https://docs.docker.com/sandboxes/kits/author/base-images/)
  and Home Manager configuration for the `agent` user at `/home/agent`.
  - I evaluated the documentation only. I have not verified Nix builds
    or authenticated downloads inside a Docker Sandbox.

### OpenShell

- ✅ The gateway and VM driver integrate network policy and credential
  injection with the VM lifecycle.
  - I can give tools standing access to approved services without maintaining
    a separate proxy or configuring each client to use it.
  - I verified that I could fetch private dependencies, compile code and use
    a coding agent with gateway-managed credentials.
- ✅ OpenShell can [filter GraphQL requests](https://github.com/ai-openshell/openshell/blob/v0.1.12/docs/how-it-works/policies/network-rules.mdx#allow-graphql-operations)
  by operation type, operation name and top-level fields. I can allow
  queries and selected mutations, such as creating a pull request.
  - OpenShell 0.1.12 cannot match argument values or nested fields. A rule
    that allows `repository` cannot restrict the repository name or exclude
    its issues. I rely on the credential's scope for repository access.
- ✅ OpenShell can [restrict MCP calls by method and tool name](https://github.com/ai-openshell/openshell/blob/v0.1.12/docs/how-it-works/policies/network-rules.mdx#allow-mcp-tools)
  on a single Streamable HTTP endpoint. I can allow a lookup tool without
  giving the agent access to every tool the server offers.
  - With OpenShell 0.1.12 and a mock server, I verified that the client
    could discover both tools. Only the allowed call reached the server.
  - The policy does not inspect tool arguments. A tool that supports
    both reads and writes still needs server-side access controls.
- ❌ The guest uses a Nix-built root filesystem and does not boot a full NixOS
  system. The current configuration lacks the privileges for Docker and
  access to `/dev/kvm` for nested VMs.
- ❌ Each new download host requires a policy change. A single dependency
  can involve several hosts when a registry redirects large downloads.
  - This is manageable for recurring builds, but impractical for open-ended
    research where I cannot predict which sources I will need.
- ❌ Executable rules need maintenance when package layouts change.
  - For example, a package download failed even though the policy passed
    validation. The rule named the command I invoked, but the package
    manager ran a different executable through a wrapper.
  - Their security benefit is limited because a compromised process can invoke
    permitted executables. I treat them as defense in depth and rely primarily
    on endpoint restrictions and credential injection.

### NixOS VM with an external proxy

- ✅ [Varlock](https://varlock.dev/guides/proxy/rules/) can restrict requests
  by method and path and inject credentials.
  - With synthetic credentials, I verified Basic auth and custom header
    injection against a local HTTPS server. I have yet to verify those
    flows with live services.
  - Varlock can substitute credentials at specific locations in a request
    body. I found no documented routing rules for GraphQL operations or
    MCP tool names.
- ❌ I would need to enforce proxy-only network access outside the VM.
- ❌ Varlock 1.26.0 lacks native transparent traffic interception.
  - Even when the proxy is the only route out of the VM, clients must
    explicitly use it. Tools that ignore standard proxy environment
    variables, such as the [JVM](https://varlock.dev/guides/proxy/running/),
    need separate proxy configuration.
- ❌ A guest clock just one second behind the proxy caused intermittent TLS
  failures when clients received newly issued certificates.

## More Information

If confidential projects routinely need Docker, test Docker Sandboxes with
a Nix-built image. Verify that toolchains which ignore proxy environment
variables can fetch private dependencies. Docker documents that both proxy
modes enforce [network isolation](https://docs.docker.com/sandboxes/security/isolation/#network-isolation),
but only the forward proxy injects AI service credentials.

If I need a full NixOS guest with restricted networking, also evaluate
[nono's host-side VM proxy](https://github.com/nolabs-ai/nono/pull/2464).
Version 0.84.0 can proxy requests over a VM socket while keeping credentials
on the host. I would still need to configure the VM and enforce its
outbound routes. For Varlock, verify clock synchronization, proxy isolation
and the required authentication flows.

Track [issue #5986](https://github.com/ai-openshell/openshell/issues/5986)
and [PR #5996](https://github.com/ai-openshell/openshell/pull/5996) for GraphQL
argument and nested field matching. When a release supports both, test
whether the proxy can enforce repository restrictions for queries and
mutations made by the standard GitHub CLI.

As of 2026-12-21, the OpenShell proposals for [privileged VM workloads](https://github.com/ai-openshell/openshell/pull/5932)
and [desktop VM driver support](https://github.com/ai-openshell/desktop/pull/103)
are open. If they ship, test the required workloads directly. Guest root
alone does not establish support for nested KVM or a full NixOS boot.

See the [OpenShell module README](../../src/nixos/modules/openshell/README.md).
