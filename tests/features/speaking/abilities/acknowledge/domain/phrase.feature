Feature: A phrase written for the acknowledgement
  A language model may write the acknowledgement as a short sentence of its own. The bridge says it only
  when it stays within the rules of an acknowledgement; otherwise the router's sentence is said instead.
  Here the words "I will" and "assistant" are forbidden.

  Rule: A phrase is said as it was written, whatever its length

    Scenario: A short sentence is said
      When the phrase "Got it, go on." is checked
      Then "Got it, go on." is said

    Scenario: The quotes and spaces around a phrase are left out
      When the phrase " « Got it, go on. » " is checked
      Then "Got it, go on." is said

    Scenario: A long sentence is said
      When the phrase "Fine, I hear you well, and I follow what you are asking for." is checked
      Then "Fine, I hear you well, and I follow what you are asking for." is said

    Scenario: Several sentences are said
      When the phrase "Got it. Let me think." is checked
      Then "Got it. Let me think." is said

  Rule: What the voice cannot say, a forbidden word or a repeat gives way to the router

    Scenario: An empty phrase gives way
      When the phrase "  " is checked
      Then the phrase is refused as empty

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
