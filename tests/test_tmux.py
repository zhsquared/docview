"""Exercise the real tmux layout without connecting to an existing server."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import time
import unittest


DOCVIEW = Path(__file__).resolve().parents[1] / 'docview'


@unittest.skipUnless(all(shutil.which(t) for t in ('tmux', 'yazi', 'nvim', 'file')), 'needs tmux, yazi, nvim and file')
class WindowTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name)
        self.socket = self.home / 'socket'
        self.env = dict(HOME=str(self.home), PATH=f'{DOCVIEW.parent}:{os.environ["PATH"]}',
                        TERM='xterm-256color', SHELL='/bin/sh', LANG='C.UTF-8',
                        XDG_RUNTIME_DIR=str(self.home), TMPDIR=str(self.home))
        self.tmux('new-session', '-d', '-x', '150', '-y', '40', '-s', 'test', '-n', 'keep', 'sleep', '60')
        self.addCleanup(self.tmux, 'kill-server', check=False)
        self.env.update(TMUX=f'{self.socket},0,0', TMUX_PANE=self.tmux('display', '-p', '#{pane_id}'))

    def tmux(self, *args, check=True):
        return sp.run(['tmux', '-S', self.socket, '-f', '/dev/null', *args], cwd=self.home, env=self.env,
                      check=check, timeout=5, capture_output=True, text=True).stdout.strip()

    def invoke(self, *args):
        sp.run([DOCVIEW, *args], cwd=self.home, env=self.env, check=True, timeout=10)

    def rows(self):
        output = self.tmux('list-panes', '-F', '#{pane_id} #{pane_width} #{pane_active} #{@docview_owner}')
        return [line.split() for line in output.splitlines()]

    def test_study(self):
        folder = self.home / 'Study #1;'
        folder.mkdir()
        file = folder / "notes '$(touch BAD)' ;"
        file.write_text('literal filename\n')
        self.invoke('study', folder)
        self.assertEqual(self.tmux('display', '-p', '#{pane_current_path}'), str(folder))
        self.assertEqual(self.tmux('display', '-p', '#{session_windows}'), '2')
        browser = self.tmux('display', '-p', '#{pane_id}')
        self.env.update(TMUX_PANE=browser, DOCVIEW='1')
        self.invoke('open', file)
        doc, files = self.rows()
        self.assertEqual(files, [browser, '29', '1'])
        self.assertEqual(doc[1:], ['120', '0', browser])
        for _ in range(50):
            if 'literal filename' in self.tmux('capture-pane', '-p', '-t', doc[0]):
                break
            time.sleep(0.05)
        else:
            self.fail('Neovim did not show the literal file')
        self.assertFalse((folder / 'BAD').exists())
        self.assertFalse((self.home / 'BAD').exists())
        self.invoke('open', file, file)
        self.assertEqual(self.rows()[-1], files)
        for row in self.rows()[:-1]:
            self.assertEqual(row[-1], browser)
            self.tmux('kill-pane', '-t', row[0])
        self.assertEqual(self.rows(), [[browser, '150', '1']])
        self.assertEqual(self.tmux('list-panes', '-t', 'test:keep', '-F', '#{pane_width}'), '150')

    def test_ordinary_window(self):
        other = self.tmux('split-window', '-hdP', '-F', '#{pane_id}', 'sleep', '60')
        width = self.tmux('display', '-p', '-t', other, '#{pane_width}')
        file = self.home / 'item.txt'
        file.write_text('hello\n')
        self.invoke('open', file)
        self.assertEqual(len(self.rows()), 3)
        self.assertEqual(self.tmux('display', '-p', '-t', other, '#{pane_width}'), width)
        self.assertEqual(self.tmux('display', '-p', '#{pane_id}'), self.env['TMUX_PANE'])


if __name__ == '__main__':
    unittest.main()
