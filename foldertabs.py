"""The saved links for one study browser, independent of the live inventory."""
import ctypes
import curses
import os
import re
import select
import signal
import subprocess as sp
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

from tabview import Row, clean


@dataclass(frozen=True)
class Node:
    depth: int
    label: str
    key: int | str
    choice: object = None


def tree(data, choices):
    from tabctl.project import ROW
    # Only the organizer parses destinations. Pair its validated rows with headings in file order.
    headings, result, bullets = [], [], []
    fence = ''
    for number, line in enumerate(data.decode('utf-8-sig').split('\n')):
        line = line.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = ''
        elif mark := re.match(r'`{3,}|~{3,}', line):
            fence = mark[0]
        elif heading := re.fullmatch(r'(#{1,6})\s+(.+?)(?:\s+#+)?', line):
            level = len(heading[1])
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, Node(len(headings), heading[2], number)))
        elif ROW.fullmatch(line):
            bullets.append(tuple(node for _, node in headings))
    shown = set()
    for parents, choice in zip(bullets, choices, strict=True):
        for parent in parents:
            if parent.key not in shown:
                result.append(parent)
                shown.add(parent.key)
        link = choice.link
        result.append(Node(len(parents), link.title or link.url, link.url, choice))
    return result


def visible(nodes, folded):
    depth = None
    for node in nodes:
        if depth is not None and node.depth > depth:
            continue
        yield node
        depth = node.depth if node.key in folded else None


def load(source, cwd, watch=lambda fd: None):
    scan = source.scan
    root = Path(source.root)
    if not cwd.is_relative_to(root):
        return []
    relative = cwd.relative_to(root)
    blocked = scan.validate(source.root, source.inbox, source.exclude)
    if not all(map(scan.safe, relative.parts)) or any(
            scan.canonical(str(path)) in blocked for path in (relative / scan.NAME, relative, *relative.parents)):
        return []
    folder = str(relative)
    with scan.opened(source.root) as base, scan.opened(folder, base) as fd:
        watch(fd)
        before = scan.inspect_folder(fd, folder, blocked)
        return tree(before.data, scan.rows(folder, fd, before, saved=True))


@contextmanager
def notifications(path):
    # Watch the directory, not tabs.md: saves can replace the inode or create the first file.
    libc = ctypes.CDLL(None, use_errno=True)
    events = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
    if events < 0:
        raise OSError(ctypes.get_errno(), 'inotify unavailable')

    def add(target, mask):
        if libc.inotify_add_watch(events, os.fsencode(target), mask) < 0:
            raise OSError(ctypes.get_errno(), 'cannot watch folder')

    try:
        add(path, 0x008)  # IN_CLOSE_WRITE
        yield events, lambda fd: add(f'/proc/self/fd/{fd}', 0xFCC)  # Attributes, writes, moves, creates, deletes.
    finally:
        os.close(events)


@contextmanager
def resize_events():
    # SIGWINCH alone does not interrupt a restarted select().
    read, write = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    previous = signal.set_wakeup_fd(write)
    handler = signal.signal(signal.SIGWINCH, lambda *_: None)
    try:
        yield read
    finally:
        signal.signal(signal.SIGWINCH, handler)
        signal.set_wakeup_fd(previous)
        os.close(write)
        os.close(read)


def draw(win, title, rows, folded, pos, top, message):
    height, width = win.getmaxyx()
    size = max(0, height - 2)
    top = max(0, min(max(top, pos - size + 1), pos, len(rows) - size))
    win.erase()

    def line(y, text, style=0):
        with suppress(curses.error):
            win.derwin(1, width, y, 0).addnstr(0, 0, clean(text), width - 1, style)

    line(0, title, curses.A_BOLD)
    for i, node in enumerate(rows[top:top + size], top):
        marker = '•' if node.choice else ('▸' if node.key in folded else '▾')
        style = 0 if node.choice else curses.A_BOLD
        line(i - top + 1, '  ' * node.depth + f' {marker} {node.label}', style | (curses.A_REVERSE if i == pos else 0))
    if height > 1:
        hint = ''
        if rows:
            hint = rows[pos].key if rows[pos].choice else 'Enter: fold   F6: all'
        line(height - 1, ' ' + (message or hint), curses.A_DIM if not message else curses.A_BOLD)
    win.refresh()
    return top, size


def screen(win, source, command, browser, path, owner, resize):
    curses.set_escdelay(35)
    with suppress(curses.error):
        curses.curs_set(0)
    curses.mouseinterval(0)
    curses.mousemask(curses.BUTTON1_PRESSED | curses.BUTTON4_PRESSED | curses.BUTTON5_PRESSED)
    win.nodelay(True)
    cwd, current, folded = None, None, set()
    top = 0
    while True:
        with notifications(path) as (events, watch):
            here = Path(os.fsdecode(path.read_bytes()))
            if here != cwd:
                cwd, current, top = here, None, 0
                folded.clear()
            message = ''
            try:
                nodes = load(source, cwd, watch)
            except source.errors:
                nodes, message = [], 'Check tabs.md  F5'
            count = sum(n.choice is not None for n in nodes)
            title = f' Tabs  {count}  {cwd.name}' if count else ' Tabs'
            rows = list(visible(nodes, folded))
            pos = next((i for i, n in enumerate(rows) if n.key == current), 0)
            while True:
                pos = max(0, min(pos, len(rows) - 1))
                current = rows[pos].key if rows else None
                top, size = draw(win, title, rows, folded, pos, top, message)
                try:
                    key = win.get_wch()
                except curses.error:
                    ready, _, _ = select.select([0, events, owner, resize], [], [])
                    if owner in ready:
                        return
                    if resize in ready:
                        os.read(resize, 4096)
                        width, height = os.get_terminal_size()
                        curses.resizeterm(height, width)
                    if events in ready:
                        break
                    continue
                if key == curses.KEY_F5:
                    break
                if key == curses.KEY_F6:
                    sp.run([command, 'tabs'], check=False)
                elif key == '\x1b':
                    sp.run(['tmux', 'select-pane', '-t', browser], check=False)
                if not rows or not size:
                    continue
                if key == curses.KEY_MOUSE:
                    _, _, y, _, state = curses.getmouse()
                    if state & (curses.BUTTON4_PRESSED | curses.BUTTON5_PRESSED):
                        key = curses.KEY_UP if state & curses.BUTTON4_PRESSED else curses.KEY_DOWN
                    elif state & curses.BUTTON1_PRESSED and 1 <= y <= size and top + y <= len(rows):
                        pos, key = top + y - 1, curses.KEY_ENTER
                message = ''
                node = rows[pos]
                if key in (curses.KEY_UP, curses.KEY_DOWN, curses.KEY_PPAGE, curses.KEY_NPAGE):
                    pos += {curses.KEY_UP: -1, curses.KEY_DOWN: 1, curses.KEY_PPAGE: -size, curses.KEY_NPAGE: size}[key]
                elif key == curses.KEY_LEFT and (node.choice or node.key in folded):
                    while pos and rows[pos].depth >= node.depth and node.depth:
                        pos -= 1
                elif key in ('\n', '\r', curses.KEY_ENTER, curses.KEY_LEFT, curses.KEY_RIGHT):
                    if not node.choice:
                        if key == curses.KEY_LEFT or (key != curses.KEY_RIGHT and node.key not in folded):
                            folded.add(node.key)
                        else:
                            folded.discard(node.key)
                        rows = list(visible(nodes, folded))
                    elif key != curses.KEY_RIGHT:
                        row = Row(node.key, None, (node.choice,))
                        message = source.activate(row, still_here=lambda here=cwd: path.read_bytes() == os.fsencode(here))


def run(source, command):
    browser, pid, fd = os.environ['DOCVIEW_YAZI'].split(':')
    path = Path(f'/proc/{int(pid)}/fd/{int(fd)}')
    with suppress(ProcessLookupError, FileNotFoundError, KeyboardInterrupt):
        owner = os.pidfd_open(int(pid))
        try:
            with resize_events() as resize:
                curses.wrapper(screen, source, command, browser, path, owner, resize)
        finally:
            os.close(owner)
