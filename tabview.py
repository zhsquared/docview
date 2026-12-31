"""A tmux view over the organizer's Firefox and Markdown sources."""
import curses
import os
import subprocess as sp
import sys
import time
from collections import defaultdict
from contextlib import suppress
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import SimpleNamespace


def connect(config):
    try:
        src = Path(config['checkout']).expanduser() / 'src'
        exclude = config['exclude']
        if not src.is_absolute() or not (src / 'tabctl/project_scan.py').is_file():
            raise ValueError
        if not isinstance(exclude, list) or not all(isinstance(p, str) for p in exclude):
            raise ValueError
        sys.path.insert(0, str(src))
        from tabctl import client, project_cli, project_picker, project_scan
        os.environ.pop('TABCTL_INSTANCE', None)
        os.environ['TABCTL_INBOX'] = config['inbox']
        options = SimpleNamespace(root=config['root'], exclude=exclude, instance=None)
        root, inbox, socket = project_picker.settings(options)
        return Source(root, inbox, exclude, project_scan, project_cli, client.TabctlError,
                      partial(client.send_request, socket, timeout=2))
    except (ImportError, KeyError, AttributeError, TypeError, ValueError, OSError):
        sys.exit('Check [tabs] in docview/config.toml, the project picker checkout and XDG_RUNTIME_DIR.')


def clean(text):
    return ''.join(c if c.isprintable() else ' ' for c in text) if isinstance(text, str) else ''


@dataclass(frozen=True)
class Row:
    url: str
    tab: object
    saved: tuple

    @property
    def key(self):
        return self.url, self.tab.id if self.tab else None

    @property
    def state(self):
        if not self.tab:
            return 'Saved'
        return 'Both' if self.saved else 'Open'

    @property
    def folders(self):
        return ' | '.join(choice.folder for choice in self.saved)

    @property
    def label(self):
        if not self.tab:
            return clean(self.saved[0].link.title) or self.url
        active = '*' if self.tab.active else ' '
        return f'{active} W{self.tab.window_id}:{self.tab.id}  {clean(self.tab.title) or self.url}'

    def matches(self, query):
        text = ' '.join([self.label, self.url, self.folders, self.state,
                         *(clean(choice.link.title) for choice in self.saved)]).casefold()
        return all(word in text for word in query.casefold().split())


def inventory(view, choices):
    saved = defaultdict(list)
    for choice in choices:
        saved[choice.link.url].append(choice)
    opened = set()
    if view:
        normal = {w.id for w in view.windows if w.incognito is False}
        for tab in view.tabs:
            if tab.window_id in normal:
                opened.add(tab.url)
                yield Row(tab.url, tab, tuple(saved.get(tab.url, ())))
    for url, places in saved.items():
        if url not in opened:
            yield Row(url, None, tuple(places))


class Source:
    def __init__(self, root, inbox, exclude, scan, api, error, ask):
        self.root, self.inbox, self.exclude = root, inbox, exclude
        self.scan, self.api, self.ask = scan, api, ask
        self.errors = (error, OSError, ValueError, TypeError, KeyError, AttributeError)
        self.marker = Path(os.environ['XDG_RUNTIME_DIR']) / 'tabctl-saved'
        self.version = self.choices = None
        self.notice = ''

    def refresh(self, force=False):
        version = None
        with suppress(OSError):
            version = self.marker.lstat().st_ctime_ns
        if force or self.choices is None or version != self.version:
            self.version = version
            try:
                self.choices, skipped = self.scan.discover(self.root, self.inbox, self.exclude, saved=True)
                self.notice = 'Some folders skipped' if skipped else ''
            except self.errors:
                self.choices, self.notice = [], 'Saved links unavailable'
        try:
            view = self.api.read_listing(self.ask)
        except self.errors:
            view = None
        status = 'Firefox live' if view else 'Firefox offline: open state unknown'
        return list(inventory(view, self.choices)), '   '.join(filter(None, (status, self.notice)))

    def activate(self, row, *, still_here=None):
        try:
            self.api.Link('', row.url)
        except ValueError:
            return 'View only: select this tab in Firefox.'
        try:
            view = self.api.read_listing(self.ask)
        except self.errors:
            return 'Firefox unavailable'
        try:
            normal = {w.id for w in view.windows if w.incognito is False}
            if not normal or len(normal) != len(view.windows) or any(t.window_id not in normal for t in view.tabs):
                return 'Need normal Firefox windows only.'
            old = self.api.reusable(view, row.url)
            if row.tab:
                # The extension targets a URL, not a tab ID. Never guess among copies.
                if not old or (old.id, old.window_id) != (row.tab.id, row.tab.window_id):
                    return 'Changed or ambiguous: select the copy in Firefox.'
            else:
                if any(t.url == row.url for t in view.tabs):
                    if still_here is None:
                        return 'Already open. Refresh and select the live copy.'
                    if not old:
                        return 'Multiple matches. Use Firefox.'
                choice = row.saved[0]
                with self.scan.current(self.root, choice) as (_, before):
                    self.scan.confirm(self.root, choice, before)
                if still_here is not None and not still_here():
                    return 'Folder changed'
        except self.errors:
            return 'Source changed or unavailable. Press F5.'
        try:
            reply = self.ask('open', {'url': row.url, 'newTab': old is None})
            ident, window = self.api.check_reply(reply, old, view)
            deadline = time.monotonic() + self.api.LOAD_TIMEOUT
            while True:
                check = self.api.read_listing(self.ask)
                active = [t for t in check.tabs if t.active and t.window_id == window]
                if (len(active) != 1 or active[0].id != ident or
                        not any(w.id == window and w.incognito is False for w in check.windows)):
                    break
                if active[0].url == row.url:
                    return 'Selected in Firefox' if old else 'Opened in Firefox'
                if active[0].url not in ('', 'about:blank') or time.monotonic() >= deadline:
                    break
                time.sleep(0.08)
        except self.errors:
            pass
        return 'Not confirmed. Inspect Firefox before retrying.'


def visible(pane):
    info = sp.check_output(['tmux', 'display-message', '-p', '-t', pane,
                            '#{window_active} #{session_attached}'], timeout=2).split()
    return len(info) == 2 and info[0] == b'1' and info[1] != b'0'


def screen(win, source, pane):
    curses.set_escdelay(35)
    with suppress(curses.error):
        curses.curs_set(0)
        curses.mousemask(curses.ALL_MOUSE_EVENTS)
    query = status = message = ''
    rows = []
    pos = top = offset = 0
    due = 0
    force = True
    with suppress(curses.error):
        win.addstr(0, 0, ' Loading tabs...'[:max(0, win.getmaxyx()[1] - 1)])
    win.refresh()
    while True:
        height, width = win.getmaxyx()
        size = max(1, height - 6)
        if time.monotonic() >= due:
            if force or visible(pane):
                current = rows[pos] if rows else None
                data, status = source.refresh(force)
                rows = [row for row in data if row.matches(query)]
                if current:
                    match = next((i for i, r in enumerate(rows) if r.key == current.key), None)
                    if match is None:
                        match = next((i for i, r in enumerate(rows) if r.url == current.url), None)
                        if not message:
                            message = 'List changed. Check selection before Enter.'
                    pos = match if match is not None else 0
                force = False
            due = time.monotonic() + 2
        pos = max(0, min(pos, len(rows) - 1))
        top = max(0, min(max(top, pos - size + 1), pos, len(rows) - size))
        win.erase()

        def line(y, text, style=0, limit=width - 1):
            with suppress(curses.error):
                # A wide glyph must not wrap into another tab's row.
                win.derwin(1, limit + 1, y, 0).addnstr(0, 0, clean(text), max(0, limit), style)

        line(0, f' Tabs  {pos + 1 if rows else 0}/{len(rows)}   {status}', curses.A_BOLD)
        line(1, ' Find: ' + query + '_')
        if height >= 7:
            for i, row in enumerate(rows[top:top + size], top):
                tag = f'[{row.state}]'
                text = f' {tag:<7} {row.label}    {row.folders}'
                line(i - top + 2, text, curses.A_REVERSE if i == pos else 0)
            if rows:
                url, folders = rows[pos].url, rows[pos].folders or 'No saved location listed'
                offset = min(offset, max(0, max(len(url), len(folders)) - 1))
                line(height - 4, ('<' if offset else ' ') + url[offset:], curses.A_BOLD)
                line(height - 3, ' ' + folders[offset:])
            else:
                line(2, ' No matches' if query else ' No tabs listed')
            line(height - 2, ' ' + (message or '* active   Type to filter   Left/Right scroll details'))
            line(height - 1, ' Up/Down or click   Enter select/open   F5 refresh   Esc clear/exit', curses.A_REVERSE)
        else:
            line(2, ' Enlarge pane or Esc to exit')
        win.timeout(max(1, int(1000 * (due - time.monotonic()))))
        try:
            key = win.get_wch()
        except curses.error:
            continue
        if key == '\x1b' and not query:
            return
        if key in (curses.KEY_LEFT, curses.KEY_RIGHT):
            step = max(1, width // 2)
            offset = max(0, offset + (step if key == curses.KEY_RIGHT else -step))
            continue
        offset = 0
        if key == curses.KEY_F5:
            due, force, message = 0, True, ''
        elif key in (curses.KEY_UP, curses.KEY_DOWN, curses.KEY_NPAGE, curses.KEY_PPAGE):
            pos += {curses.KEY_UP: -1, curses.KEY_DOWN: 1, curses.KEY_NPAGE: size, curses.KEY_PPAGE: -size}[key]
            message = ''
        elif key == curses.KEY_MOUSE and height >= 7:
            with suppress(curses.error):
                _, _, y, _, state = curses.getmouse()
                if state & (curses.BUTTON4_PRESSED | curses.BUTTON5_PRESSED):
                    pos += -3 if state & curses.BUTTON4_PRESSED else 3
                elif 2 <= y < size + 2 and top + y - 2 < len(rows):
                    pos = top + y - 2
                    if state & curses.BUTTON1_DOUBLE_CLICKED:
                        message, due = source.activate(rows[pos]), 0
        elif key in ('\n', '\r', curses.KEY_ENTER) and rows and height >= 7:
            message, due = source.activate(rows[pos]), 0
        elif key in ('\x1b', '\x7f', '\b', curses.KEY_BACKSPACE) or (isinstance(key, str) and key.isprintable()):
            if key == '\x1b':
                query = ''
            elif key in ('\x7f', '\b', curses.KEY_BACKSPACE):
                query = query[:-1]
            else:
                query += key
            rows = [row for row in data if row.matches(query)]
            pos, top, message = 0, 0, ''


def run(source):
    pane = os.environ['TMUX_PANE']
    sp.run(['tmux', 'set-option', '-p', '-t', pane, '@docview_tabs', '1'], check=True, timeout=2)
    with suppress(KeyboardInterrupt):
        curses.wrapper(screen, source, pane)
