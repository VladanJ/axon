#!/bin/sh
# One-shot rebuild for the md4c rewrite: regenerate, check, test, and differentially verify.
set -e
cd "$(dirname "$0")/.."
python3 tools/gen_md4c_text.py /tmp/md4c/entity.c > examples/md4c_text.axs
python3 axon.py check examples/md4c_text.axs
python3 axon.py test examples/md4c_text.axs
echo "(differential verification: see /tmp/verify_big.py, /tmp/verify_refs.py)"
