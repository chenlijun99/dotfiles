import { View, div } from "gpui-kit";
import { focused, nextCommand, panes, run, spaces } from "herdr";

function remember(history, id) {
  if (!id || history[0] === id) return;
  const index = history.indexOf(id);
  if (index !== -1) history.splice(index, 1);
  history.unshift(id);
}

export default class FocusHistory extends View {
  init(_props, cx) {
    this.recentSpaces = [];
    this.recentPanes = [];
    cx.spawn(async () => {
      for (;;) this.jump(await nextCommand());
    });
  }

  recordFocus() {
    const focus = focused();
    remember(this.recentSpaces, focus?.space);
    remember(this.recentPanes, focus?.pane);
    return focus;
  }

  jump(command) {
    const focus = this.recordFocus();
    if (!focus) return;

    if (command === "last-space") {
      const liveSpaces = new Set(spaces().map((space) => space.id));
      this.recentSpaces = this.recentSpaces.filter((id) => liveSpaces.has(id));
      const id = this.recentSpaces.find((id) => id !== focus.space);
      if (id) run("space.select", { id });
      return;
    }

    if (command !== "last-pane") return;
    const livePanes = new Set(panes().map((pane) => pane.pane));
    this.recentPanes = this.recentPanes.filter((id) => livePanes.has(id));
    const pane = this.recentPanes.find((id) => id !== focus.pane);
    if (pane) run("pane.focus", { pane });
  }

  render() {
    // Herdr re-renders this view when the focused() snapshot changes.
    this.recordFocus();
    return div();
  }
}
