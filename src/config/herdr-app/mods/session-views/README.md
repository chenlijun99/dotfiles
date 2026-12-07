# Session views

One session tab has three named views:

* `alt-m`: main. This is the tab's original pane. It can run a shell or an agent.
* `alt-n`: Neovim, in the main view's folder.
* `alt-s`: shell, in the main view's folder.

The keys select a view. They do not toggle a generic zoom.

The first use of a companion starts a kept `herdr-core` terminal with the
`herdr.view` label, gives it a pane, and remembers it per tab. Later presses
reuse it. If the main view is still a shell, `alt-s` focuses main instead of
starting a second shell.

The mod keeps the pane arrangement and zooms the selected pane. The role map
is in `shared.json` under `session-views.roles`. The floating 0x0 block in the
`personal` layout keeps the controller loaded.
