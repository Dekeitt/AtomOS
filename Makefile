PYTHON ?= python3
.PHONY: board compare flash build oled oled-spi desktop apps lowpower test bench bench-oled bench-desktop bench-apps bench-power sizemap coverage boot-others run demo demo-desktop demo-apps desktop-run apps-run lowpower-run clean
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
lowpower:
	$(PYTHON) tools/build.py --profile lowpower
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
coverage:
	$(PYTHON) tools/coverage.py
boot-others:
	$(PYTHON) tools/boot_others.py
bench-power:
	$(PYTHON) tools/bench_power.py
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
lowpower-run: lowpower
	$(PYTHON) tools/run_desktop.py --low-power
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
