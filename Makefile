PYTHON ?= python3
.PHONY: build oled oled-spi desktop test bench bench-oled bench-desktop run demo demo-desktop desktop-run clean
build:
	$(PYTHON) tools/build.py
oled:
	$(PYTHON) tools/build.py --profile oled
oled-spi:
	$(PYTHON) tools/build.py --profile oled-spi
desktop:
	$(PYTHON) tools/build.py --profile desktop
test:
	$(PYTHON) -m unittest discover -s tests -v
bench:
	$(PYTHON) tools/bench.py
bench-oled:
	$(PYTHON) tools/bench_oled.py
bench-desktop:
	$(PYTHON) tools/bench_desktop.py
demo-desktop: desktop
	$(PYTHON) tools/bench_desktop.py --captures build/desktop-captures
desktop-run: desktop
	$(PYTHON) tools/run_desktop.py
demo: oled
	$(PYTHON) tools/bench_oled.py --capture build/atom-screen.png
run: build
	$(PYTHON) tools/run.py
clean:
	rm -rf build
