# Documentation

Keep setup, configuration and troubleshooting instructions in a README next to
the implementation. Update those instructions when the implementation changes.

Record significant decisions and their rationale in [architecture decision
records](adr/README.md).

Link the two when readers need both. For example,
the [sandboxing decision](adr/0003-choose-agent-isolation-by-data-sensitivity.md)
explains when to use a NixOS VM or OpenShell, and the [OpenShell module README](../src/nixos/modules/openshell/README.md)
explains how to create a guest.
