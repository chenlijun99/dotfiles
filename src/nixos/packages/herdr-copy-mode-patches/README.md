# Herdr copy mode patches

Upstream: https://github.com/willfish/herdr-copy-mode

Pinned revision: `3cacfbcd6743041420ea574b20de156edfd5747b`

* `0001-stay-after-yank.patch`: `y` and `Enter` copy and return to move mode instead of closing copy mode. This matches tmux's `copy-pipe` behavior.
* `0002-allow-pane-navigation.patch`: keep `alt-h/j/k/l` and the matching arrows unhandled as a fallback instead of swallowing them in the copy-mode popup.
* `0003-ux-improvements.patch`: add pane navigation and Escape actions handled by the overlay root, preserve the search mode, and return visual or line Escape to move mode; add character jumps, in-mod search and `gg`; cache bursts of text motions; update visual and line ranges with one direct selection command; handle insertion keys and visual `o`; and raise the history motion limit. It also adds the Node checks run by the package.

Drop a patch when the corresponding change lands upstream.
