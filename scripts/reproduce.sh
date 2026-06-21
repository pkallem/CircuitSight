#!/bin/sh
# Train, calibrate and run every experiment from scratch.
set -e
cd "$(dirname "$0")/.."
PY=.venv/bin/python
$PY -m circuitsight.vision.train --images 6000 --steps 8000
$PY -m circuitsight.bench.evaluate calibrate --cases 200
$PY -m circuitsight.bench.evaluate vision --cases 100
$PY -m circuitsight.bench.evaluate active --cases 100
$PY -m circuitsight.bench.evaluate controlled --cases 200
$PY -m circuitsight.bench.evaluate controlled --cases 200 --miscalibrated
$PY -m circuitsight.bench.evaluate controlled --cases 200 --k 400
$PY scripts/failure_analysis.py
$PY -m circuitsight.bench.dataset --out data/benchmark --per-split 50
$PY scripts/make_report.py
