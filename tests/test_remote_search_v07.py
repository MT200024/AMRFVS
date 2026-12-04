import unittest
from amrfvs.remote_search import search_public
class RemoteSearchTests(unittest.TestCase):
    def test_public_queries_only(self):
        with self.assertRaises(ValueError):search_public("private unpublished theorem")
    def test_names_only(self):
        def fixture(url,payload=None):
            if "leansearch.net" in url:
                self.assertEqual(payload["num_results"],6)
                return [[{"result":{"name":["Nat","add_zero"],"type":"untrusted text"}}]]
            return {"hits":[{"name":"Nat.add_zero"},{"name":"run_cmd malicious"}]}
        r=search_public("finite-trace",fixture)
        self.assertEqual([x["names"] for x in r],[["Nat.add_zero"],["Nat.add_zero"]])
        self.assertTrue(all(x["audit_required"] for x in r))
