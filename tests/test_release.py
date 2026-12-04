import unittest
import tempfile
from pathlib import Path
from amrfvs.release import default_release
from amrfvs.research import register, load, dashboard

class DefaultReleaseTests(unittest.TestCase):
    def test_new_manuscript_requires_no_version_selection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source.tex"
            p.write_text("Example")
            item=register(d,"test","Test",p)
            self.assertEqual(item["engine_release"],default_release())
            self.assertEqual(load(d,"test")["engine_release"]["version"],"0.6.0")
            self.assertEqual(dashboard(d)[0]["engine_release"]["source_revision"],"f6024c5385657cd8e59864455d5e4449bf59a0f3")
    def test_default_pin_is_not_mutable(self):
        release=default_release()
        release["allowed_axioms"].append("unapproved")
        self.assertNotIn("unapproved",default_release()["allowed_axioms"])
        self.assertEqual(default_release()["additional_spend_usd"],0)
