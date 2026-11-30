import tempfile
import unittest
from pathlib import Path
from amrfvs.research import register, add_obligation, integrity, dashboard, note
from amrfvs.monitor import cycle, load_config

class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.tex'; self.source.write_text('Example source only')
        self.data = register(self.root, 'demo', 'Example', self.source)
    def test_snapshot(self):
        self.source.write_text('Changed original')
        self.assertTrue(integrity(self.root, 'demo'))
        snapshot = self.root / 'demo' / self.data['manuscript']['snapshot']
        snapshot.write_text('tampered')
        self.assertFalse(integrity(self.root, 'demo'))
        with self.assertRaises(ValueError): add_obligation(self.root, 'demo', 'L1', 'P', 'line 1')
    def test_no_overwrite(self):
        with self.assertRaises(ValueError): register(self.root, 'demo', 'New', self.source)
    def test_dependencies_notes(self):
        with self.assertRaises(ValueError): add_obligation(self.root, 'demo', 'T1', 'Q', 'line 2', ['L1'])
        add_obligation(self.root, 'demo', 'L1', 'P', 'line 1', kind='lemma')
        add_obligation(self.root, 'demo', 'T1', 'Q', 'line 2', ['L1'])
        note(self.root, 'demo', 'T1', 'Candidate argument only')
        self.assertEqual(dashboard(self.root)[0]['open'], 2)
        self.assertEqual(dashboard(self.root)[0]['mathematical_certification'], 'not assessed')
    def test_duplicate_obligation(self):
        add_obligation(self.root, 'demo', 'L1', 'P', 'line 1')
        with self.assertRaises(ValueError): add_obligation(self.root, 'demo', 'L1', 'Q', 'line 2')
    def test_history_dedup(self):
        cfg = load_config('config/projects.json')
        cycle(cfg, self.root / 'state'); cycle(cfg, self.root / 'state')
        self.assertEqual(len((self.root / 'state/history.jsonl').read_text().splitlines()), 1)
    def test_unsafe_id(self):
        with self.assertRaises(ValueError): register(self.root, '../bad', 'Bad', self.source)
