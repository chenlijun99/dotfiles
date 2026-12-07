# ADR 0001: Herdr Desktop copy mode

Status: Accepted

Date: 2026-12-07

## Context

Herdr Desktop has terminal selection and scrolling commands, but no built-in keyboard copy mode. The Herdr keymap uses `alt-a [` as the tmux-like entry point. Herdr's pinned upstream mod, `willfish/herdr-copy-mode`, provides the closest native behavior: it moves Herdr's own terminal selection in the terminal pane itself.

The upstream mod lacked several daily-use behaviors. Its search only handed off to Herdr's find bar, character jumps did not work, history reads moved the native endpoint just to measure text, and insertion keys did not leave copy mode. The default must not depend on the experimental Neovim terminal or a standalone `hc read` buffer view.

## Decision

Use the pinned upstream `willfish/herdr-copy-mode` mod and carry focused local patches instead of forking it. `alt-a [` opens `copy-mode`. The native terminal selection remains the cursor and range, so selection color, scrolling and clipboard behavior stay native.

The patch series keeps yank in move mode, adds pane navigation actions, and adds the UX work. Character jumps use numeric directions. `g` is a prefix: `gg` moves to the top, a non-`g` key cancels the prefix, and `G` remains the bottom motion. Text motions read a history snapshot and align it with `terminalRows` without changing the native selection endpoint. A short-lived text cache lets consecutive `w`/`b`/`e` motions reuse one read; viewport changes, non-text actions, mode changes and a 500 ms TTL invalidate it. Search always takes a fresh snapshot, opens the companion `copy-mode-search` prompt mod, selects the complete match with `terminal.select { at, to }`, centers the match in the viewport, supports `n` and `N`, and reports no-match results with `notify`. Opening search captures the current mode. A match found from move mode stays in move mode with no anchor and the cursor at the match start, while matches found from visual or line mode preserve that mode. Repeats with `n` and `N` preserve the current mode in the same way.

Visual and line ranges update with one direct `terminal.select { at, to }` call and one flush; the host's native follow moves the viewport to the moving end. Move mode keeps an explicit relative scroll because `terminal.select` without `to` does not follow. Search flushes the native follow first, then centers from the post-follow scroll offset if that correction is still needed. Exact endpoints preserve inclusive ranges, backwards anchors, blank cells and line mode without column stepping through the native selection.

Move mode treats insertion and replace keys as requests to leave copy mode. Escape from visual or line mode clears the anchor and prefixes and returns to move mode; Escape from move mode leaves copy mode. Visual and line modes keep `i` and `a` as text-object prefixes; `o` swaps the anchor and moving end. The history motion limit is `1_000_000` display rows, enough to exceed the terminal history kept by Herdr in normal use.

Pane navigation is owned by the mod but installed through the application keymap. The `mod:copy-mode` section in `keys.json` binds `alt-h/j/k/l` and the matching arrow keys to four `copy-mode.pane-*` actions. Herdr wraps mod slots with a `mod == copy-mode` key context and parses `mod:copy-mode` as the context for that section, so these bindings apply only while copy mode is focused. Its focused root handles the actions by calling `finish("cancel")` before `run("pane.go", { direction })`, so the overlay close is posted before the destination pane takes focus. Pane navigation at a dead end still closes copy mode before `pane.go` does nothing. The Alt-key no-op fallback in `key()` remains because action dispatch runs before `on_key_down`.

Escape is in the same `mod:copy-mode` section, bound to `copy-mode.escape`. Herdr reserves `escape` for `overlay.close` in the `Overlay` context, and key bindings dispatch before `on_key_down`. The mod context is deeper in the key context stack than Herdr's global and `Overlay` bindings, so the copy action wins by context depth. It routes `escape` through the same queued action path as ordinary keys. Visual and line modes return to move mode; move mode closes copy mode. The search prompt keeps its own Escape handling because the focused input is a modal without the `mod:copy-mode` context.

The `mod:copy-mode` bindings are part of `keys.json`, so a keymap reload reinstalls them and repeated copy-mode opens do not add runtime bindings. Copy mode's `init` neither calls `cx.bind_keys` nor declares a custom `CopyMode` context. Search closes its modal dialog and Herdr restores focus first; the queued command then refocuses copy mode on the next timer turn.

## Alternatives considered

* Fork the upstream mod: rejected because the upstream remains active and a small patch series keeps its fixes and package updates visible.
* Make the Neovim terminal copy mode the default: rejected because it replaces the pane, leaves black fill after the end of each line and omits terminal lines. Its buffer is a stale, immutable snapshot, while its mappings and colorscheme no longer feel like normal Neovim use. It also required an upstream pane and geometry fix that remained experimental.
* Make the `hc read` buffer the default: rejected because it renders plain, colorless text. The result is substantially harder to scan and loses the terminal's styling and native selection semantics.
* Keep Herdr's native find bar for search: rejected because it cannot select a complete match or support `n`/`N` in copy mode.
* Handle pane navigation only in the JavaScript key handler: rejected because GPUI dispatches global bindings before `on_key_down`. Doing that alone would require the host to close an opt-in overlay inside `pane.go` before moving focus.
* Embed Neovim as a library: rejected because it replaces a small native-selection interaction with an editor runtime integration and still has a snapshot boundary.
* Add a native cursor overlay: blocked by the current mod API. The open `herdrdev/herdr-app#1762` request covers painted match ranges; `herdrdev/herdr-app#1287` covers richer copy cursors and exact cell reads.

## Consequences

The default path stays small and uses Herdr Desktop 0.1.20's native selection API. The mod remains pinned and patched under Nix. Search and character motions are approximate when terminal output changes during a read, when Unicode grapheme widths do not map cleanly to cells, or when the core trims blank rows differently from the desktop grid.

Search matches within one logical line; soft wraps are included, but a query does not cross a hard newline. History alignment rejects a missing or stale row snapshot rather than guessing at the bottom of the grid. The history alignment scan is bounded to 1,000,000 rows, with a worst case of 7,813 reads of 128 rows. A cached text model can lag live output by up to 500 ms within one motion burst, but a resize, new total, scroll offset, non-text action or mode change drops it immediately.

Keyboard focus transfer, Enter/Escape/Cancel prompt behavior, painted match visibility, selection color and large-history responsiveness still require manual UI testing. Automated checks cover root action wiring, pane and Escape routing, command order, search mode preservation, jump direction, stale-snapshot rejection, insertion-key policy, `gg`/`G`, direct visual and line selection, cache reuse and invalidation, package patch application, and a Home Manager assertion for the `mod:copy-mode` keymap. Actual GPUI action dispatch still requires a live window.

## Upstream follow-ups

State checked on 2026-12-07. Recheck each item before acting on it.

Directly relevant to the current copy-mode mod:

* [#1287](https://github.com/herdrdev/herdr-app/issues/1287): a real copy cursor, exact selection endpoints and exact cell reads. This is the main umbrella issue for replacing several local approximations.
* [#1762](https://github.com/herdrdev/herdr-app/issues/1762): paint terminal cell ranges. This could provide a colored copy cursor and highlight every search match instead of using the one native selection.
* [#1152](https://github.com/herdrdev/herdr-app/issues/1152): draw labels on terminal cells. It shares the cell-painting requirement with #1762 and may eventually remove related workarounds.
* [#1274](https://github.com/herdrdev/herdr-app/issues/1274): keep the native selection after `terminal.copy`. This could replace the local yank-stays patch.
* [#1343](https://github.com/herdrdev/herdr-app/issues/1343): rectangle selection for `terminal.select`. [#1675](https://github.com/herdrdev/herdr-app/pull/1675) is the open implementation for `mode: "block"`.

Overlay focus and transient modes:

* [#950](https://github.com/herdrdev/herdr-app/issues/950): forward an unhandled overlay key through normal key handling after dismissing the overlay. This is adjacent to our contextual key bindings, but it does not preserve a copy-mode session.
* [#1145](https://github.com/herdrdev/herdr-app/pull/1145): keep the selected pane's focus ring while a mod window has the keyboard. The PR is open and labeled deferred.
* [#1366](https://github.com/herdrdev/herdr-app/pull/1366): keep the pane focus ring while a popup or dialog holds the keyboard.
* [#781](https://github.com/herdrdev/herdr-app/issues/781): give the keyboard to a terminal displayed inside an overlay. This matters only if we revisit an overlay terminal design.
* [#995](https://github.com/herdrdev/herdr-app/pull/995): target and restore focus for floating terminals. Also relevant only to an overlay terminal approach.

Floating panes and geometry:

* [#315](https://github.com/herdrdev/herdr-app/issues/315): expose pane geometry through `panes()`. This is directly relevant to placing a frameless window exactly over a source pane.
* [#1535](https://github.com/herdrdev/herdr-app/issues/1535): expose rendered pane dimensions. This is the smaller API needed for size-aware pane actions.
* [#718](https://github.com/herdrdev/herdr-app/issues/718): floating panes that can be placed over a tab and docked back. A broader alternative to a custom overlay window.

Overlay coordination and keys:

* [#726](https://github.com/herdrdev/herdr-app/issues/726): list open overlays and report whether `run()` reached a listener. This could prevent stacked search dialogs and stale command assumptions.
* [#1738](https://github.com/herdrdev/herdr-app/issues/1738): include overlay ids in `herdr-app status`. This is mainly useful to scripts and the CLI.
* [#716](https://github.com/herdrdev/herdr-app/pull/716): make a mod's `keys.json` section win from the first start when competing with gpui-shell kit keys. The current `mod:copy-mode` bindings do not require it, but it is relevant to future mod key sections.

No open issue or PR covers keeping a copy-mode session alive in its source pane while focus moves to another pane. That behavior needs either a new upstream proposal or a persistent non-modal copy-session design on the mod side.

## Relevant files

* `src/nixos/packages/herdr-copy-mode.nix`
* `src/nixos/packages/herdr-copy-mode-patches/0003-ux-improvements.patch`
* `src/config/herdr-app/mods/copy-mode-search/main.js`
* `src/nixos/modules/programs/herdr.nix`
* `src/config/herdr-app/keys.json`
* `src/nixos/packages/herdr-desktop.nix`
