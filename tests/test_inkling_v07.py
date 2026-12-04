import unittest
from unittest.mock import patch
from amrfvs.provider_manager import (inkling, openrouter, INKLING_MODEL,
                                     INKLING_PROMPT, INKLING_LABELS)
from amrfvs.multi_agent_engine import run_agents, strategy_pool

ENV={"AMRFVS_INKLING_TERMS_ACCEPTED":"true",
     "AMRFVS_OPENROUTER_FREE_ACCOUNT":"true",
     "OPENROUTER_API_KEY":"fixture"}
CAT={"data":[{"id":INKLING_MODEL,"pricing":{"prompt":"0","completion":"0"}}]}
TASK={"statement":"theorem demo (n : Nat) : n + 0 = n := by",
      "imports":["Mathlib"],"strategies":["  exact Nat.add_zero n"],
      "public_reviewed":True}

class InklingTests(unittest.TestCase):
    def test_no_calls_without_consent_or_for_other_prompts(self):
        for env,prompt,expected in [
            ({},INKLING_PROMPT,"skipped_inkling_terms_not_attested"),
            ({"AMRFVS_INKLING_TERMS_ACCEPTED":"true"},INKLING_PROMPT,"skipped_free_account_not_attested"),
            (ENV,"private manuscript","skipped_privacy")]:
            with patch.dict("os.environ",env,clear=True), patch("amrfvs.provider_manager.request") as req:
                self.assertEqual(inkling(prompt)["status"],expected)
                req.assert_not_called()

    def test_fixed_model_zero_price_and_no_paid_fallback(self):
        response={"choices":[{"message":{"content":"REVIEWED_1"}}]}
        with patch.dict("os.environ",ENV,clear=True), patch("amrfvs.provider_manager.request",side_effect=[CAT,response]) as req:
            result=inkling()
            self.assertEqual(result["status"],"accepted_strategy")
            self.assertEqual(result["model"],INKLING_MODEL)
            payload=req.call_args.args[2]
            self.assertEqual(payload["model"],INKLING_MODEL)
            self.assertEqual(payload["messages"][0]["content"],INKLING_PROMPT)
            self.assertFalse(payload["provider"]["allow_fallbacks"])
            self.assertTrue(all(v==0 for v in payload["provider"]["max_price"].values()))
            self.assertEqual(req.call_count,2)
            self.assertEqual(req.call_args_list[0].args,("https://openrouter.ai/api/v1/models","fixture"))

    def test_paid_or_absent_model_not_called(self):
        for cat in [{"data":[]},{"data":[{"id":INKLING_MODEL,"pricing":{"prompt":"1","completion":"0"}}]}]:
            with patch.dict("os.environ",ENV,clear=True), patch("amrfvs.provider_manager.request",return_value=cat) as req:
                self.assertEqual(inkling()["calls"],0)
                self.assertEqual(req.call_count,1)

    def test_no_generic_inkling_bypass(self):
        with patch.dict("os.environ",dict(ENV,AMRFVS_OPENROUTER_FREE_MODEL=INKLING_MODEL),clear=True), patch("amrfvs.provider_manager.request") as req:
            self.assertEqual(openrouter()["calls"],0)
            req.assert_not_called()
        with patch.dict("os.environ",ENV,clear=True), patch("amrfvs.provider_manager.request",return_value=CAT) as req:
            self.assertEqual(openrouter()["calls"],0)
            self.assertEqual(req.call_count,1)

    def test_third_agent_and_fixture(self):
        def skipped(*args):return {"status":"skipped_fixture","calls":0}
        response={"choices":[{"message":{"content":"REVIEWED_1"}}]}
        with patch.dict("os.environ",ENV,clear=True), patch("amrfvs.provider_manager.request",side_effect=[CAT,response]):
            result=run_agents(TASK,strategy_pool(TASK),[("gemini",skipped),("openrouter",skipped),("inkling",inkling)],allow_public=True)
        self.assertEqual([r["agent"] for r in result["provider_receipts"]],["gemini","openrouter","inkling"])
        self.assertEqual(result["provider_receipts"][2]["status"],"accepted_strategy")
        self.assertEqual(result["mathematical_certification"],"not assessed")
        self.assertEqual(result["candidates"][0]["body"],"  exact Nat.add_zero n")

    def test_catalog_missing_and_nonzero_are_distinct(self):
        for cat,category in [
            ({"data":[]},"exact_free_model_not_listed"),
            ({"data":[{"id":INKLING_MODEL,"pricing":{"prompt":"0","completion":"1"}}]},"price_not_zero_or_invalid")]:
            with patch.dict("os.environ",ENV,clear=True),patch("amrfvs.provider_manager.request",return_value=cat) as req:
                result=inkling()
                self.assertEqual(result["category"],category)
                self.assertEqual(result["calls"],0)
                self.assertEqual(req.call_count,1)
