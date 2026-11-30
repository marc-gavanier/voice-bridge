#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
output="$(realpath "${1:-settings.md}")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
uv run --project "$project" --frozen --quiet python -I -c 'import json; from voice_bridge.configuration.settings import settings_schema; print(json.dumps(settings_schema()))' > "$work/settings.json"
uv run --project "$project" --frozen --quiet generate-schema-doc \
  --config template_name=md \
  --config show_toc=false \
  --config show_breadcrumbs=false \
  --config with_footer=false \
  --config 'template_md_options={"properties_table_columns": ["Property", "Type", "Title/Description"]}' \
  "$work/settings.json" "$work/settings.md" > /dev/null
mv "$work/settings.md" "$output"
