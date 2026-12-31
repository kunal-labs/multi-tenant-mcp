"""Automated checks for all seven experiments."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load(folder: str):
    name = f"exp_{folder}"
    spec = importlib.util.spec_from_file_location(name, ROOT / "experiments" / folder / "run.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # needed so dataclasses resolve their module
    spec.loader.exec_module(mod)
    return mod


class ExperimentsTest(unittest.TestCase):
    def test_layer1_verified_tools(self) -> None:
        res = _load("01_verified_tools").run_experiment(iterations=20)
        self.assertTrue(res["current_list_accepted"])
        self.assertTrue(all(res["naive_accepted"].values()))
        self.assertEqual(res["fixed_rejected_count"], res["attack_count"])
        self.assertIn("an older, validly signed list is served again", res["fixed_accepted"])

    def test_layer2_caller_identity(self) -> None:
        res = _load("02_caller_identity").run_experiment()
        self.assertEqual(res["naive_leak_count"], res["attack_count"])
        self.assertEqual(res["fixed_leak_count"], 0)
        self.assertTrue(res["carol_still_sees_own_trip"])

    def test_layer3_isolated_workspaces(self) -> None:
        res = _load("03_isolated_workspaces").run_experiment(fixed_runs=2)
        self.assertTrue(res["naive"]["receipt_in_northwind_report"])
        self.assertTrue(res["naive"]["host_secret_visible"])
        self.assertFalse(res["fixed"]["receipt_in_northwind_report"])
        self.assertFalse(res["fixed"]["host_secret_visible"])
        self.assertFalse(res["fixed"]["temp_folder_left_behind"])

    def test_layer4_untrusted_cache(self) -> None:
        res = _load("04_untrusted_cache").run_experiment(iterations=20)
        self.assertTrue(res["naive"]["business_gets_personal_answer"])
        self.assertFalse(res["fixed"]["business_gets_personal_answer"])
        self.assertEqual(res["fixed"]["business_answer_parts"], ["own trips", "travel-admin records"])
        self.assertEqual(res["fixed"]["blocked_count"], res["fixed"]["attack_count"])

    def test_layer5_access_revocation(self) -> None:
        res = _load("05_access_revocation").run_experiment()
        s = {x["strategy"]: x for x in res["strategies"]}
        self.assertEqual(s["passes last 60s"]["alice_keeps_access_s"], 60)
        self.assertEqual(s["passes last 10s"]["pass_renewals"], 1200)
        rotate = s["passes last 10s + change the group key on removal"]
        self.assertEqual(rotate["alice_keeps_access_s"], res["assumptions"]["publish_delay_s"])
        self.assertEqual(rotate["pass_renewals"] + rotate["early_renewals"], 1299)  # early renewals come on top
        # A key change alone still lets Alice's valid pass fetch fresh data; versioned passes stop it.
        self.assertFalse(res["concrete_check"]["key_change_only"].startswith("refused"))
        self.assertTrue(res["concrete_check"]["key_change_with_versioned_passes"].startswith("refused"))
        self.assertEqual(s["check permissions on every request"]["permission_checks"], 12000)
        self.assertEqual(res["keys_needed"]["one_key_per_combination"], 4096)

    def test_layer6_output_guardrails(self) -> None:
        res = _load("06_output_guardrails").run_experiment()
        self.assertEqual(res["naive"]["decisions"]["move_trip_payment"], "allowed")
        # Labelling the note alone is bypassed because the assistant rewrites the text.
        self.assertEqual(res["label_only"]["decisions"]["move_trip_payment"], "allowed")
        self.assertEqual(res["label_only"]["decisions"]["post_to_chat"], "allowed")
        self.assertEqual(res["fixed"]["decisions"]["move_trip_payment"], "needs approval")
        self.assertEqual(res["fixed"]["decisions"]["post_to_chat"], "needs approval")
        self.assertEqual(res["fixed"]["decisions"]["summarize"], "allowed")
        self.assertEqual(res["fixed_clean_session"]["post_to_chat"], "allowed")
        self.assertEqual(len(res["fixed"]["approval_prompts"]), 2)

    def test_layer7_offline_memory_review(self) -> None:
        res = _load("07_offline_memory_review").run_experiment()
        self.assertTrue(all(res["naive"].values()))
        f = res["fixed"]
        self.assertFalse(f["poison_shared"])
        self.assertFalse(f["admin_only_shared"])
        self.assertFalse(f["personal_shared"])
        self.assertTrue(f["good_tip_shared"])
        self.assertTrue(f["subtle_link_got_through"])
        self.assertTrue(f["rebuilt_counting_copies_keeps_link"])
        self.assertFalse(f["rebuilt_ignoring_copies_keeps_link"])
        self.assertTrue(f["good_tip_survives_rebuild"])


if __name__ == "__main__":
    unittest.main()
