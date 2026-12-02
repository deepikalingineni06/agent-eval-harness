.PHONY: install eval gate baseline regress test

# Installs the harness. The two agents are installed from their own repos; see README.
install:
	pip install -e ".[dev]"

# One command, one table.
eval:
	python -m agent_eval run

# What CI runs: evaluate, then fail on a regression against results/baseline.json.
gate:
	python -m agent_eval gate

# Accept the current behaviour as the new baseline. Commit the result.
baseline:
	python -m agent_eval baseline

# Evaluate a deliberately bad change: make regress VARIANT=no-retry
VARIANT ?= no-retry
regress:
	python -m agent_eval regress $(VARIANT)

test:
	pytest -q
