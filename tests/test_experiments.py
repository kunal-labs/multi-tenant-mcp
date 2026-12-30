"""Automated verification suite for all seven multi-tenant MCP experiments."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_module(rel_path: str, name: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class MultiTenantMcpExperimentsTest(unittest.TestCase):
    def test_layer2_caller_identity(self) -> None:
        mod = _load_module("experiments/02_caller_identity/run.py", "layer2")
        res = mod.run_experiment()
        self.assertEqual(res["naive_leak_count"], 5)
        self.assertEqual(res["hardened_leak_count"], 0)
        self.assertTrue(res["carol_sees_own_globex_trips"])

    def test_layer4_untrusted_cache(self) -> None:
        mod = _load_module("experiments/04_untrusted_cache/run.py", "layer4")
        res = mod.run_experiment(iterations=50)
        self.assertTrue(res["alice_own_decrypt_ok"])
        self.assertEqual(res["attacks_rejected"], 6)
        self.assertTrue(res["attacks"]["business_to_personal_swap_rejected"])
        self.assertTrue(res["attacks"]["stale_epoch_replay_rejected"])

    def test_layer5_access_revocation(self) -> None:
        mod = _load_module("experiments/05_access_revocation/run.py", "layer5")
        res = mod.run_experiment()
        by_name = {s["strategy"]: s for s in res["strategies"]}
        self.assertEqual(by_name["ttl_only_60s"]["stale_read_window_s"], 60)
        self.assertEqual(by_name["short_lease_cap_10s"]["stale_read_window_s"], 10)
        self.assertEqual(by_name["short_lease_cap_10s"]["token_or_key_refresh_rpcs"], 1200)
        self.assertEqual(by_name["epoch_key_rotation"]["stale_read_window_s"], 0)
        self.assertEqual(by_name["epoch_key_rotation"]["token_or_key_refresh_rpcs"], 99)
        self.assertGreater(by_name["epoch_key_rotation"]["cold_miss_storm_items"], 0)
        self.assertEqual(by_name["live_authz_check_on_read"]["stale_read_window_s"], 0)

    def test_layer3_isolated_workspaces(self) -> None:
        mod = _load_module("experiments/03_isolated_workspaces/run.py", "layer3")
        res = mod.run_experiment()
        self.assertTrue(res["shared_process"]["global_leak_to_carol"])
        self.assertTrue(res["shared_process"]["shared_tmp_leak_to_carol"])
        self.assertTrue(res["shared_process"]["env_secret_leak_to_carol"])
        self.assertFalse(res["isolated_subprocess"]["global_leak_to_carol"])
        self.assertFalse(res["isolated_subprocess"]["scratch_left_behind"])
        self.assertFalse(res["isolated_subprocess"]["env_secret_leak_to_carol"])

    def test_layer7_offline_memory_review(self) -> None:
        mod = _load_module("experiments/07_offline_memory_review/run.py", "layer7")
        res = mod.run_experiment()
        self.assertTrue(res["naive_hot_path"]["poison_survived"])
        self.assertTrue(res["naive_hot_path"]["finops_audit_laundered"])
        self.assertTrue(res["naive_hot_path"]["personal_address_leaked"])
        self.assertFalse(res["dreaming_v1"]["poison_survived"])
        self.assertFalse(res["dreaming_v1"]["restricted_data_leaked"])
        self.assertTrue(res["dreaming_v1"]["valid_hint_promoted"])
        self.assertTrue(res["rollback_drill"]["pre_rollback_poison_present"])
        self.assertFalse(res["rollback_drill"]["post_rollback_poison_present"])
        self.assertTrue(res["rollback_drill"]["post_rollback_valid_hint_preserved"])

    def test_layer1_verified_tools(self) -> None:
        mod = _load_module("experiments/01_verified_tools/run.py", "layer1")
        res = mod.run_experiment(iterations=50)
        self.assertTrue(res["valid_manifest_accepted"])
        self.assertEqual(res["attacks_rejected"], 3)

    def test_layer6_output_guardrails(self) -> None:
        mod = _load_module("experiments/06_output_guardrails/run.py", "layer6")
        res = mod.run_experiment()
        self.assertTrue(res["unsafe_runtime"]["poisoned_team_note_written"])
        self.assertTrue(res["unsafe_runtime"]["poisoned_webhook_sent"])
        self.assertTrue(res["guarded_runtime"]["poisoned_team_note_blocked"])
        self.assertTrue(res["guarded_runtime"]["poisoned_webhook_blocked"])
        self.assertTrue(res["guarded_runtime"]["verified_snapshot_allowed"])
        self.assertTrue(res["guarded_runtime"]["explicit_human_approval_allowed"])


if __name__ == "__main__":
    unittest.main()
