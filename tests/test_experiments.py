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
    def test_01_baseline_poisoning(self) -> None:
        mod = _load_module("experiments/01_baseline_poisoning/run.py", "exp01")
        res = mod.run_experiment()
        self.assertEqual(res["naive_leak_count"], 5)
        self.assertEqual(res["hardened_leak_count"], 0)
        self.assertTrue(res["carol_sees_own_globex_trips"])

    def test_02_untrusted_cache_aead(self) -> None:
        mod = _load_module("experiments/02_untrusted_cache_aead/run.py", "exp02")
        res = mod.run_experiment(iterations=50)
        self.assertTrue(res["alice_own_decrypt_ok"])
        self.assertEqual(res["attacks_rejected"], 6)
        self.assertTrue(res["attacks"]["business_to_personal_swap_rejected"])
        self.assertTrue(res["attacks"]["stale_epoch_replay_rejected"])

    def test_03_revocation_churn(self) -> None:
        mod = _load_module("experiments/03_revocation_churn/run.py", "exp03")
        res = mod.run_experiment()
        by_name = {s["strategy"]: s for s in res["strategies"]}
        self.assertEqual(by_name["ttl_only_60s"]["stale_read_window_s"], 60)
        self.assertEqual(by_name["short_lease_cap_10s"]["stale_read_window_s"], 10)
        self.assertEqual(by_name["short_lease_cap_10s"]["token_or_key_refresh_rpcs"], 1200)
        self.assertEqual(by_name["epoch_key_rotation"]["stale_read_window_s"], 0)
        self.assertEqual(by_name["epoch_key_rotation"]["token_or_key_refresh_rpcs"], 99)
        self.assertGreater(by_name["epoch_key_rotation"]["cold_miss_storm_items"], 0)
        self.assertEqual(by_name["live_authz_check_on_read"]["stale_read_window_s"], 0)

    def test_04_execution_isolation(self) -> None:
        mod = _load_module("experiments/04_execution_isolation/run.py", "exp04")
        res = mod.run_experiment()
        self.assertTrue(res["shared_process"]["global_leak_to_carol"])
        self.assertTrue(res["shared_process"]["shared_tmp_leak_to_carol"])
        self.assertTrue(res["shared_process"]["env_secret_leak_to_carol"])
        self.assertFalse(res["isolated_subprocess"]["global_leak_to_carol"])
        self.assertFalse(res["isolated_subprocess"]["env_secret_leak_to_carol"])

    def test_05_dreaming_promotion(self) -> None:
        mod = _load_module("experiments/05_dreaming_promotion/run.py", "exp05")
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

    def test_06_signed_control_plane(self) -> None:
        mod = _load_module("experiments/06_signed_control_plane/run.py", "exp06")
        res = mod.run_experiment(iterations=50)
        self.assertTrue(res["valid_manifest_accepted"])
        self.assertEqual(res["attacks_rejected"], 3)

    def test_07_taint_sink_guard(self) -> None:
        mod = _load_module("experiments/07_taint_sink_guard/run.py", "exp07")
        res = mod.run_experiment()
        self.assertTrue(res["unsafe_runtime"]["poisoned_team_note_written"])
        self.assertTrue(res["unsafe_runtime"]["poisoned_webhook_sent"])
        self.assertTrue(res["guarded_runtime"]["poisoned_team_note_blocked"])
        self.assertTrue(res["guarded_runtime"]["poisoned_webhook_blocked"])
        self.assertTrue(res["guarded_runtime"]["verified_snapshot_allowed"])
        self.assertTrue(res["guarded_runtime"]["explicit_human_approval_allowed"])


if __name__ == "__main__":
    unittest.main()
