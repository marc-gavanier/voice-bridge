Feature: One instance of a tool
  A tool runs once, under the D-Bus name it declares, the one the bridge drives.
  A launch looks at that name first: a running tool is not started again, and opens the targets itself
  when its accepted sheet holds a standard command that opens them.

  Rule: A tool whose name has no owner is launched

    Scenario: A launch of a tool that does not run starts it
      Given the name of "vlc" has no owner
      When "vlc" is launched with "https://radio.example/fip"
      Then the tool is started

  Rule: A running tool is not started again

    Scenario: A launch without targets leaves the running tool as it is
      Given the name of "vlc" has an owner
      When "vlc" is launched without targets
      Then the tool already runs

    Scenario: A running tool without a standard command that opens targets leaves them unopened
      Given the name of "vlc" has an owner
      When "vlc" is launched with "https://radio.example/fip"
      Then the targets are left unopened

  Rule: A running tool opens the targets through a standard interface of its accepted sheet
    The targets reach it as URIs, a path as a file URI.

    Scenario: One address is opened by MPRIS's OpenUri
      Given the name of "vlc" has an owner
      And its sheet accepts "org.mpris.MediaPlayer2.Player.OpenUri"
      When "vlc" is launched with "https://radio.example/fip"
      Then "OpenUri" is called with "https://radio.example/fip"

    Scenario: Several targets are opened together by the Application interface
      Given the name of "vlc" has an owner
      And its sheet accepts "org.freedesktop.Application.Open"
      When "vlc" is launched with "https://radio.example/fip, file:///home/me/song.ogg"
      Then "Open" is called with "https://radio.example/fip, file:///home/me/song.ogg"

    Scenario: MPRIS is chosen for one target when both interfaces are accepted
      Given the name of "vlc" has an owner
      And its sheet accepts "org.freedesktop.Application.Open"
      And its sheet accepts "org.mpris.MediaPlayer2.Player.OpenUri"
      When "vlc" is launched with "https://radio.example/fip"
      Then "OpenUri" is called with "https://radio.example/fip"

    Scenario: OpenUri alone leaves several targets unopened
      Given the name of "vlc" has an owner
      And its sheet accepts "org.mpris.MediaPlayer2.Player.OpenUri"
      When "vlc" is launched with "https://radio.example/fip, file:///home/me/song.ogg"
      Then the targets are left unopened
