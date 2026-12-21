#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."

.venv/bin/python -m compileall -q bridge tests
.venv/bin/python -m unittest discover -s tests -v
