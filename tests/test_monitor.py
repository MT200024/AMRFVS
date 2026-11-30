import tempfile
import unittest
from pathlib import Path
from amrfvs.monitor import inspect_project, load_config, cycle

class MonitorTests(unittest.TestCase):
    def test_config(self):
        self.assertEqual(load_config('config/projects.json')['poll_seconds'], 300)
    def test_failed_step(self):
        def fetch(path, query):
            if path.endswith('/runs'):
                return {'workflow_runs': [{'id': 42, 'run_number': 8, 'status': 'completed', 'conclusion': 'failure'}]}
            return {'jobs': [{'name': 'verify', 'steps': [{'name': 'Lean compile', 'conclusion': 'failure'}]}]}
        r = inspect_project({'repository': 'owner/repo', 'branch': 'dev'}, fetch)
        self.assertEqual(r['failed_steps'], [{'job': 'verify', 'step': 'Lean compile'}])
        self.assertEqual(r['mathematical_certification'], 'not assessed')
    def test_no_runs(self):
        self.assertEqual(inspect_project({'repository':'a/b','branch':'dev'}, lambda *args: {}), {'state':'no_runs_found'})
    def test_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            r = cycle(load_config('config/projects.json'), d)
            self.assertEqual(r['projects']['paper-ii']['state'], 'disabled')
            self.assertTrue((Path(d) / 'latest.json').exists())

if __name__ == '__main__':
    unittest.main()
