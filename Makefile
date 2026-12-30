PYTHON ?= python3
.PHONY: board compare flash build oled oled-spi desktop apps test bench bench-oled bench-desktop bench-apps sizemap run demo demo-desktop demo-apps desktop-run apps-run clean
build:
	$(PYTHON) tools/build.py
oled:
	$(PYTHON) tools/build.py --profile oled
oled-spi:
	$(PYTHON) tools/build.py --profile oled-spi
desktop:
	$(PYTHON) tools/build.py --profile desktop
apps:
	$(PYTHON) tools/build.py --profile apps
test:
	$(PYTHON) -m unittest discover -s tests -v
bench:
	$(PYTHON) tools/bench.py
bench-oled:
	$(PYTHON) tools/bench_oled.py
bench-desktop:
	$(PYTHON) tools/bench_desktop.py
bench-apps:
	$(PYTHON) tools/bench_apps.py
compare:
	$(PYTHON) tools/compare.py $(if $(SOURCES),--sources $(SOURCES))
board:
	$(PYTHON) tools/board.py
flash:
	$(PYTHON) tools/flash.py
sizemap:
	$(PYTHON) tools/sizemap.py
demo-apps: apps
	$(PYTHON) tools/bench_apps.py --captures build/apps-captures
apps-run: apps
	$(PYTHON) tools/run_desktop.py --apps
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
