#!/usr/bin/env bash
set -euo pipefail

project_dir="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python_cmd="${PYTHON:-python3}"

if ! command -v "$python_cmd" >/dev/null 2>&1; then
    printf '%s\n' 'Python 3.10+ is required. Install python3 and python3-venv, then run this script again.' >&2
    exit 1
fi
if ! "$python_cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    printf '%s\n' 'Python 3.10+ is required.' >&2
    exit 1
fi

venv_python="$project_dir/.venv-linux/bin/python"
if [[ ! -x "$venv_python" ]]; then
    if ! "$python_cmd" -m venv "$project_dir/.venv-linux"; then
        printf '%s\n' 'Could not create the local environment. On Ubuntu/Debian install python3-venv and try again.' >&2
        exit 1
    fi
fi
if ! "$venv_python" -c 'import packaging.version' >/dev/null 2>&1; then
    "$venv_python" -m pip install --disable-pip-version-check -r "$project_dir/source/requirements.txt"
fi

exec "$venv_python" "$project_dir/source/main.py" "$@"
