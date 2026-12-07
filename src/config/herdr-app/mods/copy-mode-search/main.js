import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { closeOverlay, props, run, setShared, theme } from "herdr";

export default class CopyModeSearch extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.props = props() ?? {};
    if (!this.props.overlay) return;
    this.command = this.props.command ?? "copy-mode.search";
    this.input = InputState.new({
      placeholder: this.props.backward ? "search backward in terminal" : "search terminal",
    });
    this.input.on("submit", () => this.submit());
    this.input.focus();
    cx.timer.after(50, () => this.input.focus());
  }

  submit() {
    if (this.submitted) return;
    this.submitted = true;
    const query = this.input.value();
    if (query) setShared("copy-mode-query", query);
    this.handoff(query ? this.command : this.props.focusCommand);
  }

  cancel() {
    this.handoff(this.props.focusCommand);
  }

  handoff(command) {
    if (this.handedOff) return;
    this.handedOff = true;
    // Copy mode refocuses on the next timer turn, after this close restores modal focus.
    closeOverlay(this.props.overlay);
    if (command) run(command);
  }

  key(event, cx) {
    if (event.key === "escape") {
      this.cancel();
      cx.stop_propagation();
    }
  }

  render() {
    if (!this.input) return div().size_full();
    const t = theme();
    return v_flex()
      .id("copy-mode-search")
      .track_focus(this.handle)
      .on_key_down((event, cx) => this.key(event, cx))
      .w_full()
      .p(16)
      .bg(t.popover)
      .text_color(t.foreground)
      .child(div().text_size(14).font_semibold().child(this.props.backward ? "Search backward" : "Search copy mode"))
      .child(Input.new(this.input).mt(8).h(36).px(10).rounded(8)
        .border_1().border_color(t.input).bg(t.background).text_size(12.8))
      .child(h_flex().pt(12).justify_end()
        .child(div().id("copy-mode-search-cancel").px(10).py(4).rounded(6)
          .cursor_pointer().text_color(t.muted).hover((s) => s.bg(t.hover).text_color(t.foreground))
          .on_click(() => this.cancel()).child("Cancel")))
      .child(div().pt(8).text_size(11).text_color(t.dim)
        .child("Enter searches | Esc closes | n/N repeat"));
  }
}
