"""Exercise the real tmux layout without connecting to an existing server."""
import os
import select
import shutil
import subprocess as sp
import tempfile
import time
import unittest
from pathlib import Path

DOCVIEW = Path(__file__).resolve().parents[1] / 'docview'


@unittest.skipUnless(all(shutil.which(t) for t in ('tmux', 'yazi', 'nvim', 'file')), 'needs tmux, yazi, nvim and file')
class WindowTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name)
        self.socket = self.home / 'socket'
        self.env = {'HOME': str(self.home), 'PATH': f'{DOCVIEW.parent}:{os.environ["PATH"]}',
                    'TERM': 'xterm-256color', 'SHELL': '/bin/sh', 'LANG': 'C.UTF-8',
                    'XDG_RUNTIME_DIR': str(self.home), 'TMPDIR': str(self.home)}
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

    def wait_for(self, check):
        for _ in range(100):
            if check():
                return
            time.sleep(0.04)
        self.fail(self.tmux('list-panes') + '\n' + '\n'.join(
            self.tmux('capture-pane', '-p', '-t', pane[0]) for pane in self.rows()))

    @unittest.skipUnless(os.getenv('DOCVIEW_TABCTL'), 'needs a project picker checkout')
    def test_folder_tabs(self):
        config = self.home / '.config/docview/config.toml'
        config.parent.mkdir(parents=True)
        root = self.home / 'Notes'
        course = root / 'Robotics #1;'
        lab = course / 'Lab'
        lab.mkdir(parents=True)
        config.write_text(f'''[tabs]
checkout = "{os.environ['DOCVIEW_TABCTL']}"
root = "{root}"
inbox = "Inbox"
exclude = ["Private"]
''')
        (course / 'tabs.md').write_text('## Reading\n- [Kinematics](<https://example.org/one>)\n')
        (course / 'notes.txt').write_text('course notes')
        self.invoke('study', course)
        self.wait_for(lambda: len(self.rows()) == 2)
        files, tabs = [r[0] for r in self.rows()]

        def content():
            return self.tmux('capture-pane', '-p', '-t', tabs)

        def send(pane, *keys):
            self.tmux('send-keys', '-t', pane, *keys)

        self.wait_for(lambda: 'Kinematics' in content())
        self.assertIn('Reading', content())
        self.assertEqual(self.rows()[0][2], '1')
        self.tmux('select-pane', '-t', tabs)
        send(tabs, 'F6')
        self.wait_for(lambda: 'Kinematics' in self.tmux('capture-pane', '-p') and
                      'Firefox offline' in self.tmux('capture-pane', '-p'))
        self.tmux('send-keys', 'Escape')
        self.wait_for(lambda: self.tmux('display', '-p', '#{pane_id}') == tabs)
        send(tabs, 'Escape')
        self.wait_for(lambda: self.rows()[0][2] == '1')
        send(tabs, 'Enter')
        self.wait_for(lambda: 'Kinematics' not in content())
        send(tabs, 'Right')
        self.wait_for(lambda: 'Kinematics' in content())
        send(files, 'Home', 'Right')
        self.wait_for(lambda: content() == 'Tabs')
        (lab / 'tabs.md').write_text('- [Motors](https://example.org/two)\n')
        self.wait_for(lambda: 'Motors' in content())
        self.assertNotIn('Kinematics', content())
        updated = lab / 'updated.md'
        updated.write_text('## Drives\n- [Wheels](https://example.org/three)\n')
        updated.replace(lab / 'tabs.md')
        self.wait_for(lambda: 'Wheels' in content() and 'Motors' not in content())
        (lab / 'tabs.md').unlink()
        self.wait_for(lambda: content() == 'Tabs')
        send(files, 'Left')
        self.wait_for(lambda: 'Kinematics' in content())
        send(files, 'Home', 'Down', 'Enter')
        self.wait_for(lambda: len(self.rows()) == 3 and self.rows()[0][-1] == files)
        doc, upper, lower = self.rows()
        self.assertEqual((upper[0], lower[0]), (files, tabs))
        self.assertEqual((upper[1], lower[1]), ('29', '29'))
        self.assertEqual(self.tmux('display', '-p', '-t', doc[0], '#{pane_height}'), '40')
        self.wait_for(lambda: 'Kinematics' in content())
        send(files, 'Enter')
        self.wait_for(lambda: len(self.rows()) == 4 and self.rows()[1][-1] == files)
        self.assertEqual(self.rows()[2:], [upper, lower])
        self.tmux('kill-pane', '-t', self.rows()[1][0])
        self.tmux('kill-pane', '-t', doc[0])
        self.wait_for(lambda: self.rows()[1][1] == '150')
        send(files, 'Home', 'Right')
        self.wait_for(lambda: content() == 'Tabs')
        # Detached Yazi can take several seconds to complete terminal shutdown.
        owner = os.pidfd_open(int(self.tmux('display', '-p', '-t', files, '#{pane_pid}')))
        try:
            send(files, 'q')
            self.assertTrue(select.select([owner], [], [], 12)[0], 'Yazi did not quit')
        finally:
            os.close(owner)
        self.wait_for(lambda: self.tmux('display', '-p', '#{window_name}') == 'keep')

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
