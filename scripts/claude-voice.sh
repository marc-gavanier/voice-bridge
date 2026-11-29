#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
uv run --project "$project" --frozen --quiet voice-bridge-authorize
voxtral="${VOICE_BRIDGE_SPEECH_SYNTHESIS__OPENAI__URL:-http://127.0.0.1:8123}"
if ! curl --silent --fail --max-time 2 "$voxtral/health" >/dev/null; then
  echo "Waiting for Voxtral to be ready, it takes about two minutes; the voice session starts right after." >&2
  if ! "$project/scripts/voxtral.sh" start; then
    echo "Voxtral did not become ready, the voice session does not start: see $project/scripts/voxtral.sh logs" >&2
    exit 1
  fi
  echo "Voxtral is ready." >&2
fi
environment_file="${XDG_CONFIG_HOME:-$HOME/.config}/voice-bridge/environment"
environment='{}'
if [[ -f "$environment_file" ]]; then
  environment="$(jq --raw-input --null-input '
    [inputs
      | select(test("^[A-Za-z_][A-Za-z0-9_]*="))
      | capture("^(?<key>[^=]+)=(?<value>.*)$")
      | {(.key): (.value | sub("^\"(?<inner>.*)\"$"; "\(.inner)"))}]
    | add // {}' "$environment_file")"
fi
tools="$(uv run --project "$project" --frozen --quiet voice-bridge-claude-settings --project "$project" --mcp-servers)"
config="${XDG_RUNTIME_DIR:-/tmp}/voice-bridge-mcp.json"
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
            + ["voice-bridge-channel"]),
          env: ((if $otel then {OTEL_SERVICE_NAME: "voice-bridge"} else {} end) + $environment + {VOICE_BRIDGE_ASSISTANT__CLAUDE_CODE__CLAUDE_PID: $pid}),
          alwaysLoad: true
        }
      })
    }' >"$config"
settings="${XDG_RUNTIME_DIR:-/tmp}/voice-bridge-settings.json"
uv run --project "$project" --frozen --quiet voice-bridge-claude-settings --project "$project" >"$settings"
exec claude --mcp-config "$config" --settings "$settings" --allowedTools mcp__voice__reply mcp__voice__end_session mcp__voice__board mcp__voice__play --dangerously-load-development-channels server:voice "$@"
