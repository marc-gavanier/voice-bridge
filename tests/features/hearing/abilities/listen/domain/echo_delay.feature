Feature: The delay of the echo, followed as it changes
  Without headphones, what the bridge plays comes back in what it hears, later by a delay that changes each time
  the phone starts playing again after a silence. The bridge estimates that delay by correlating what it heard
  with what it played, and moves the reference to it. An estimate is trusted when its peak is strong enough and
  lies inside the range searched, not on its edge; the delay moves once two trusted estimates in a row agree and
  differ from it by more than the agreement. Here the echo starts followed at 0.68 s, an estimate is trusted from
  a strength of 0.1, two agree within 0.03 s, and delays are searched up to 2 s.

  Rule: The delay moves once two trusted estimates agree

    Scenario: A single trusted estimate leaves the delay where it is
      Given the echo is followed at 0.68 s
      When the bridge estimates 0.9 s with a strength of 0.3
      Then the echo is followed at 0.68 s

    Scenario: Two trusted estimates that agree move the delay
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.9 s with a strength of 0.3
      When the bridge estimates 0.91 s with a strength of 0.3
      Then the echo is followed at 0.91 s

    Scenario: Two trusted estimates that disagree leave the delay where it is
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.9 s with a strength of 0.3
      When the bridge estimates 1.2 s with a strength of 0.3
      Then the echo is followed at 0.68 s

    Scenario: A weak estimate between two agreeing ones does not break their agreement
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.9 s with a strength of 0.3
      And the bridge estimated 0.4 s with a strength of 0.05
      When the bridge estimates 0.9 s with a strength of 0.3
      Then the echo is followed at 0.9 s

    Scenario: Estimates that agree with the delay followed leave it where it is
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.7 s with a strength of 0.3
      When the bridge estimates 0.7 s with a strength of 0.3
      Then the echo is followed at 0.68 s

  Rule: An estimate is trusted only when strong enough and inside the range

    Scenario: Weak estimates are not trusted
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.9 s with a strength of 0.05
      When the bridge estimates 0.9 s with a strength of 0.05
      Then the echo is followed at 0.68 s

    Scenario: Estimates on the far edge of the range are not trusted
      Given the echo is followed at 0.68 s
      And the bridge estimated 1.99 s with a strength of 0.3
      When the bridge estimates 1.99 s with a strength of 0.3
      Then the echo is followed at 0.68 s

    Scenario: Estimates on the near edge of the range are not trusted
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.01 s with a strength of 0.3
      When the bridge estimates 0.01 s with a strength of 0.3
      Then the echo is followed at 0.68 s

    Scenario: Nothing to estimate leaves the delay where it is
      Given the echo is followed at 0.68 s
      And the bridge estimated 0.9 s with a strength of 0.3
      When the bridge has nothing to estimate
      Then the echo is followed at 0.68 s

  Rule: The reference takes the share of the delay the stage does not

    Scenario: The reference comes the delay followed less the stage's share
      Given the echo is followed at 0.9 s
      When the stage takes 0.18 s of it
      Then the reference comes 0.72 s late

    Scenario: The reference never comes early
      Given the echo is followed at 0.1 s
      When the stage takes 0.18 s of it
      Then the reference comes 0 s late
