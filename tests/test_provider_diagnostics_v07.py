import io,json,unittest
from unittest.mock import patch
from urllib.error import HTTPError
from amrfvs.provider_manager import openrouter
from amrfvs.multi_agent_engine import run_agents

class ProviderDiagnosticsTests(unittest.TestCase):
    def test_catalog_json_error(self):
        with patch.dict("os.environ",{"OPENROUTER_API_KEY":"fixture"},clear=True), patch("amrfvs.provider_manager.request",side_effect=json.JSONDecodeError("truncated","",0)):
            r=openrouter()
        self.assertEqual((r["stage"],r["category"],r["calls"]),("catalog","invalid_or_incomplete_json",0))
    def test_inference_quota_status(self):
        cat={"data":[{"id":"example/model:free","pricing":{"prompt":"0","completion":"0"}}]}
        error=HTTPError("https://example.invalid",429,"secret-like raw message",{"Retry-After":"60"},io.BytesIO(b"private response body"))
        with patch.dict("os.environ",{"OPENROUTER_API_KEY":"fixture"},clear=True),patch("amrfvs.provider_manager.request",side_effect=[cat,error]) as req:
            r=openrouter()
        self.assertEqual((r["stage"],r["http_status"],r["category"]),("inference",429,"rate_or_quota_limit"))
        self.assertEqual(r["retry_after_seconds"],60)
        self.assertNotIn("private response body",str(r))
        self.assertFalse(req.call_args.args[2]["provider"]["allow_fallbacks"])
        self.assertEqual(req.call_args.args[2]["provider"]["max_price"]["prompt"],0)
    def test_receipt_preserves_category(self):
        t={"statement":"public fixture","public_reviewed":True}
        def fail(*args):return {"status":"provider_error","stage":"catalog","category":"network_or_timeout","calls":0}
        r=run_agents(t,{"EXACT_SEARCH":"  exact?"},[("openrouter",fail)],allow_public=True)["provider_receipts"][0]
        self.assertEqual(r["status"],"provider_error")
        self.assertEqual(r["category"],"network_or_timeout")
    def test_paid_model_never_called(self):
        with patch.dict("os.environ",{"OPENROUTER_API_KEY":"fixture"},clear=True),patch("amrfvs.provider_manager.request",return_value={"data":[{"id":"example/model:free","pricing":{"prompt":"1","completion":"0"}}]}) as req:
            r=openrouter()
        self.assertEqual(r["calls"],0)
        self.assertEqual(req.call_count,1)
