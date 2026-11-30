Feature: A phrase written for the acknowledgement
  A language model may write the acknowledgement as a short sentence of its own. The bridge says it only
  when it stays within the rules of an acknowledgement; otherwise the router's sentence is said instead.
  Here a phrase holds at most five words, and the words "I will" and "assistant" are forbidden.

  Rule: One short sentence is said as it was written

    Scenario: A short sentence is said
      When the phrase "Got it, go on." is checked
      Then "Got it, go on." is said

    Scenario: The quotes and spaces around a phrase are left out
      When the phrase " « Got it, go on. » " is checked
      Then "Got it, go on." is said

    Scenario: A sentence of as many words as allowed is said
      When the phrase "Fine, I hear you now." is checked
      Then "Fine, I hear you now." is said

  Rule: Anything else gives way to the router

    Scenario: An empty phrase gives way
      When the phrase "  " is checked
      Then the phrase is refused as empty

    Scenario: Two sentences give way
      When the phrase "Got it. Let me think." is checked
      Then the phrase is refused as several sentences

    Scenario: Too many words give way
      When the phrase "Fine, I hear you right now." is checked
      Then the phrase is refused as too long

    Scenario: Markup gives way
      When the phrase "**Got it.**" is checked
      Then the phrase is refused as markup

    Scenario: A phrase on two lines gives way
      When the phrase "Got it\ngo on" is checked
      Then the phrase is refused as markup

    Scenario: A forbidden word gives way, whatever its case
      When the phrase "As an Assistant, sure." is checked
      Then the phrase is refused as forbidden

    Scenario: A promise gives way
      When the phrase "I will check that." is checked
      Then the phrase is refused as forbidden

    Scenario: The phrase said just before gives way
      Given "Got it, go on." was said just before
      When the phrase "got it, go on." is checked
      Then the phrase is refused as repeated
