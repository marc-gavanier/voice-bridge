from voice_bridge.features.speaking.abilities.mix.domain.ducking import Ducking, DuckingRules, duck

RULES = DuckingRules(lowered=0.3, drop=20, fade=1000, quiet=200, rise=100)


def test_a_sound_already_down_waits_the_whole_quiet_time_before_it_rises() -> None:
    assert duck(Ducking(rules=RULES, level=0.5), voice=False, samples=RULES.quiet).level == 0.5


def test_a_sound_already_down_rises_once_the_quiet_time_is_over() -> None:
    assert duck(Ducking(rules=RULES, level=0.5), voice=False, samples=RULES.quiet + 10).level == 0.6
