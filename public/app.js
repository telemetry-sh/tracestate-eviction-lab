const defaults = {
  startingMembers: 29,
  addedHops: 4,
  hintPosition: 29,
  criticalTraces: 1000,
  fallbackPercent: 5,
};

const controls = Object.fromEntries(
  Object.keys(defaults).map((key) => [key, document.getElementById(key)]),
);

const state = {
  model: null,
  telemetry: null,
  activeTab: "trace",
  timer: null,
};

function formatInt(value) {
  return Number(value).toLocaleString("en-US");
}

function currentConfig() {
  return Object.fromEntries(
    Object.entries(controls).map(([key, control]) => [key, Number(control.value)]),
  );
}

function updateLabels() {
  const initial = Number(controls.startingMembers.value);
  controls.hintPosition.max = String(initial);
  if (Number(controls.hintPosition.value) > initial) {
    controls.hintPosition.value = String(initial);
  }
  setText("startingMembersValue", initial);
  setText("addedHopsValue", controls.addedHops.value);
  setText("hintPositionValue", controls.hintPosition.value);
  setText("criticalTracesValue", formatInt(controls.criticalTraces.value));
  setText("fallbackPercentValue", `${controls.fallbackPercent.value}%`);
}

function queryString() {
  return new URLSearchParams(currentConfig()).toString();
}

async function evaluate() {
  document.body.classList.add("loading");
  try {
    const suffix = queryString();
    const [modelResponse, telemetryResponse] = await Promise.all([
      fetch(`/api/simulate?${suffix}`),
      fetch(`/api/telemetry?${suffix}`),
    ]);
    if (!modelResponse.ok || !telemetryResponse.ok) {
      throw new Error("The Dhall model service returned an error.");
    }
    state.model = await modelResponse.json();
    state.telemetry = await telemetryResponse.json();
    render();
  } catch (error) {
    document.getElementById("payloadView").textContent = error.message;
  } finally {
    document.body.classList.remove("loading");
  }
}

function scheduleEvaluation() {
  updateLabels();
  window.clearTimeout(state.timer);
  state.timer = window.setTimeout(evaluate, 90);
}

function render() {
  const { summary, config, snapshots } = state.model;
  const diagnostic = state.telemetry.diagnostic;
  const survives = summary.hintSurvives;

  setText("upstreamHero", formatInt(summary.intendedKeptTraces));
  setText("downstreamHero", formatInt(summary.downstreamKeptTraces));
  setText("heroHopCount", `${config.addedHops} ${config.addedHops === 1 ? "proxy" : "proxies"}`);
  setText(
    "heroEviction",
    `${summary.evictedMembers} ${summary.evictedMembers === 1 ? "member" : "members"} evicted`,
  );
  setText("statusText", survives ? "HINT PRESERVED" : "HINT EVICTED");
  setText(
    "positionText",
    `position ${summary.effectiveHintPosition} / capacity ${summary.capacity}`,
  );
  document.getElementById("statusStamp").classList.toggle("safe", survives);

  setText("initialCount", config.startingMembers);
  setText("finalCount", summary.finalMembers);
  setText(
    "prependSummary",
    `${config.addedHops} new ${config.addedHops === 1 ? "member enters" : "members enter"} from the left`,
  );
  renderMembers("initialMembers", state.model.initialMembers, true);
  renderMembers("finalMembers", state.model.finalMembersList, false);
  renderPrepends(config.addedHops);
  setText(
    "evictedKeys",
    state.model.evictedMemberList.length
      ? state.model.evictedMemberList.map((item) => `${item.key}=${item.value}`).join(", ")
      : "none",
  );
  renderJourney(snapshots);

  setText("upstreamCount", formatInt(summary.intendedKeptTraces));
  setText("downstreamCount", formatInt(summary.downstreamKeptTraces));
  setText("lostCount", formatInt(summary.lostCriticalTraces));
  document.getElementById("upstreamMeter").style.width = "100%";
  document.getElementById("downstreamMeter").style.width = `${summary.downstreamKeepBasisPoints / 100}%`;
  document.getElementById("lostMeter").style.width = `${summary.intentLossBasisPoints / 100}%`;
  setText(
    "fallbackLabel",
    survives
      ? "explicit keep hint preserved"
      : `${config.fallbackPercent}% fallback after hint eviction`,
  );
  setText(
    "lossLabel",
    `${(summary.intentLossBasisPoints / 100).toFixed(0)}% of critical traces absent`,
  );

  setText("spanEvidence", diagnostic.representativeSpans);
  setText("logEvidence", diagnostic.correlatedLogs);
  setText("evictionEvidence", diagnostic.evictedMembers);
  renderPayload();
}

function renderMembers(targetId, members, showEmpty) {
  const target = document.getElementById(targetId);
  target.replaceChildren();
  const slots = showEmpty ? 32 : Math.max(32, members.length);
  for (let index = 0; index < slots; index += 1) {
    const member = members[index];
    const cell = document.createElement("span");
    if (!member) {
      cell.className = "member empty";
      cell.textContent = String(index + 1).padStart(2, "0");
      cell.title = `position ${index + 1}: available`;
    } else {
      cell.className = `member ${member.kind}`;
      cell.textContent =
        member.kind === "sampling-hint" ? "KEEP" : member.key.toUpperCase();
      cell.title = `position ${index + 1}: ${member.key}=${member.value}`;
    }
    target.appendChild(cell);
  }
}

function renderPrepends(count) {
  const target = document.getElementById("prependMembers");
  target.replaceChildren();
  for (let hop = count; hop >= 1; hop -= 1) {
    const cell = document.createElement("span");
    cell.textContent = `H${String(hop).padStart(2, "0")}`;
    cell.title = `hop${String(hop).padStart(2, "0")}=p${String(hop).padStart(2, "0")}`;
    target.appendChild(cell);
  }
}

function renderJourney(snapshots) {
  const journey = document.getElementById("journey");
  journey.replaceChildren();
  snapshots.forEach((snapshot, index) => {
    const card = document.createElement("article");
    const evictedHint = snapshot.evicted.some(
      (member) => member.kind === "sampling-hint",
    );
    if (evictedHint) card.classList.add("fault-hop");
    if (snapshot.hintPresent) card.classList.add("hint-present");

    const hop = document.createElement("span");
    hop.textContent = index === 0 ? "ORIGIN" : `HOP ${snapshot.hop}`;
    const service = document.createElement("strong");
    service.textContent = snapshot.service;
    const status = document.createElement("b");
    status.textContent = snapshot.hintPresent ? "KEEP PRESENT" : "KEEP MISSING";
    const count = document.createElement("small");
    count.textContent = `${snapshot.members.length}/32 members`;
    const evicted = document.createElement("p");
    evicted.textContent = snapshot.evicted.length
      ? `evicted: ${snapshot.evicted.map((item) => item.key).join(", ")}`
      : "no truncation";
    card.append(hop, service, status, count, evicted);
    journey.appendChild(card);

    if (index < snapshots.length - 1) {
      const arrow = document.createElement("i");
      arrow.textContent = "→";
      journey.appendChild(arrow);
    }
  });
}

function renderPayload() {
  if (!state.telemetry) return;
  let payload;
  if (state.activeTab === "trace") {
    payload = state.telemetry.resourceSpans[0].scopeSpans[0];
  } else if (state.activeTab === "metric") {
    payload = state.telemetry.resourceMetrics[0].scopeMetrics[0];
  } else {
    payload = state.telemetry.resourceLogs[0].scopeLogs[0];
  }
  document.getElementById("payloadView").textContent = JSON.stringify(payload, null, 2);
}

function setText(id, value) {
  document.getElementById(id).textContent = value;
}

Object.values(controls).forEach((control) => {
  control.addEventListener("input", scheduleEvaluation);
});

document.getElementById("resetButton").addEventListener("click", () => {
  Object.entries(defaults).forEach(([key, value]) => {
    controls[key].value = String(value);
  });
  updateLabels();
  evaluate();
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    state.activeTab = tab.dataset.tab;
    document.querySelectorAll(".tab").forEach((candidate) => {
      const active = candidate === tab;
      candidate.classList.toggle("active", active);
      candidate.setAttribute("aria-selected", String(active));
    });
    renderPayload();
  });
});

updateLabels();
evaluate();
