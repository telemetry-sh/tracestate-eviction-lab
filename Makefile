DHALL_TO_JSON ?= dhall-to-json
PYTHON ?= python3
PORT ?= 3000

.PHONY: check model-test python-test js-test run

check: model-test python-test js-test

model-test:
	printf '%s\n' \
		'let model = ./model/tracestate.dhall in model { startingMembers = 29, addedHops = 4, hintPosition = 29, criticalTraces = 1000, fallbackPercent = 5 }' \
		| $(DHALL_TO_JSON) \
		| $(PYTHON) -c 'import json,sys; d=json.load(sys.stdin); assert d["summary"]["hintSurvives"] is False; assert d["summary"]["evictedMembers"] == 1; assert d["summary"]["effectiveHintPosition"] == 33'
	printf '%s\n' \
		'let model = ./model/tracestate.dhall in model { startingMembers = 28, addedHops = 4, hintPosition = 28, criticalTraces = 1000, fallbackPercent = 5 }' \
		| $(DHALL_TO_JSON) \
		| $(PYTHON) -c 'import json,sys; d=json.load(sys.stdin); assert d["summary"]["hintSurvives"] is True; assert d["summary"]["finalMembers"] == 32'

python-test:
	PYTHONPATH=. DHALL_TO_JSON_BIN=$(DHALL_TO_JSON) \
		$(PYTHON) -m unittest discover -s tests -v

js-test:
	node --check public/app.js

run:
	PORT=$(PORT) PYTHONPATH=. DHALL_TO_JSON_BIN=$(DHALL_TO_JSON) \
		$(PYTHON) -m service.server
