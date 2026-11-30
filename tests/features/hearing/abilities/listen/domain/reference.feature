Feature: The reference of what the bridge played, set against what it hears
  Without headphones, the speaker's microphone picks up what the bridge plays, and it comes back in what the
  bridge hears some time later. To take it out before voice detection, each sound heard is handed the sound the
  bridge played that long before, its reference. Both are laid on the bridge's clock as the recording lays
  them: a sound that comes no later than the jitter after the previous one follows it, and a later one is laid
  at its moment. Here the reference comes 0.5 s late, with 0.06 s of jitter.

  Rule: A sound heard is handed what was played the delay before it

    Scenario: A sound heard as late as the delay gets what was played
      Given the bridge played A for 0.1 s at 1 s
      When the speaker is heard for 0.1 s at 1.5 s
      Then the reference is A for 0.1 s

    Scenario: A sound heard while nothing was played the delay before gets silence
      Given the bridge played A for 0.1 s at 1 s
      When the speaker is heard for 0.1 s at 3 s
      Then the reference is silence for 0.1 s

    Scenario: A sound heard before anything was played gets silence
      Given nothing was played
      When the speaker is heard for 0.1 s at 1.5 s
      Then the reference is silence for 0.1 s

    Scenario: A sound heard as the played sound starts gets the silence before it, then its start
      Given the bridge played A for 0.1 s at 1 s
      When the speaker is heard for 0.1 s at 1.45 s
      Then the reference is silence for 0.05 s, then A for 0.05 s

    Scenario: A sound heard as the played sound ends gets its end, then the silence after it
      Given the bridge played A for 0.1 s at 1 s
      When the speaker is heard for 0.1 s at 1.55 s
      Then the reference is A for 0.05 s, then silence for 0.05 s

    Scenario: A sound heard over two sounds played one after the other gets both
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.1 s
      When the speaker is heard for 0.1 s at 1.55 s
      Then the reference is A for 0.05 s, then B for 0.05 s

  Rule: Sounds that come together follow each other

    Scenario: Sounds played in a burst follow each other
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1 s
      When the speaker is heard for 0.1 s at 1.6 s
      Then the reference is B for 0.1 s

    Scenario: A sound played a little late still follows the previous one
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.15 s
      When the speaker is heard for 0.1 s at 1.6 s
      Then the reference is B for 0.1 s

    Scenario: A sound played later than the jitter is laid at its moment
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.2 s
      When the speaker is heard for 0.1 s at 1.6 s
      Then the reference is silence for 0.1 s

    Scenario: Sounds heard in a burst follow each other
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.1 s
      And the speaker was heard for 0.1 s at 1.5 s
      When the speaker is heard for 0.1 s at 1.5 s
      Then the reference is B for 0.1 s

    Scenario: A sound heard later than the jitter is laid at its moment
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.1 s
      And the speaker was heard for 0.1 s at 1.3 s
      When the speaker is heard for 0.1 s at 1.6 s
      Then the reference is B for 0.1 s

  Rule: What can no longer come back is forgotten

    Scenario: A sound played longer ago than the delay and the jitter is forgotten once another is played
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 2 s
      Then the bridge remembers B alone

    Scenario: A sound played within the delay and the jitter is remembered
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.6 s
      Then the bridge remembers A and B

    Scenario: A sound heard forgets what was played before the end of its reference
      Given the bridge played A for 0.1 s at 1 s
      And the bridge played B for 0.1 s at 1.1 s
      And the speaker was heard for 0.1 s at 1.55 s
      Then the bridge remembers B alone
