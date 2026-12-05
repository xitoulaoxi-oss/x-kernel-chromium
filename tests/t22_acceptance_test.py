"""Regression cases for the fresh-session T22 gate."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))
import verify_t22 as gate
from t22_startup_signature import classify


class FreshAcceptanceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.session = Path(directory.name) / "fresh"
        frames = self.session / "frames"
        frames.mkdir(parents=True)
        (frames / "final.png").write_bytes(b"fixture screenshot")
        self.identity = {"kernel": "kernel-fixture", "page": "page-fixture"}
        self.sample = {
            "valid": True, "vm": "current", "arm": "preload", "scope": "PROBE_NAVIGATION",
            "nonce": "current-nonce", "environment": {
                "kernel_sha256": self.identity["kernel"], "page_sha256": self.identity["page"],
            },
            "metrics": {"first_frame_s": 59.5, "page_load_ms": 15621.3,
                        "renderer_create_s": 140.9, "peak_pss_kb": 395250},
            "anchors": {"net_t0": [[100, "preload"]], "load_end": 105,
                        "cdp_facts": {"nonce": "current-nonce", "ready_state": "complete",
                                      "page_url": gate.URL, "frame": "frame", "loader": "loader"},
                        "real_markers": [{"nonce": "current-nonce", "role": "renderer"}]},
            "pss_rounds": 5, "first_frame_evidence": {"valid": True}, "invalid_reasons": [],
        }
        self.shutdown = {"qmp_quit": True, "exit_code": 0, "within_5s": True, "shutdown_s": 0.204}
        self.console = "NET_PRELOAD_JOINED rc=0\n" + "".join(
            f"PSS_ROUND round={n} members=12 incomplete=0 total_pss_kb=395250\n" for n in range(1, 6)
        )
        memory = ["MEMSTART epoch=100", *(f"{n} 0 3500000 " + "0 " * 9 for n in range(100, 126)),
                  "MEMEND epoch=125"]
        (self.session / "guest-mem.log").write_text("\n".join(memory), encoding="utf-8")

    def evaluate(self, rc=0, qemu_left=False):
        (self.session / "sample.json").write_text(json.dumps(self.sample), encoding="utf-8")
        (self.session / "shutdown.json").write_text(json.dumps(self.shutdown), encoding="utf-8")
        (self.session / "console.log").write_text(self.console, encoding="utf-8")
        return gate.evaluate(self.session, "current", rc, self.identity, qemu_left)

    def test_fresh_complete_session_passes(self):
        self.assertEqual(self.evaluate()["verdict"], "PASS")

    def test_invalid_current_sample_fails_despite_zero_runner_exit(self):
        self.sample["valid"] = False
        (self.session.parent / "old-accepted.json").write_text('{"verdict":"PASS"}', encoding="utf-8")
        self.assertFalse(self.evaluate()["checks"]["fresh_sample"])

    def test_wrong_session_id_fails(self):
        self.sample["vm"] = "previous"
        self.assertFalse(self.evaluate()["checks"]["fresh_sample"])

    def test_guest_memory_log_is_required(self):
        (self.session / "guest-mem.log").unlink()
        self.assertFalse(self.evaluate()["checks"]["r55_memory"])

    def test_legacy_missing_metric_sentinel_becomes_null(self):
        self.sample["metrics"]["page_load_ms"] = 0
        result = self.evaluate()
        self.assertFalse(result["checks"]["metrics"])
        self.assertIsNone(result["metrics"]["page_load_ms"])

    def test_partial_pss_round_fails(self):
        self.console = self.console.replace("round=3 members=12 incomplete=0", "round=3 members=12 incomplete=1")
        self.assertFalse(self.evaluate()["checks"]["pss"])

    def test_qmp_failure_or_remaining_qemu_fails(self):
        self.assertFalse(self.evaluate(qemu_left=True)["checks"]["shutdown"])
        self.shutdown["qmp_quit"] = False
        self.assertFalse(self.evaluate()["checks"]["shutdown"])

    def test_page_url_fallback_requires_matching_frame_and_loader(self):
        self.sample["anchors"]["cdp_facts"]["page_url"] = ""
        self.assertFalse(self.evaluate()["checks"]["page_and_renderer"])
        self.console += f'CDP_DIAG frame_tree_head={{"id":"frame","loaderId":"loader","url":"{gate.URL}"}}\n'
        self.assertTrue(self.evaluate()["checks"]["page_and_renderer"])


class StartupSignatureTests(unittest.TestCase):
    def test_ansi_prefixed_last_window_poll_is_mode1_signature(self):
        result = classify("W1 started\r\n\x1b[mW2 t=15 procs=7 log=5045 wins=0\r\n",
                          sample_valid=False, runner_rc=0)
        self.assertEqual(result["category"], "MODE1_POLL_HANG_SIGNATURE")

    def test_mode2_requires_startup_signature_and_observed_process_snapshot(self):
        console = ("W2 t=150 procs=5 log=5547 wins=0\nW3 empty\n"
                   "CHROME_LOG_BEGIN\nChildThreadImpl::EnsureConnected()\nCHROME_LOG_END\n"
                   "CDP_CLIENT_BEGIN nonce=x\n")
        self.assertEqual(classify(console, sample_valid=False, runner_rc=0)["category"],
                         "CDP_OR_DRIVER_INCOMPLETE")
        console += "PS_BEGIN\nchromium --type=zygote\nPS_END\n"
        self.assertEqual(classify(console, sample_valid=False, runner_rc=0)["category"],
                         "MODE2_EARLY_IPC_SIGNATURE")

    def test_cdp_measurement_failure_is_separate_from_startup_stall(self):
        console = "W2 t=60 procs=11 log=20213 wins=1\nCDP_BLOCK reason=frame_tree_failed\nRENDERER_RUN_END\n"
        result = classify(console, sample_valid=False, runner_rc=0)
        self.assertEqual(result["category"], "CDP_EVIDENCE_MISSING")
        self.assertEqual(result["cdp_blocks"], ["frame_tree_failed"])

    def test_chromium_segfault_and_window_loss_precede_missing_cdp(self):
        fault = ("[ 54.137808] posix_process::runtime:103] segfault at VA:0x1 "
                 "in /usr/lib/chromium/chromium pid=148 outcome=Unmapped\n")
        console = ("W2 t=30 procs=10 log=13288 wins=1\n" + fault + fault
                   + "W2 t=45 procs=3 log=13954 wins=0\n"
                   "CDP_BLOCK reason=version_http_failed\nRENDERER_RUN_END\n")
        result = classify(console, sample_valid=False, runner_rc=0)
        self.assertEqual(result["category"], "CHROMIUM_SEGFAULT_WITH_WINDOW_LOSS")
        self.assertEqual(result["chromium_segfault_pids"], [148])

        recovered = console + "W2 t=60 procs=10 log=20213 wins=1\nCDP_FACTS nonce=x\n"
        result = classify(recovered, sample_valid=True, runner_rc=0)
        self.assertEqual(result["category"], "COMPLETED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
