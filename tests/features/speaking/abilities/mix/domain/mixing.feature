Feature: Mixing by priority
  Each layer of the mix declares its priority: the voice first, the speaker's and the bridge's, then a clip
  asked, then the sound of the tools, then the hold music. One rule moves every layer below the voice: it
  goes down while a layer of a higher priority sounds or the speaker talks, fades to nothing as that lasts,
  and comes back once they are quiet. At nothing, a sound that can resume pauses and plays on from where it
  was; a live sound goes on unheard.
  Here every layer below the voice drops to 0.3 in 0.2 s, then fades to nothing in 10 s, and comes back after
  2 s of quiet, rising by its whole level in 1 s.

  Rule: A layer goes down under every layer of a higher priority

    Scenario: The hold music goes down under the sound of the tools
      Given the hold music plays
      And the tools sound
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The sound of the tools goes down under a clip
      Given the tools sound
      And a clip plays
      When 0.2 s pass
      Then the tools play at 0.3

    Scenario: The hold music goes down under a clip
      Given the hold music plays
      And a clip plays
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: The hold music goes down under the bridge's voice
      Given the hold music plays
      And the bridge talks
      When 0.2 s pass
      Then the hold music plays at 0.3

    Scenario: A clip goes down under the speaker's voice
      Given a clip plays
      When the speaker talks for 0.2 s
      Then the clip plays at 0.3

    Scenario: The hold music goes down under the speaker's voice
      Given the hold music plays
      When the speaker talks for 0.2 s
      Then the hold music plays at 0.3

  Rule: A layer never goes down under a layer of a lower priority

    Scenario: The sound of the tools stays at its full level over the hold music
      Given the tools sound
      And the hold music plays
      When 0.2 s pass
      Then the tools play at 1

    Scenario: A clip stays at its full level over the sound of the tools
      Given a clip plays
      And the tools sound
      When 0.2 s pass
      Then the clip plays at 1

  Rule: A layer comes back once every higher layer and the speaker are quiet

    Scenario: The hold music comes back once the tools have stopped
      Given the hold music plays
      And the tools sounded for 0.2 s
      When 2.5 s pass
      Then the hold music plays at 0.8

    Scenario: A layer paused at nothing still holds down the layers below it
      Given the hold music plays
      And a clip plays
      And the speaker talked for 12 s
      When nobody speaks for 2.5 s
      Then the hold music plays at 0

  Rule: A sound that can resume pauses at nothing and plays on from where it was

    Scenario: A clip faded to nothing under the speaker's voice stops moving
      Given a clip plays
      And the speaker talked for 12 s
      When the speaker talks for 3 s
      Then the clip has played 10.2 s

    Scenario: A clip paused plays on from where it stopped once the speaker is quiet
      Given a clip plays
      And the speaker talked for 12 s
      When nobody speaks for 2.5 s
      Then the clip has played 10.7 s

    Scenario: The hold music faded to nothing under the tools stops moving
      Given the hold music plays
      And the tools sound
      When 12 s pass
      Then the hold music has played 10.2 s

    Scenario: The bridge's voice waits for a clip in its turn while it is paused
      Given a clip of 11 s plays
      And the bridge's next sentence follows it
      And the speaker talked for 12 s
      When nobody speaks for 2 s
      Then the bridge has said nothing yet

  Rule: A live sound goes on unheard at nothing

    Scenario: The sound of the tools faded to nothing under a clip keeps moving
      Given the tools sound
      And a clip plays
      When 12 s pass
      Then the tools have played 12 s
