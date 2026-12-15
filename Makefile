CC ?= gcc
CFLAGS ?= -O2 -g -Wall -Wextra -Wpedantic -Werror -std=c11 \
	-D_GNU_SOURCE -pthread -Isrc
LDFLAGS ?= -pthread -lrt -lm

COMMON := src/protocol.c src/shm.c src/platform.c src/safety.c src/telemetry.c \
	src/probe.c

.PHONY: all clean test demo baseline contention report compare verify qnx qnx-report

all: bin/rt_tube_executor bin/mock_planner bin/baseline_inline bin/test_safety

bin:
	mkdir -p bin

bin/rt_tube_executor: src/rt_tube_executor.c $(COMMON) | bin
	$(CC) $(CFLAGS) $^ -o $@ $(LDFLAGS)

bin/mock_planner: src/mock_planner.c $(COMMON) | bin
	$(CC) $(CFLAGS) $^ -o $@ $(LDFLAGS)

bin/baseline_inline: src/baseline_inline.c $(COMMON) | bin
	$(CC) $(CFLAGS) $^ -o $@ $(LDFLAGS)

bin/test_safety: tests/test_safety.c src/protocol.c src/safety.c src/probe.c \
	src/platform.c | bin
	$(CC) $(CFLAGS) $^ -o $@ $(LDFLAGS)

test: bin/test_safety
	./bin/test_safety

demo: all
	python3 tools/run_scenario.py --outdir results

baseline: all
	python3 tools/run_baseline.py --outdir results

compare: all
	python3 tools/run_baseline.py --outdir results
	python3 tools/run_scenario.py --outdir results

contention: all
	python3 tools/run_contention.py --outdir results/contention

verify: all
	rm -rf /tmp/qss_verify
	python3 tools/run_scenario.py --outdir /tmp/qss_verify/failover
	python3 tools/run_baseline.py --outdir /tmp/qss_verify/baseline
	python3 tools/run_contention.py --outdir /tmp/qss_verify/contention
	python3 tools/check_results.py --root /tmp/qss_verify

report:
	python3 tools/report_from_telemetry.py \
		--telemetry results/telemetry.csv \
		--events results/events.csv \
		--ready results/ready.txt \
		--outdir results --variant failover \
		--baseline-summary results/baseline_summary.json \
		--baseline-telemetry results/baseline_telemetry.csv \
		--baseline-events results/baseline_events.csv \
		--baseline-href baseline_report.html

qnx-report:
	python3 tools/report_from_telemetry.py \
		--telemetry results/qnx_baseline/baseline_telemetry.csv \
		--events results/qnx_baseline/events.csv \
		--ready results/qnx_baseline/baseline_ready.txt \
		--outdir results/qnx_baseline --variant baseline \
		--title "Deterministic Safety Shell — QNX 8.0 inline baseline" \
		--subtitle "QSTI for QEMU · 2 s inline stall" \
		--animation-label "QNX 8.0 inline baseline · inference inline in the 100 Hz control thread"
	python3 tools/report_from_telemetry.py \
		--telemetry results/qnx_failover/telemetry.csv \
		--events results/qnx_failover/events.csv \
		--ready results/qnx_failover/ready.txt \
		--outdir results/qnx_failover --variant qnx \
		--baseline-summary results/qnx_baseline/summary.json \
		--baseline-telemetry results/qnx_baseline/baseline_telemetry.csv \
		--baseline-events results/qnx_baseline/events.csv \
		--baseline-label "QNX 8.0 inline baseline" \
		--baseline-href ../qnx_baseline/report.html

qnx:
	$(MAKE) -f Makefile.qnx

clean:
	rm -rf bin results/*.csv results/*.json results/*.txt results/*.log \
		results/report.html results/planner_events.txt results/baseline_report.html
	rm -f results/contention/*.csv results/contention/*.json \
		results/contention/*.txt results/contention/*.log \
		results/contention/*.html
