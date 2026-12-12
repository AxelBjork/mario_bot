#!/bin/sh
# Run from the repository root. Only this evidence directory receives outputs.
set -eu
audit=audits/frozen-742fa87
export PYTHONPATH="$PWD/build/72037deps:$PWD:$PWD/$audit${PYTHONPATH:+:$PYTHONPATH}"
export OPENBLAS_NUM_THREADS=1
python3 "$audit/scan.py" > "$audit/screen.txt"
python3 "$audit/controls.py" > "$audit/controls.txt"
for script in stock retained fit motion sweep interfaces studs
do
    echo "========== $script.py =========="
    python3 "$audit/$script.py"
done > "$audit/results.txt"
python3 "$audit/figures.py"
python3 -m unittest ldraw.cad.test_kart
