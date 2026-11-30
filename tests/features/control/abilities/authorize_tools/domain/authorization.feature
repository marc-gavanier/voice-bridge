Feature: Authorizing the declared tools
  Every declared tool is either accepted or refused before the voice session opens.
  A choice is kept: the user is asked again only when what was accepted no longer holds.

  Rule: A tool never chosen is asked about

    Scenario: A declared tool with no choice is asked about
      Given "chrono" is declared
      When the start of the bridge settles the tools
      Then "chrono" is asked about

  Rule: A choice is not asked again

    Scenario: A refused tool is not asked about again
      Given "chrono" is declared
      And "chrono" was refused
      When the start of the bridge settles the tools
      Then "chrono" stays refused

    Scenario: An accepted tool whose program has not changed is kept
      Given "chrono" is declared
      And "chrono" was accepted
      When the start of the bridge settles the tools
      Then "chrono" is kept

  Rule: An acceptance holds only for the declaration accepted

    Scenario: An accepted tool declared another way is asked about again
      Given "chrono" is declared
      And "chrono" was accepted as another program
      When the start of the bridge settles the tools
      Then "chrono" is asked about

    Scenario: An accepted tool whose launch command changed is asked about again
      Given "chrono" is declared
      And "chrono" was accepted with another launch command
      When the start of the bridge settles the tools
      Then "chrono" is asked about

  Rule: A new version of an accepted tool has its commands compared

    Scenario: An accepted tool whose program changed is checked again
      Given "chrono" is declared
      And "chrono" was accepted
      And the program of "chrono" changed
      When the start of the bridge settles the tools
      Then "chrono" is checked again

    Scenario: The same commands bring no question
      Given the accepted commands "start, stop"
      When the new sheet lists "start, stop"
      Then no command needs asking

    Scenario: A command that disappears brings no question
      Given the accepted commands "start, stop"
      When the new sheet lists "start"
      Then no command needs asking

    Scenario: A new command needs asking
      Given the accepted commands "start, stop"
      When the new sheet lists "start, stop, lap"
      Then the commands needing asking are "lap"

    Scenario: A command whose parameters changed needs asking
      Given the accepted commands "start, stop"
      When the new sheet lists "start, stop" where "stop" takes a parameter
      Then the commands needing asking are "stop"

  Rule: A description that cannot be read never withdraws a tool

    Scenario: An accepted tool whose descriptions cannot be read keeps its sheet
      Given "chrono" is declared
      And "chrono" was accepted
      And the descriptions of "chrono" cannot be read
      When the start of the bridge settles the tools
      Then "chrono" keeps its sheet unread

    Scenario: A refused tool whose descriptions cannot be read stays refused
      Given "chrono" is declared
      And "chrono" was refused
      And the descriptions of "chrono" cannot be read
      When the start of the bridge settles the tools
      Then "chrono" stays refused

    Scenario: A tool never chosen whose descriptions cannot be read is asked about
      Given "chrono" is declared
      And the descriptions of "chrono" cannot be read
      When the start of the bridge settles the tools
      Then "chrono" is asked about

  Rule: A tool removed from the list is forgotten

    Scenario: A chosen tool no longer declared is forgotten
      Given "chrono" was accepted
      When the start of the bridge settles the tools
      Then "chrono" is forgotten

  Rule: Only an accepted tool, as it was declared, is reachable

    Scenario: An accepted tool is reachable
      Given "chrono" is declared
      And "chrono" was accepted
      Then "chrono" is reachable

    Scenario: A refused tool is not reachable
      Given "chrono" is declared
      And "chrono" was refused
      Then "chrono" is not reachable

    Scenario: A tool never chosen is not reachable
      Given "chrono" is declared
      Then "chrono" is not reachable

    Scenario: An accepted tool declared another way is not reachable
      Given "chrono" is declared
      And "chrono" was accepted as another program
      Then "chrono" is not reachable

    Scenario: An accepted tool whose launch command changed is not reachable
      Given "chrono" is declared
      And "chrono" was accepted with another launch command
      Then "chrono" is not reachable
