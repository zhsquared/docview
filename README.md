# docview

Run `docview` in a terminal to browse the current folder in [Yazi](https://github.com/sxyazi/yazi). Press Enter to open a document in a tmux pane. Use `docview ~/Documents` to start in another folder.

## How it works

- Enter on a file in Yazi runs `docview open FILE`. Enter on a folder goes into it.
- `docview` picks the reader by the file's extension, then by its MIME type for text.
- **In a study window:** `docview` starts a new session on the `docview` tmux socket. Inside tmux it creates a window in the current session instead. The first reader takes the left 80% of the window. Focus stays in the file browser on the right. Each additional file splits the largest reader belonging to that browser. Click a pane to use it with tmux mouse mode on.
- **In ordinary Yazi inside tmux or Herdr:** the first reader takes half the browser pane, beside it when wide and below it when tall. Further files split its readers, not unrelated panes.
- **In ordinary Yazi without a multiplexer:** the reader runs in Yazi's terminal; quitting it returns to Yazi.
- **No reader, or the reader isn't installed:** the system's default app (`xdg-open`). Meshes over 5 million triangles open in [f3d](https://github.com/f3d-app/f3d)'s window.

## Readers

| File | Reader |
|---|---|
| PDF | Yazi and Poppler in tmux, Farleaf elsewhere |
| Markdown | Ada, else Neovim |
| PNG, JPEG, GIF, WebP, BMP, TIFF, AVIF | shw in tmux when available, otherwise qpic |
| SVG | shw |
| CSV, TSV, XLSX, XLS | datui |
| Word, ODT, RTF | LibreOffice converts it to a PDF with comments in the margin, then the PDF reader |
| PowerPoint, ODP | LibreOffice converts it to notes pages (each slide above its notes), then the PDF reader |
| STL, PLY, GLB, Draco, a text OBJ | [meshtui](https://github.com/madsendennis/meshtui) |
| STEP, IGES, BREP, FreeCAD, 3MF | FreeCAD meshes it, then meshtui; f3d's picture in qpic if that fails |
| Fusion (`.f3d`) | [f3d2step](https://github.com/J-W-Smith/f3d2step)'s STEP, FreeCAD's mesh, then meshtui; Fusion's own preview picture if that fails |
| AMF, DXF | f3d's picture in qpic |
| HTML | [Nyala](https://github.com/wimpysworld/nyala), a Chromium browser drawn in the terminal |
| Jupyter notebooks | Nyala, on the notebook's page in a running JupyterLab whose root holds it, to edit and run it; else Neovim |
| MP4, MOV, MKV, WebM, AVI and other video | [mpv](https://mpv.io) in its own window, with hardware decoding: terminal graphics are too slow for video in a Herdr pane |
| Other text | Neovim |

To add a reader: put the extension in `KIND` and the command in `READERS` at the top of `docview`, then check it with `docview convert FILE`.

## Commands

```text
docview [FOLDER]        new tmux session, or a new window inside tmux
docview study [FOLDER]  same, with an explicit subcommand
docview tabs            open the tabs window, or select it in the current session
docview tabs --check    validate settings without listing tabs or project files
docview open FILE...    called by Yazi: open each file in its reader
docview convert FILE    print the reader or desktop app and the file it would open, converting first if needed
```

## Install

Needs Python 3.11 or later, Yazi, tmux for study windows, and the readers you want. Word and PowerPoint need LibreOffice. CAD files need FreeCAD, Bubblewrap and systemd. Fusion files need f3d2step. Pictures of models need f3d. HTML and notebooks need Nyala and a Chromium-based browser for it to drive; notebooks also need a running JupyterLab. Video needs mpv.

For PDFs in tmux, use a Kitty graphics terminal such as Ghostty with `set -g allow-passthrough on` and `set -g mouse on` in your tmux config. Install Poppler's `pdftoppm`. Farleaf does not support tmux. The bundled Yazi layout displays one page at a time: PageDown or Down for next, PageUp or Up for previous, and `q` to close. It does not provide Farleaf's text search or outline.

```sh
git clone https://github.com/zhsquared/docview.git
ln -s "$PWD/docview/docview" ~/.local/bin/docview
mkdir -p ~/.config/yazi/plugins
ln -s "$PWD/docview/yazi/plugins/docview.yazi" ~/.config/yazi/plugins/docview.yazi
```

Then route Yazi's opening through it. In `~/.config/yazi/yazi.toml`:

```toml
[opener]
docview = [
	{ run = "docview open %s", desc = "Open with docview", for = "unix" },
]

[open]
prepend_rules = [
	{ url = "*", use = [ "docview", "open", "reveal" ] },
]
```

And in `~/.config/yazi/keymap.toml`, so Enter steps aside for an inline reader:

```toml
[[mgr.prepend_keymap]]
on = "<Enter>"
run = "plugin docview"
desc = "Enter the folder, or open the files with docview"
```

## Settings

`~/.config/docview/config.toml`:

```toml
# f3d2step has no install of its own; point at its script.
f3d2step = "~/path/to/f3d2step.py"
```

## Firefox tabs (optional, Linux)

### Folder tabs

With `[tabs]` configured, `docview FOLDER` splits the study sidebar in half: Yazi above, Tabs below. Enter a directory to see just its `tabs.md`. Hovering over another folder does not switch the list. A folder without saved links leaves the pane empty. Opening a document keeps both halves on the right.

Use Markdown headings for collapsible groups. Links without headings work too:

```md
## Reading
- [Course notes](https://example.org/notes)
### Lab
- [Motor data](https://example.org/motors#specs)
```

Click once or press Enter to toggle a heading or open a link in Firefox. An unambiguous open copy is selected instead. Use arrows, PageUp/PageDown or the wheel to navigate. Left folds or moves to the parent, Right expands. Esc returns to Yazi. F5 reloads the folder. Enter on the `tabs.md` file in Yazi still opens the Markdown reader.

The bundled study configuration reports directory and tab changes in memory. The pane watches only that directory for edits and replacement files. It contacts Firefox only on activation and exits with Yazi. It uses Linux `/proc`, memfd, pidfd and inotify. Ordinary Yazi is unchanged.

### All tabs

Press F6 in either half of the study sidebar or run `docview tabs`. Type to filter by title, address, status or folder. Up/Down, PageUp/PageDown, click or scroll to select. Left/Right scroll the details. Enter or double-click selects the exact Firefox tab or reopens a saved link. Esc clears the search, then closes the window. F5 rereads both sources.

Open means a Firefox copy, Saved a project link, Both an exact match. Copies have separate window and tab IDs; `*` marks the selected tab in its window. Private and unknown windows are omitted. If Firefox disconnects, saved links remain searchable but open state is unknown. The view does not close tabs or edit files. Only HTTP(S) links are actionable. For ambiguous copies, use Firefox directly. Selecting a tab does not guarantee the desktop raises Firefox.

### Setup

Use a trusted Tab Organizer checkout with `tabctl.project_picker` and `tabctl.project_scan`, its Firefox extension and the default native host. The released host alone does not supply the picker modules. Put the same paths and exclusions as the organizer in `~/.config/docview/config.toml`:

```toml
[tabs]
checkout = "/path/to/tab-organizer"
root = "/path/to/notes"
inbox = "Inbox"
exclude = ["Private", "Archive/Restricted"]
```

Only the all-tabs window checks tmux visibility every two seconds and reads Firefox while active and attached. It scans saved links on entry, on F5 or when a successful picker save replaces the empty `$XDG_RUNTIME_DIR/tabctl-saved` marker. Use F5 for outside edits or older pickers. No background service or persistent index. `DOCVIEW_TABCTL=/path/to/tab-organizer python3 -B -m unittest discover -s tests -v` runs the inventory, folder and tmux integration checks. Use a temporary directory without dot-hidden ancestors for the organizer tests.

## Safety

- The file's path reaches the reader as an environment value, never as typed shell text, and the reader runs without Herdr's variables.
- Word and PowerPoint open read-only, with macros never run and links not updated.
- CAD converters (FreeCAD, f3d2step, f3d) run in Bubblewrap with no network, an empty home, the source read-only and only their output folder writable, inside a systemd scope capped at 8 GiB.
- Converted files go to `$XDG_RUNTIME_DIR/docview/`, cleared at logout, and are reused while newer than the source.

## Check the layout

`python3 -B tests/test_tmux.py` uses a disposable tmux server with Yazi and Neovim. It tests pane ownership and file opening, not graphics. In Ghostty, run `docview`, open a PDF, turn a page, then open a Markdown file beside it. Check that the PDF stays visible and that the browser keeps its width.

## License

MIT; see [LICENSE](LICENSE).
