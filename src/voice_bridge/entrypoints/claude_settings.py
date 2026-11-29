import json
import shlex
import sys

from voice_bridge.configuration.settings import load_settings
from voice_bridge.entrypoints.arguments import claude_settings_options
from voice_bridge.entrypoints.tools import declared_tools, ledger
from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import reachable
from voice_bridge.libraries.claude_code.hooks import hook_settings
from voice_bridge.libraries.claude_code.models import model_settings
from voice_bridge.libraries.claude_code.permissions import allow_rules, mcp_servers, permission_settings, server_names


def main() -> None:
    options = claude_settings_options(sys.argv[1:])
    settings = load_settings(options.config)
    accepted = reachable(declared_tools(settings), ledger(settings.command_sheets).load())
    served = {tool.alias: tool.mcp for tool in accepted if tool.mcp is not None}
    names = server_names(served)
    if options.mcp_servers:
        servers = {names[alias]: (server.command, server.args) for alias, server in served.items()}
        _ = sys.stdout.write(json.dumps(mcp_servers(servers)))
        return
    claude_code = settings.assistant.claude_code
    run = ["uv", "run", "--project", str(options.project), "--frozen", "--quiet"]
    log_file = ["--log-file", str(settings.log_file)]
    activity = [*run, "voice-bridge-activity-hook", "--socket", str(claude_code.activity_socket), *log_file]
    tool_hook = [
        *run,
        "voice-bridge-tool-hook",
        "--stop-flag",
        str(claude_code.stop_flag),
        "--language",
        settings.language,
        *log_file,
        *(argument for name in names.values() for argument in ("--server", name)),
    ]
    commands = [tool.command for tool in accepted if tool.command is not None]
    models = model_settings(model=claude_code.model, subagent_model=claude_code.subagent_model)
    hooks = hook_settings(activity=shlex.join(activity), tool=shlex.join(tool_hook))
    permissions = permission_settings(allow_rules(servers=names.values(), commands=commands))
    _ = sys.stdout.write(json.dumps({**hooks, **models, **permissions}))
