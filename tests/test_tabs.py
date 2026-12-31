"""Check the inventory without reading a browser profile or personal notes."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Record
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import foldertabs
import tabview

URL = 'https://example.org/read?edition=1#part'


def tab(ident, url=URL, window=1):
    return Record(id=ident, url=url, title='Draft', active=True, window_id=window)


def listing(*tabs):
    return Record(windows=[Record(id=1, incognito=False), Record(id=2, incognito=True)], tabs=tabs)


def saved(folder, url=URL):
    return Record(folder=folder, link=Record(title='Reading', url=url))


class Inventory(unittest.TestCase):
    def test_open_copies_and_multiple_locations(self):
        data = listing(tab(1), tab(2), tab(3, URL + '2'))
        rows = list(tabview.inventory(data, [saved('Inbox'), saved('Physics')]))
        self.assertEqual([r.state for r in rows], ['Both', 'Both', 'Open'])
        self.assertNotEqual(rows[0].key, rows[1].key)
        self.assertTrue(rows[0].matches('physics reading DRAFT #part'))
        self.assertFalse(rows[2].matches('physics'))
        self.assertEqual(rows[0].folders, 'Inbox | Physics')

    def test_unknown_and_private_windows(self):
        data = listing(tab(1, window=2), tab(2, window=3))
        self.assertEqual(list(tabview.inventory(data, [])), [])
        row, = tabview.inventory(data, [saved('Inbox')])
        self.assertEqual(row.state, 'Saved')
        self.assertNotIn('Draft', row.label)

    def test_exact_query_fragment_and_control_characters(self):
        data = listing(tab(1), tab(2, URL.replace('1', '2')))
        data.tabs[0].title = 'Hi\x1b[2J\n\u202etest'
        rows = list(tabview.inventory(data, [saved('Inbox', URL.split('#')[0])]))
        self.assertEqual([r.state for r in rows], ['Open', 'Open', 'Saved'])
        self.assertTrue(rows[0].label.isprintable())
        self.assertFalse(rows[0].matches('edition=2'))

    def test_config_required(self):
        with self.assertRaises(SystemExit):
            tabview.connect({})


@unittest.skipUnless(os.getenv('DOCVIEW_TABCTL'), 'set DOCVIEW_TABCTL to a project picker checkout')
class Organizer(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=scratch.name))
        self.source = tabview.connect({'root': scratch.name, 'inbox': 'Inbox', 'exclude': ['Skip'],
                                       'checkout': os.environ['DOCVIEW_TABCTL']})
        for name in ('Inbox', 'Skip'):
            folder = self.root / name
            folder.mkdir()
            (folder / 'tabs.md').write_text(f'- [{name}](<{URL}>)\n')
        (self.root / 'Alias').symlink_to(self.root / 'Skip')

    def test_offline_exclusions_cache_and_signal(self):
        rows, status = self.source.refresh()
        self.assertIn('unknown', status)
        self.assertEqual([r.folders for r in rows], ['Inbox'])
        (self.root / 'Inbox/tabs.md').unlink()
        self.assertEqual(self.source.refresh()[0], rows)
        self.source.marker.touch()
        self.assertEqual(self.source.refresh()[0], [])

    def test_folder_tree(self):
        folder = self.root / 'Inbox'
        (folder / 'tabs.md').write_text(f'''- [One](<{URL}>)
## Reading
```md
## Example
- [Not a link](https://example.org/ignored)
```
### References
- [Two](https://example.org/2)
## Empty
## Reading
- [Three](https://example.org/3)
''')
        with patch.object(self.source.scan, 'discover') as discover, patch.object(self.source, 'ask') as ask:
            nodes = foldertabs.load(self.source, folder)
            self.assertEqual([n.label for n in nodes], ['One', 'Reading', 'References', 'Two', 'Reading', 'Three'])
            self.assertEqual([n.depth for n in nodes], [0, 0, 1, 2, 0, 1])
            self.assertEqual(nodes[0].key, URL)
            self.assertEqual(list(foldertabs.visible(nodes, {nodes[1].key})), nodes[:2] + nodes[4:])
            self.assertFalse(foldertabs.load(self.source, self.root))
            ask.assert_not_called()
            discover.assert_not_called()

    def test_skip_before_descent_and_refuse_conflicts(self):
        with patch.object(self.source.scan, 'opened') as opened:
            for path in ('Skip', 'SKIP/Child', '.Hidden', 'Code.repo', '../outside'):
                self.assertFalse(foldertabs.load(self.source, self.root / path))
            self.assertFalse(foldertabs.load(self.source, self.root.parent))
            opened.assert_not_called()
        with self.assertRaises(OSError):
            foldertabs.load(self.source, self.root / 'Alias')
        (self.root / 'Inbox/tabs.sync-conflict-x.md').touch()
        with self.assertRaises(ValueError):
            foldertabs.load(self.source, self.root / 'Inbox')

    def test_folder_click_rechecks_current_directory_and_file(self):
        node, = foldertabs.load(self.source, self.root / 'Inbox')
        row = tabview.Row(node.key, None, (node.choice,))
        view = listing(tab(1))
        view.windows.pop()
        with patch.object(self.source.api, 'read_listing', return_value=view), patch.object(self.source, 'ask') as ask:
            self.assertIn('changed', self.source.activate(row, still_here=lambda: False))
            view.tabs = [tab(1), tab(2)]
            self.assertIn('Multiple', self.source.activate(row, still_here=lambda: True))
            view.tabs = [tab(1)]
            (self.root / 'Inbox/tabs.md').unlink()
            self.assertIn('changed', self.source.activate(row, still_here=lambda: True))
            ask.assert_not_called()

    def test_refuse_stale_or_ambiguous_actions(self):
        row, = self.source.refresh()[0]
        (self.root / 'Inbox/tabs.md').unlink()
        view = listing()
        view.windows.pop()
        with patch.object(self.source.api, 'read_listing', return_value=view), patch.object(self.source, 'ask') as ask:
            self.assertIn('changed', self.source.activate(row))
            view.tabs = [tab(1), tab(2)]
            first, _ = tabview.inventory(view, [])
            self.assertIn('ambiguous', self.source.activate(first))
            view.tabs[1].url += '2'
            self.assertIn('ambiguous', self.source.activate(first))
            view.tabs = [tab(1, 'about:blank')]
            self.assertIn('View only', self.source.activate(next(tabview.inventory(view, []))))
            ask.assert_not_called()


if __name__ == '__main__':
    unittest.main()
