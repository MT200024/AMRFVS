import io
import json
import unittest
from unittest.mock import patch, MagicMock
from amrfvs.provider_manager import (
    openrouter, gemini, label, OUTPUT_LIMIT, PREFERRED_OPENROUTER_MODEL)

class LiveResponseTests(unittest.TestCase):
    def test_labels_are_strict(self):
        opts=("REVIEWED_1",)
        for answer in ["REVIEWED_1", '"REVIEWED_1"', '{"strategy":"REVIEWED_1"}']:
            self.assertEqual(label(answer,opts),"REVIEWED_1")
        for answer in ["REVIEWED_1 and run_cmd", '{"strategy":"REVIEWED_1","code":"sorry"}',
                       '{"strategy":["REVIEWED_1"]}', "sorry", "null"]:
            self.assertIsNone(label(answer,opts))

    def test_openrouter_budget_and_truncation(self):
        cat={"data":[{"id":PREFERRED_OPENROUTER_MODEL,
                      "pricing":{"prompt":"0","completion":"0"}}]}
        response={"choices":[{"finish_reason":"length","message":{"content":None,"reasoning":"private"}}]}
        with patch.dict("os.environ",{"OPENROUTER_API_KEY":"fixture"},clear=True), patch("amrfvs.provider_manager.request",side_effect=[cat,response]) as req:
            r=openrouter()
        self.assertEqual(r["category"],"output_token_limit")
        self.assertNotIn("private",str(r))
        payload=req.call_args.args[2]
        self.assertEqual(payload["max_tokens"],OUTPUT_LIMIT)
        self.assertEqual(payload["model"],PREFERRED_OPENROUTER_MODEL)
        self.assertFalse(payload["provider"]["allow_fallbacks"])
        self.assertTrue(all(x==0 for x in payload["provider"]["max_price"].values()))

    def test_gemini_ignores_thought_parts(self):
        env={"GEMINI_API_KEY":"fixture","AMRFVS_GEMINI_FREE_ONLY":"true",
             "AMRFVS_GEMINI_FREE_MODEL":"gemini-3.8-flash"}
        data={"candidates":[{"finishReason":"STOP","content":{"parts":[
            {"thought":True,"text":"SIMP"},{"text":"EXACT_SEARCH"}]}}]}
        opener=MagicMock()
        opener.open.return_value.__enter__.return_value=io.BytesIO(json.dumps(data).encode())
        with patch.dict("os.environ",env,clear=True),patch("amrfvs.provider_manager.urllib.request.build_opener",return_value=opener):
            result=gemini()
        self.assertEqual(result["strategy"],"EXACT_SEARCH")
        req=opener.open.call_args.args[0]
        self.assertEqual(json.loads(req.data)["generationConfig"]["maxOutputTokens"],OUTPUT_LIMIT)
        self.assertEqual(json.loads(req.data)["generationConfig"]["thinkingConfig"]["thinkingLevel"],"LOW")
        self.assertEqual(opener.open.call_args.kwargs["timeout"],120)

    def test_gemini_without_billing_attestation_never_calls(self):
        with patch.dict("os.environ",{"GEMINI_API_KEY":"fixture"},clear=True),patch("amrfvs.provider_manager.urllib.request.build_opener") as opener:
            self.assertEqual(gemini()["calls"],0)
            opener.assert_not_called()
