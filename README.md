# docview

Open any file from [Yazi](https://github.com/sxyazi/yazi) in the reader picked for its type. Inside a Herdr pane the reader opens in a new pane beside Yazi; outside Herdr it takes Yazi's terminal until you quit it.

## How it works

- Enter on a file in Yazi runs `docview open FILE`. Enter on a folder goes into it.
- `docview` picks the reader by the file's extension, then by its MIME type for text.
- **In Herdr:** the first reader takes half of Yazi's pane (beside it when the pane is wide, else below), and later files split those readers. Other panes in the tab are never split: `docview` remembers which panes it opened for each Yazi. Focus stays in Yazi, so several files open in a row.
- **Outside Herdr:** the reader runs in Yazi's terminal; quitting it returns to Yazi.
- **No reader, or the reader isn't installed:** the system's default app (`xdg-open`). Meshes over 5 million triangles open in [f3d](https://github.com/f3d-app/f3d)'s window.
- `docview study FOLDER` opens a Herdr tab with Yazi in one narrow column on the right and each document to its left.

## Readers

| File | Reader |
|---|---|
| PDF | Farleaf |
| Markdown | Ada, else Neovim |
| PNG, JPEG, GIF, WebP, BMP, TIFF, AVIF | qpic |
| SVG | shw |
| CSV, TSV, XLSX, XLS | datui |
| Word, ODT, RTF | LibreOffice converts it to a PDF with comments in the margin, then Farleaf |
| PowerPoint, ODP | LibreOffice converts it to notes pages (each slide above its notes), then Farleaf |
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
docview study [FOLDER]  new Herdr tab with a narrow Yazi browser in FOLDER
docview open FILE...    called by Yazi: open each file in its reader
docview convert FILE    print the reader or desktop app and the file it would open, converting first if needed
```

## Install

Needs Python 3.11 or later and Yazi; Herdr for panes; and the readers you want. Word and PowerPoint need LibreOffice. CAD files need FreeCAD, Bubblewrap and systemd. Fusion files need f3d2step. Pictures of models need f3d. HTML and notebooks need Nyala and a Chromium-based browser for it to drive; notebooks also need a running JupyterLab. Video needs mpv.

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

And in `~/.config/yazi/keymap.toml`, so Enter steps aside for a reader outside Herdr:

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

## Safety

- The file's path reaches the reader as an environment value, never as typed shell text, and the reader runs without Herdr's variables.
- Word and PowerPoint open read-only, with macros never run and links not updated.
- CAD converters (FreeCAD, f3d2step, f3d) run in Bubblewrap with no network, an empty home, the source read-only and only their output folder writable, inside a systemd scope capped at 8 GiB.
- Converted files go to `$XDG_RUNTIME_DIR/docview/`, cleared at logout, and are reused while newer than the source.

## License

MIT; see [LICENSE](LICENSE).
