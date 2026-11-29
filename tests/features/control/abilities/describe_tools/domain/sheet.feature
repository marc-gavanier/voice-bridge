Feature: Command sheets
  Each declared tool is described by trying its sources in order, without any language model.
  A sheet lists the commands the bridge may later run directly; a tool no source describes has none.

  Rule: The first source that lists commands makes the sheet

    Scenario: A tool whose first source lists commands gets its sheet from it
      Given the source "mcp" lists the commands "start, stop"
      When the sheet of "chrono" is drawn up
      Then the sheet comes from "mcp"

    Scenario: A source that lists nothing gives way to the next
      Given the source "mcp" answers "not declared"
      And the source "dbus" lists the commands "Play, Pause"
      When the sheet of "VLC" is drawn up
      Then the sheet lists the commands "Play, Pause"

  Rule: A tool no source describes has no sheet
    Without a sheet the tool has no direct orders; the assistant may still use it.

    Scenario: Every source failing leaves the tool without a sheet
      Given the source "mcp" answers "not declared"
      And the source "cobra" answers "not recognized"
      When the sheet of "grep" is drawn up
      Then the tool has no sheet

    Scenario: A tool with no source at all has no sheet
      When the sheet of "grep" is drawn up
      Then the tool has no sheet

  Rule: A sheet states its source and every source tried

    Scenario: The sources tried are listed in the order they were tried
      Given the source "mcp" answers "not declared"
      And the source "dbus" answers "not running"
      And the source "cobra" lists the commands "pr, issue"
      When the sheet of "gh" is drawn up
      Then the sheet says it tried "mcp: not declared, dbus: not running, cobra: 2 commands"

  Rule: Every command of a sheet has a name MCP accepts, once

    Scenario: A command whose name MCP refuses is left out
      Given the source "cobra" lists the commands "pr, a:b"
      When the sheet of "gh" is drawn up
      Then the sheet lists the commands "pr"

    Scenario: Of two commands with the same name, the first is kept
      Given the source "dbus" lists the commands "Play, Play"
      When the sheet of "VLC" is drawn up
      Then the sheet lists the commands "Play"

    Scenario: A source whose commands are all refused lists nothing
      Given the source "cobra" lists the commands "a:b"
      When the sheet of "gh" is drawn up
      Then the tool has no sheet
