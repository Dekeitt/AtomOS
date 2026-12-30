PYTHON ?= python3
.PHONY: build oled oled-spi test bench bench-oled run demo clean
build:
	$(PYTHON) tools/build.py
oled:
	$(PYTHON) tools/build.py --profile oled
oled-spi:
	$(PYTHON) tools/build.py --profile oled-spi
test:
	$(PYTHON) -m unittest discover -s tests -v
bench:
	$(PYTHON) tools/bench.py
bench-oled:
	$(PYTHON) tools/bench_oled.py
demo: oled
	$(PYTHON) tools/bench_oled.py --capture build/atom-screen.png
run: build
	$(PYTHON) tools/run.py
clean:
	rm -rf build
