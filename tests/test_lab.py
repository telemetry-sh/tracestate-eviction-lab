from __future__ import annotations

import unittest

from service.lab import build_telemetry, normalize_config, run_model


class ModelTests(unittest.TestCase):
    def test_default_evicts_sampling_hint(self) -> None:
        model = run_model()
        summary = model["summary"]
        self.assertFalse(summary["hintSurvives"])
        self.assertEqual(summary["effectiveHintPosition"], 33)
        self.assertEqual(summary["evictedMembers"], 1)
        self.assertEqual(summary["downstreamKeptTraces"], 50)
        self.assertEqual(summary["lostCriticalTraces"], 950)
        self.assertEqual(summary["intentLossBasisPoints"], 9500)

    def test_one_fewer_member_preserves_hint(self) -> None:
        model = run_model({"startingMembers": 28, "hintPosition": 28})
        summary = model["summary"]
        self.assertTrue(summary["hintSurvives"])
        self.assertEqual(summary["finalMembers"], 32)
        self.assertEqual(summary["downstreamKeptTraces"], 1000)
        self.assertEqual(summary["lostCriticalTraces"], 0)

    def test_snapshots_locate_exact_boundary(self) -> None:
        model = run_model()
        self.assertTrue(all(item["hintPresent"] for item in model["snapshots"][:4]))
        self.assertFalse(model["snapshots"][4]["hintPresent"])
        self.assertEqual(
            [member["key"] for member in model["snapshots"][4]["evicted"]],
            ["vendor"],
        )

    def test_clamps_hint_to_initial_member_count(self) -> None:
        config = normalize_config(
            {
                "startingMembers": 10,
                "addedHops": 90,
                "hintPosition": 31,
                "criticalTraces": "bad",
                "fallbackPercent": 0,
            }
        )
        self.assertEqual(
            config,
            {
                "startingMembers": 20,
                "addedHops": 12,
                "hintPosition": 20,
                "criticalTraces": 1000,
                "fallbackPercent": 1,
            },
        )


class TelemetryTests(unittest.TestCase):
    def test_boundary_span_records_eviction_event(self) -> None:
        telemetry = build_telemetry(run_model())
        spans = telemetry["resourceSpans"][0]["scopeSpans"][0]["spans"]
        boundary = next(span for span in spans if span["events"])
        self.assertEqual(boundary["events"][0]["name"], "tracestate.member.evicted")
        self.assertNotIn("vendor=keep", boundary["traceState"])

    def test_logs_are_trace_correlated(self) -> None:
        telemetry = build_telemetry(run_model())
        spans = telemetry["resourceSpans"][0]["scopeSpans"][0]["spans"]
        logs = telemetry["resourceLogs"][0]["scopeLogs"][0]["logRecords"]
        contexts = {(span["traceId"], span["spanId"]) for span in spans}
        self.assertEqual(len(logs), 2)
        self.assertTrue(
            all((log["traceId"], log["spanId"]) in contexts for log in logs)
        )

    def test_safe_case_has_no_eviction_or_fallback_logs(self) -> None:
        telemetry = build_telemetry(
            run_model({"startingMembers": 28, "hintPosition": 28})
        )
        logs = telemetry["resourceLogs"][0]["scopeLogs"][0]["logRecords"]
        self.assertEqual(logs, [])
        self.assertEqual(telemetry["diagnostic"]["downstreamKept"], 1000)

    def test_metrics_reconcile_intent_loss(self) -> None:
        telemetry = build_telemetry(run_model())
        metrics = telemetry["resourceMetrics"][0]["scopeMetrics"][0]["metrics"]
        values = {
            metric["name"]: int(metric["sum"]["dataPoints"][0]["asInt"])
            for metric in metrics
        }
        self.assertEqual(
            values["lab.sampling.intent"],
            values["lab.sampling.downstream_kept"]
            + values["lab.sampling.intent_lost"],
        )


if __name__ == "__main__":
    unittest.main()
