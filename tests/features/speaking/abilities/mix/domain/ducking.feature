Feature: Ducking the sound of the tools
  The sound of the user's tools, such as a music player, plays under the conversation: it goes down whenever
  someone speaks, the speaker or the bridge, so that every word is heard, and comes back once they are quiet.
  Here the sound drops to 0.3 in 0.2 s, then fades to nothing in 10 s, and comes back after 2 s of quiet,
  rising by its whole level in 1 s.

  Rule: The sound drops quickly as soon as someone speaks

    Scenario: The speaker's voice drops the sound to its lowered level
      Given the tools play at full level
      When the speaker talks for 0.2 s
      Then the tools play at 0.3

    Scenario: The bridge's voice drops the sound the same way
      Given the tools play at full level
      When the bridge talks for 0.2 s
      Then the tools play at 0.3

    Scenario: Halfway through the drop the sound is halfway down
      Given the tools play at full level
      When the speaker talks for 0.1 s
      Then the tools play at 0.65

  Rule: The sound then fades towards silence as the exchange lasts

    Scenario: The longer someone speaks, the lower the sound
      Given the tools play at full level
      When the speaker talks for 5.2 s
      Then the tools play at 0.15

    Scenario: A long exchange fades the sound out
      Given the tools play at full level
      When the speaker talks for 12 s
      Then the tools play at 0

    Scenario: A pause shorter than the quiet time keeps the sound down
      Given the speaker talked for 0.2 s over the tools
      When nobody speaks for 1 s
      Then the tools play at 0.3

    Scenario: The fade goes on from where it was after a short pause
      Given the speaker talked for 0.2 s over the tools
      And nobody spoke for 1 s
      When the bridge talks for 5 s
      Then the tools play at 0.15

  Rule: The sound comes back smoothly once everyone has been quiet for a while

    Scenario: After the quiet time the sound rises
      Given the speaker talked for 0.2 s over the tools
      When nobody speaks for 2.5 s
      Then the tools play at 0.8

    Scenario: Pauses that follow one another add up to the quiet time
      Given the speaker talked for 0.2 s over the tools
      And nobody spoke for 1 s
      When nobody speaks for 1.5 s
      Then the tools play at 0.8

    Scenario: The sound rises back to its full level and no further
      Given the speaker talked for 0.2 s over the tools
      When nobody speaks for 5 s
      Then the tools play at 1

    Scenario: Speaking again starts the quiet time over
      Given the speaker talked for 0.2 s over the tools
      And nobody spoke for 1 s
      And the bridge spoke for 0.1 s
      When nobody speaks for 1.5 s
      Then the tools play at 0.297

    Scenario: The sound stays down while the speaker's voice goes on, even when the bridge is silent
      Given the speaker talked for 0.2 s over the tools
      When the speaker goes on talking while the bridge is silent for 3 s
      Then the tools play at 0.21

    Scenario: Without anyone speaking the sound stays at its full level
      Given the tools play at full level
      When nobody speaks for 3 s
      Then the tools play at 1
