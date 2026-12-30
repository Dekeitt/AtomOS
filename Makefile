PYTHON ?= python3
.PHONY: build test bench run clean
build:
	$(PYTHON) tools/build.py
test:
	$(PYTHON) -m unittest discover -s tests -v
bench:
	$(PYTHON) tools/bench.py
run: build
	$(PYTHON) tools/run.py
clean:
	rm -rf build
