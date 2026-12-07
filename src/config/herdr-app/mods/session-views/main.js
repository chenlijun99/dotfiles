import { View, div } from "gpui-kit";
import { focused, hc, machines, nextCommand, notify, panes, props, run, setShared, shared, spaces, terminals } from "herdr";

const ROLES_KEY = "session-views.roles";

function notifyFailure(body) {
  notify({ title: "Session views", body });
}

export default class SessionViews extends View {
  init(_props, cx) {
    this.pending = null;
    if (props()?.role !== "sync") return;
    cx.spawn(async (cx) => {
      for (;;) {
        await cx.sleep(50);
        this.pollPending();
      }
    });
    cx.spawn(async (cx) => {
      for (;;) {
        await this.handle(await nextCommand());
      }
    });
  }

  roles() {
    return shared(ROLES_KEY) ?? {};
  }

  pruneRoles() {
    if (!machines().every((machine) => machine.layout === "ready")) return;
    const liveTabs = new Set(spaces().flatMap((space) => space.tabs.map((tab) => tab.id)));
    const liveTerms = new Set(terminals().filter((term) => term.state === "live").map((term) => term.address));
    const all = { ...this.roles() };
    let changed = false;
    for (const [tab, roles] of Object.entries(all)) {
      if (!liveTabs.has(tab)) {
        delete all[tab];
        changed = true;
        continue;
      }
      for (const [role, terminal] of Object.entries(roles)) {
        if (!liveTerms.has(terminal)) {
          delete roles[role];
          changed = true;
        }
      }
      if (!Object.keys(roles).length) {
        delete all[tab];
        changed = true;
      }
    }
    if (changed) setShared(ROLES_KEY, all);
  }

  roleTerminal(tab, role) {
    return this.roles()[tab]?.[role] ?? null;
  }

  setRole(tab, role, terminal) {
    const all = { ...this.roles() };
    all[tab] = { ...(all[tab] ?? {}), [role]: terminal };
    setShared(ROLES_KEY, all);
  }

  livePane(tab, terminal) {
    if (!terminal) return null;
    return panes().find((pane) => pane.tab === tab && pane.terminal === terminal) ?? null;
  }

  liveTerminal(terminal) {
    if (!terminal) return null;
    return terminals().find((term) => term.address === terminal && term.state === "live") ?? null;
  }

  terminalLabel(terminal) {
    return terminals().find((term) => term.address === terminal)?.labels?.["herdr.view"] ?? null;
  }

  setLabel(terminal, value) {
    if (!terminal || terminal.includes("/")) return;
    hc(["label", terminal, `herdr.view=${value}`]).catch(() => {});
  }

  clearLabel(terminal) {
    if (!terminal || terminal.includes("/")) return;
    hc(["label", terminal, "herdr.view="]).catch(() => {});
  }

  isCompanion(tab, terminal) {
    if (!terminal) return false;
    const roles = this.roles()[tab] ?? {};
    if (roles.nvim === terminal || roles.shell === terminal) return true;
    const label = this.terminalLabel(terminal);
    return label === "nvim" || label === "shell";
  }

  setMain(tab, pane) {
    const previous = this.roleTerminal(tab, "main");
    if (previous === pane.terminal) return;
    if (previous) this.clearLabel(previous);
    this.setRole(tab, "main", pane.terminal);
    this.setLabel(pane.terminal, "main");
  }

  findMain(tab, focus) {
    let pane = this.livePane(tab, this.roleTerminal(tab, "main"));
    if (!pane && focus?.tab === tab && focus.pane && !this.isCompanion(tab, focus.terminal)) {
      pane = panes().find((item) => item.tab === tab && item.pane === focus.pane) ?? null;
    }
    if (!pane) {
      pane = panes().find((item) => item.tab === tab && item.terminal && !this.isCompanion(tab, item.terminal)) ?? null;
    }
    if (!pane) pane = panes().find((item) => item.tab === tab && item.terminal) ?? null;
    if (pane) this.setMain(tab, pane);
    return pane;
  }

  updateMainFromFocus(tab, focus) {
    if (!focus || focus.tab !== tab || !focus.pane || !focus.terminal) return;
    if (this.isCompanion(tab, focus.terminal)) return;
    const pane = panes().find((item) => item.tab === tab && item.pane === focus.pane);
    if (pane) this.setMain(tab, pane);
  }

  activate(pane) {
    if (!pane.zoomed) run("pane.zoom", { pane: pane.pane });
    run("pane.focus", { pane: pane.pane });
  }

  async handle(command) {
    this.pruneRoles();
    const focus = focused();
    if (!focus?.tab) return;
    const tab = focus.tab;
    this.updateMainFromFocus(tab, focus);
    const main = this.findMain(tab, focus);
    if (!main) {
      notifyFailure("No terminal pane in this tab");
      return;
    }
    if (command === "activate-main") this.activate(main);
    else if (command === "activate-nvim") await this.activateCompanion(tab, "nvim", main, "right");
    else if (command === "activate-shell") await this.activateCompanion(tab, "shell", main, "down");
  }

  async activateCompanion(tab, role, main, place) {
    let terminal = this.roleTerminal(tab, role);
    let pane = this.livePane(tab, terminal);

    if (!pane) {
      const labelled = terminals()
        .filter((term) => term.labels?.["herdr.view"] === role)
        .map((term) => term.address)
        .find((address) => this.livePane(tab, address));
      if (labelled) {
        terminal = labelled;
        this.setRole(tab, role, terminal);
        pane = this.livePane(tab, terminal);
      }
    }

    if (pane) return this.activate(pane);

    // The tab starts with a shell in main. Do not create a second shell just
    // to leave that shell for itself.
    if (role === "shell" && main.program?.shell) return this.activate(main);

    if (terminal && this.liveTerminal(terminal)) {
      this.queueKeep(tab, terminal, place);
      return;
    }

    const cwd = main.cwd ?? focused()?.cwd;
    const machine = spaces().find((space) => space.id === focused()?.space)?.machine ?? null;
    run("pane.focus", { pane: main.pane });
    const result = await hc(this.startArgs(role, cwd, machine));
    if (result.code !== 0) {
      notifyFailure(result.stderr.trim() || `Could not start ${role}`);
      return;
    }
    let started;
    try {
      started = JSON.parse(result.stdout);
    } catch {
      notifyFailure(`Could not read the ${role} terminal address`);
      return;
    }
    if (!started.address) {
      notifyFailure(`Could not start ${role}`);
      return;
    }
    terminal = started.address;
    this.setRole(tab, role, terminal);
    this.setLabel(terminal, role);
    this.queueKeep(tab, terminal, place);
  }

  queueKeep(tab, terminal, place) {
    this.pending = {
      tab,
      terminal,
      place,
      phase: "keep",
      keepAt: 0,
      until: Date.now() + 6000,
    };
  }

  startArgs(role, cwd, machine) {
    const args = ["run", "--bg", "--json", "--keep", "--no-parent"];
    if (cwd) args.push("--cwd", cwd);
    args.push("--label", `herdr.view=${role}`);
    if (machine) args.push("--on", machine);
    if (role === "nvim") args.push("--", "nvim");
    return args;
  }

  pollPending() {
    const pending = this.pending;
    if (!pending) return;
    const pane = this.livePane(pending.tab, pending.terminal);
    if (pane) {
      this.pending = null;
      this.activate(pane);
      return;
    }
    if (Date.now() > pending.until) {
      this.pending = null;
      notifyFailure("The terminal did not appear in a pane");
      return;
    }
    if (pending.phase === "keep") {
      // The app learns about a freshly started core terminal a moment after
      // hc returns. Keep retrying until it is visible to terminal.keep.
      if (!this.liveTerminal(pending.terminal)) return;
      const mainPane = this.livePane(pending.tab, this.roleTerminal(pending.tab, "main"))?.pane ?? focused()?.pane;
      // terminal.keep splits the focused pane, so let pane.focus land first.
      if (mainPane && focused()?.pane !== mainPane) {
        run("pane.focus", { pane: mainPane });
        return;
      }
      run("terminal.keep", { terminal: pending.terminal, place: pending.place });
      pending.phase = "pane";
      pending.keepAt = Date.now();
      return;
    }
    if (Date.now() - pending.keepAt > 1500) pending.phase = "keep";
  }

  render() {
    return div();
  }
}
