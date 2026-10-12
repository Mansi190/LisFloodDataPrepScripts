#!/bin/bash
# Prepared for five stations; run only after reviewing FOLLOW_UP.md.
# CAL_6 then CAL_7 must complete upstream before downstream stations start.
set -euo pipefail
CAL="$(cd "$(dirname "$0")" && pwd)"
LISCAL="${LISCAL:-$(dirname "$(dirname "$CAL")")/lisflood-calibration}"
if [ -n "${LISFLOOD_PYTHON:-}" ]; then
    PYTHON="$LISFLOOD_PYTHON"
elif [ -x /opt/homebrew/Caskroom/miniconda/base/envs/lisflood/bin/python ]; then
    PYTHON=/opt/homebrew/Caskroom/miniconda/base/envs/lisflood/bin/python
else
    PYTHON="$(command -v python)"  # Activate the lisflood environment first on Ubuntu.
fi
export PYTHONDONTWRITEBYTECODE=1
exec "$PYTHON" -u "$CAL/run_calibration.py" "$@"
