#!/bin/bash
# 30-second demo: the toolchain catches planted bugs. Record it with asciinema (see PROMOTION.md).
set -v
python3 axon.py check examples/buggy.ax | head -20
python3 axon.py test examples/buggy.ax 2>/dev/null | head -25
python3 axon.py prove examples/v06.ax | head -12
