#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
uv run --project "$project" --frozen --quiet aican-authorize
voxtral="${AICAN_SPEECH_SYNTHESIS__OPENAI__URL:-http://127.0.0.1:8123}"
this_machine='^https?://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]+)?(/.*)?$'
if [[ "$voxtral" =~ $this_machine ]]; then
  trap '"$project/scripts/voxtral.sh" stop' EXIT
  if ! curl --silent --fail --max-time 2 "$voxtral/health" >/dev/null; then
    echo "Voxtral is starting in the background, it takes about two minutes; the bridge says when the voice is ready." >&2
    "$project/scripts/voxtral.sh" start --no-block
  fi
fi
environment_file="${XDG_CONFIG_HOME:-$HOME/.config}/aican/environment"
environment='{}'
if [[ -f "$environment_file" ]]; then
  environment="$(jq --raw-input --null-input '
    [inputs
      | select(test("^[A-Za-z_][A-Za-z0-9_]*="))
      | capture("^(?<key>[^=]+)=(?<value>.*)$")
      | {(.key): (.value | sub("^\"(?<inner>.*)\"$"; "\(.inner)"))}]
    | add // {}' "$environment_file")"
fi
tools="$(uv run --project "$project" --frozen --quiet aican-claude-settings --project "$project" --mcp-servers)"
config="${XDG_RUNTIME_DIR:-/tmp}/aican-mcp.json"
jq --null-input --arg project "$project" --arg pid "$$" --argjson environment "$environment" --argjson tools "$tools" '
  ($environment | to_entries | any(
    ((.key | test("^OTEL_EXPORTER_OTLP_(TRACES_|METRICS_|LOGS_)?ENDPOINT$")) and .value != "")
    or ((.key | test("^OTEL_(TRACES|METRICS|LOGS)_EXPORTER$")) and .value != "" and .value != "none")
  )) as $otel
  | (($environment.SENTRY_DSN // "") != "") as $sentry
  | {
      mcpServers: ($tools.mcpServers + {
        voice: {
          command: ($project + "/scripts/with-cuda.sh"),
          args: (["uv", "run", "--project", $project, "--frozen", "--quiet", "--extra", "cuda"]
            + (if $otel then ["--extra", "otel"] else [] end)
            + (if $sentry then ["--extra", "sentry"] else [] end)
            + (if $otel then ["opentelemetry-instrument"] else [] end)
            + ["aican-channel"]),
          env: ((if $otel then {OTEL_SERVICE_NAME: "aican"} else {} end) + $environment + {AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID: $pid}),
          alwaysLoad: true
        }
      })
    }' >"$config"
settings="${XDG_RUNTIME_DIR:-/tmp}/aican-settings.json"
uv run --project "$project" --frozen --quiet aican-claude-settings --project "$project" >"$settings"
env --default-signal=INT,QUIT claude --mcp-config "$config" --settings "$settings" --allowedTools mcp__voice__reply mcp__voice__end_session mcp__voice__board mcp__voice__play --dangerously-load-development-channels server:voice "$@" <&0 &
claude_pid=$!
trap 'kill -INT "$claude_pid" 2>/dev/null || true' INT
trap 'kill -TERM "$claude_pid" 2>/dev/null || true' TERM
trap 'kill -HUP "$claude_pid" 2>/dev/null || true' HUP
status=0
while true; do
  wait "$claude_pid" && status=0 || status=$?
  if ! kill -0 "$claude_pid" 2>/dev/null; then
    break
  fi
done
exit "$status"
