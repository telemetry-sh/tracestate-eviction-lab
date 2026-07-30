from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parents[1]

DEFAULTS = {
    "startingMembers": 29,
    "addedHops": 4,
    "hintPosition": 29,
    "criticalTraces": 1000,
    "fallbackPercent": 5,
}

LIMITS = {
    "startingMembers": (20, 32),
    "addedHops": (0, 12),
    "hintPosition": (1, 32),
    "criticalTraces": (100, 5000),
    "fallbackPercent": (1, 25),
}


def normalize_config(raw: dict[str, Any] | None = None) -> dict[str, int]:
    raw = raw or {}
    config: dict[str, int] = {}
    for key, default in DEFAULTS.items():
        low, high = LIMITS[key]
        try:
            value = int(raw.get(key, default))
        except (TypeError, ValueError):
            value = default
        config[key] = min(high, max(low, value))
    config["hintPosition"] = min(config["hintPosition"], config["startingMembers"])
    return config


def run_model(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    config = normalize_config(raw)
    binary = os.environ.get("DHALL_TO_JSON_BIN") or shutil.which("dhall-to-json")
    if not binary:
        raise RuntimeError("dhall-to-json was not found; install dhall-json")

    expression = (
        "let model = ./model/tracestate.dhall "
        "in model "
        f"{{ startingMembers = {config['startingMembers']}, "
        f"addedHops = {config['addedHops']}, "
        f"hintPosition = {config['hintPosition']}, "
        f"criticalTraces = {config['criticalTraces']}, "
        f"fallbackPercent = {config['fallbackPercent']} }}"
    )
    completed = subprocess.run(
        [binary, "--compact"],
        input=expression,
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    payload = json.loads(completed.stdout)
    return enrich_model(payload)


def _initial_members(config: dict[str, int]) -> list[dict[str, Any]]:
    members = [
        {
            "key": f"v{index:02d}",
            "value": f"s{index:02d}",
            "kind": "vendor",
            "originalPosition": index,
        }
        for index in range(1, config["startingMembers"] + 1)
    ]
    hint_index = config["hintPosition"] - 1
    members[hint_index] = {
        "key": "vendor",
        "value": "keep",
        "kind": "sampling-hint",
        "originalPosition": config["hintPosition"],
    }
    return members


def _header(members: list[dict[str, Any]]) -> str:
    return ",".join(f"{member['key']}={member['value']}" for member in members)


def _snapshots(config: dict[str, int]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    current = _initial_members(config)
    snapshots: list[dict[str, Any]] = [
        {
            "hop": 0,
            "service": "origin",
            "incoming": None,
            "outgoing": _header(current),
            "members": current,
            "evicted": [],
            "hintPresent": True,
        }
    ]
    evicted_all: list[dict[str, Any]] = []
    for hop in range(1, config["addedHops"] + 1):
        incoming = current
        new_member = {
            "key": f"hop{hop:02d}",
            "value": f"p{hop:02d}",
            "kind": "proxy",
            "originalPosition": 0,
        }
        candidate = [new_member] + current
        evicted = candidate[32:]
        current = candidate[:32]
        evicted_all.extend(evicted)
        snapshots.append(
            {
                "hop": hop,
                "service": f"proxy-{hop:02d}",
                "incoming": _header(incoming),
                "outgoing": _header(current),
                "members": current,
                "evicted": evicted,
                "hintPresent": any(
                    member["kind"] == "sampling-hint" for member in current
                ),
            }
        )
    return snapshots, evicted_all


def enrich_model(payload: dict[str, Any]) -> dict[str, Any]:
    config = payload["config"]
    summary = payload["summary"]
    snapshots, evicted = _snapshots(config)
    hint_survives = summary["hintSurvives"]
    intended = summary["intendedKeptTraces"]
    fallback_kept = (intended * config["fallbackPercent"]) // 100
    downstream_kept = intended if hint_survives else fallback_kept
    lost = intended - downstream_kept

    summary.update(
        {
            "downstreamKeptTraces": downstream_kept,
            "lostCriticalTraces": lost,
            "upstreamKeepBasisPoints": 10000,
            "downstreamKeepBasisPoints": (downstream_kept * 10000) // intended,
            "intentLossBasisPoints": (lost * 10000) // intended,
            "samplingHintEvicted": not hint_survives,
        }
    )
    payload["snapshots"] = snapshots
    payload["initialMembers"] = snapshots[0]["members"]
    payload["finalMembersList"] = snapshots[-1]["members"]
    payload["evictedMemberList"] = evicted
    payload["queries"] = [
        {
            "id": "upstream",
            "title": 'tracestate contains "vendor=keep"',
            "count": intended,
            "basisPoints": 10000,
            "verdict": "upstream sampling intent",
        },
        {
            "id": "downstream",
            "title": "collector decision = sampled",
            "count": downstream_kept,
            "basisPoints": summary["downstreamKeepBasisPoints"],
            "verdict": (
                "keep hint preserved"
                if hint_survives
                else f"{config['fallbackPercent']}% fallback after hint eviction"
            ),
        },
        {
            "id": "lost",
            "title": "sampling intent lost at boundary",
            "count": lost,
            "basisPoints": summary["intentLossBasisPoints"],
            "verdict": "critical traces absent downstream",
        },
    ]
    return payload


def _attribute(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        encoded = {"boolValue": value}
    elif isinstance(value, int):
        encoded = {"intValue": str(value)}
    else:
        encoded = {"stringValue": str(value)}
    return {"key": key, "value": encoded}


def _trace_id() -> str:
    return "7a11ce5a7e0000000000000000000001"


def _span_id(index: int) -> str:
    return f"{index:016x}"


def build_telemetry(model: dict[str, Any]) -> dict[str, Any]:
    summary = model["summary"]
    config = model["config"]
    trace_id = _trace_id()
    spans: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []

    for index, snapshot in enumerate(model["snapshots"], start=1):
        span_id = _span_id(index)
        attributes = [
            _attribute("server.address", snapshot["service"]),
            _attribute("http.request.method", "POST"),
            _attribute("http.route", "/payments/authorize"),
            _attribute("lab.tracestate.member_count", len(snapshot["members"])),
            _attribute("lab.sampling_hint.present", snapshot["hintPresent"]),
            _attribute("lab.tracestate.outgoing", snapshot["outgoing"]),
        ]
        if snapshot["incoming"] is not None:
            attributes.append(
                _attribute("lab.tracestate.incoming", snapshot["incoming"])
            )
        events: list[dict[str, Any]] = []
        if snapshot["evicted"]:
            evicted_keys = ",".join(member["key"] for member in snapshot["evicted"])
            events.append(
                {
                    "timeUnixNano": str(1_729_000_000_050_000_000 + index),
                    "name": "tracestate.member.evicted",
                    "attributes": [
                        _attribute("tracestate.evicted.keys", evicted_keys),
                        _attribute(
                            "sampling.hint.evicted",
                            any(
                                member["kind"] == "sampling-hint"
                                for member in snapshot["evicted"]
                            ),
                        ),
                    ],
                }
            )
            logs.append(
                {
                    "timeUnixNano": str(1_729_000_000_050_000_000 + index),
                    "observedTimeUnixNano": str(
                        1_729_000_000_050_001_000 + index
                    ),
                    "severityNumber": 13,
                    "severityText": "WARN",
                    "body": {"stringValue": "tracestate member evicted at proxy"},
                    "traceId": trace_id,
                    "spanId": span_id,
                    "attributes": [
                        _attribute("event.name", "tracestate.member.evicted"),
                        _attribute("proxy.hop", snapshot["hop"]),
                        _attribute("tracestate.evicted.keys", evicted_keys),
                    ],
                }
            )
        spans.append(
            {
                "traceId": trace_id,
                "spanId": span_id,
                "parentSpanId": "" if index == 1 else _span_id(index - 1),
                "traceState": snapshot["outgoing"],
                "name": f"{snapshot['service']} POST /payments/authorize",
                "kind": "SPAN_KIND_SERVER",
                "startTimeUnixNano": str(1_729_000_000_000_000_000 + index),
                "endTimeUnixNano": str(1_729_000_000_080_000_000 + index),
                "attributes": attributes,
                "events": events,
                "status": {"code": "STATUS_CODE_UNSET"},
            }
        )

    if summary["samplingHintEvicted"]:
        boundary_index = next(
            (
                index
                for index, snapshot in enumerate(model["snapshots"], start=1)
                if not snapshot["hintPresent"]
            ),
            len(model["snapshots"]),
        )
        logs.append(
            {
                "timeUnixNano": "1729000000900000000",
                "observedTimeUnixNano": "1729000000900001000",
                "severityNumber": 9,
                "severityText": "INFO",
                "body": {"stringValue": "sampling hint missing; fallback applied"},
                "traceId": trace_id,
                "spanId": _span_id(boundary_index),
                "attributes": [
                    _attribute("event.name", "sampling.fallback.applied"),
                    _attribute("sampling.fallback.percent", config["fallbackPercent"]),
                    _attribute(
                        "sampling.intended_traces", summary["intendedKeptTraces"]
                    ),
                    _attribute(
                        "sampling.downstream_kept",
                        summary["downstreamKeptTraces"],
                    ),
                ],
            }
        )

    resource = {
        "attributes": [
            _attribute("service.name", "payments-edge"),
            _attribute("service.version", "4.6.0"),
            _attribute("deployment.environment.name", "tracestate-lab"),
            _attribute("lab.model.language", "dhall"),
        ]
    }
    scope = {"name": "telemetry-sh.tracestate-eviction", "version": "1.0.0"}
    metric_values = [
        (
            "lab.sampling.intent",
            "Critical traces carrying upstream keep intent",
            summary["intendedKeptTraces"],
        ),
        (
            "lab.sampling.downstream_kept",
            "Critical traces retained by the downstream collector",
            summary["downstreamKeptTraces"],
        ),
        (
            "lab.sampling.intent_lost",
            "Critical traces lost after propagation",
            summary["lostCriticalTraces"],
        ),
        (
            "lab.tracestate.member.evictions",
            "Tracestate members removed at propagation boundaries",
            summary["evictedMembers"],
        ),
    ]
    metrics = [
        {
            "name": name,
            "description": description,
            "unit": "{trace}" if "sampling" in name else "{member}",
            "sum": {
                "aggregationTemporality": "AGGREGATION_TEMPORALITY_CUMULATIVE",
                "isMonotonic": True,
                "dataPoints": [
                    {
                        "timeUnixNano": "1729000060000000000",
                        "asInt": str(value),
                    }
                ],
            },
        }
        for name, description, value in metric_values
    ]
    return {
        "resourceSpans": [
            {"resource": resource, "scopeSpans": [{"scope": scope, "spans": spans}]}
        ],
        "resourceMetrics": [
            {
                "resource": resource,
                "scopeMetrics": [{"scope": scope, "metrics": metrics}],
            }
        ],
        "resourceLogs": [
            {
                "resource": resource,
                "scopeLogs": [{"scope": scope, "logRecords": logs}],
            }
        ],
        "diagnostic": {
            "upstreamIntended": summary["intendedKeptTraces"],
            "downstreamKept": summary["downstreamKeptTraces"],
            "lostCriticalTraces": summary["lostCriticalTraces"],
            "evictedMembers": summary["evictedMembers"],
            "samplingHintEvicted": summary["samplingHintEvicted"],
            "representativeSpans": len(spans),
            "correlatedLogs": len(logs),
        },
    }


def simulate(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    model = run_model(raw)
    model["telemetry"] = build_telemetry(model)["diagnostic"]
    return model
