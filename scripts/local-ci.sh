#!/bin/sh
set -eu

if [ -z "${REPOSITORY:-}" ]; then
  remote_url="$(git remote get-url origin)"
  REPOSITORY="$(
    printf '%s\n' "$remote_url" \
      | sed -E \
          -e 's#^git@github.com:##' \
          -e 's#^https://github.com/##' \
          -e 's#^ssh://git@github.com/##' \
          -e 's#\.git$##'
  )"
  export REPOSITORY
fi

if [ -z "${GITHUB_TOKEN:-${GH_TOKEN:-}}" ] && command -v gh >/dev/null 2>&1; then
  GITHUB_TOKEN="$(gh auth token 2>/dev/null || true)"
  export GITHUB_TOKEN
fi

# The same gate as .github/workflows/test.yml and validate.yml. Run it from a
# Python 3.14 virtual environment with requirements_test.txt installed, on
# Linux or WSL: Home Assistant imports fcntl, so pytest cannot run on native
# Windows. The last two steps need Docker. See docs/operations.md.
ruff check .
ruff format --check .
mypy
pytest -ra --strict-markers
sh scripts/hacs-validate
sh scripts/hassfest
