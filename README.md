# Tracestate Eviction Lab

An interactive W3C Trace Context lab about sampling intent that disappears at
a propagation boundary.

At the default settings, a valid `tracestate` starts with 29 members and the
generic `vendor=keep` hint in position 29. Four proxies prepend one member each:

```text
initial hint position          29
members prepended               4
effective hint position        33
W3C member capacity            32
result                    hint evicted
```

The downstream collector no longer sees the explicit keep hint and applies its
5% fallback:

| Observation | Critical traces |
| --- | ---: |
| Upstream keep intent | 1,000 |
| Downstream retained | 50 |
| Intent lost | 950 |

Moving the initial-member control from 29 to 28 leaves the hint at position 32
and preserves all 1,000 critical traces.

## Why this matters

The W3C Trace Context recommendation permits at most 32 `tracestate` members.
When truncation is required, implementations should remove whole entries,
starting at the end of the list. Vendors update their entry by moving it to the
beginning, and new entries are added to the beginning.

This lab uses a deliberately generic vendor hint to isolate that list behavior.
It does not imply that compliant OpenTelemetry SDKs should create invalid
headers. OpenTelemetry propagators must preserve a valid non-empty tracestate,
and current OpenTelemetry probability-sampling information belongs inside the
single `ot` entry.

References:

- [W3C Trace Context: tracestate limits and mutation](https://www.w3.org/TR/trace-context/)
- [OpenTelemetry TraceState handling](https://opentelemetry.io/docs/specs/otel/trace/tracestate-handling/)
- [OpenTelemetry probability sampling](https://opentelemetry.io/docs/specs/otel/trace/tracestate-probability-sampling/)
- [OpenTelemetry Propagators API](https://opentelemetry.io/docs/specs/otel/context/api-propagators/)

## What telemetry.sh adds

The final header only proves that the hint is absent. telemetry.sh can preserve
the evidence needed to explain where it went:

- incoming and outgoing tracestate at every proxy;
- the exact member count and evicted key;
- a boundary span event when truncation occurs;
- trace-correlated eviction and fallback logs;
- upstream sampling intent, downstream retention, and intent-loss metrics;
- resource and instrumentation-scope identity.

The experiment turns a missing downstream trace into an observable propagation
failure.

## Run it

With Docker:

```bash
docker compose up --build
```

Open <http://localhost:3000>.

The compose file uses `linux/amd64` because the pinned upstream Dhall release
publishes its Linux `dhall-to-json` binary for x86-64.

With `dhall-to-json`, Python 3, and Node installed locally:

```bash
make check
make run
```

## API

```bash
curl 'http://localhost:3000/api/simulate?startingMembers=29&addedHops=4&hintPosition=29&criticalTraces=1000&fallbackPercent=5'
curl 'http://localhost:3000/api/telemetry?startingMembers=29&addedHops=4&hintPosition=29&criticalTraces=1000&fallbackPercent=5'
```

The first endpoint returns the typed Dhall model and every header snapshot. The
second returns correlated, OTLP-shaped traces, metrics, and logs.

## Controls

| Parameter | Range | Meaning |
| --- | ---: | --- |
| `startingMembers` | 20–32 | Members before proxy propagation |
| `addedHops` | 0–12 | Proxies that prepend a member |
| `hintPosition` | 1–initial count | Sampling hint position from the left |
| `criticalTraces` | 100–5,000 | Traces carrying upstream keep intent |
| `fallbackPercent` | 1–25 | Sampler rate when the hint is missing |

## Repository map

```text
model/tracestate.dhall  typed capacity and survival model
service/lab.py          header snapshots and OTLP-shaped signal builder
service/server.py       dependency-free HTTP service
public/                 interactive propagation field guide
tests/                  model, correlation, and static checks
```

## Safety

The experiment is deterministic and local. It opens no outbound connections,
uses no credentials, and sends no traffic to another service.

## License

MIT
