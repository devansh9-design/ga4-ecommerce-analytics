# Thin wrapper around tasks.py (which also works on Windows without make).
PY ?= python
.PHONY: setup models profile export stats readme costs lint test app all
setup models profile export stats readme costs lint test app all:
	$(PY) tasks.py $@
