Feature: Turn taking
  The speaker and the assistant share one voice channel: the speaker may cut the assistant off at any time,
  and what interrupted decides what happens to the rest of the assistant's reply.

  Rule: Speaking over the assistant cuts its voice

    Scenario: Speaking while the assistant talks stops its voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: Speaking while the assistant is silent changes nothing
      Given the assistant is silent
      When the speaker starts talking
      Then nothing happens

  Rule: A reply the speaker has not heard a sound of is not cut by their voice
    The voice is detected only after some speech, and the network delays the start of each
    sentence, so a reply can arrive after the speaker started talking but before their voice
    is detected. Nothing of it was heard, so it waits for the end of their turn instead of
    being dropped by their words.

    Scenario: A reply still being voiced is not cut when the speaker starts talking
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the speaker starts talking
      Then nothing happens

    Scenario: A voice ready while the speaker talks is not played over them
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      When the assistant's voice for "I found three of them." is ready
      Then the assistant's voice does not play

    Scenario: A voice ready while the speaker talks abandons its synthesis
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the synthesis under way is abandoned

    Scenario: The unheard reply is spoken after the speaker's words, which are not an interruption
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      And the assistant's voice for "I found three of them." was ready
      And the speaker said "Did you get my message?"
      When the speaker stays silent
      Then the assistant hears "Did you get my message?"
      And the assistant starts saying "I found three of them."

  Rule: A reply that arrives while the speaker talks waits for the end of their turn

    Scenario: A reply arriving while the speaker talks stays silent
      Given the speaker is talking
      When the assistant replies "I found three of them."
      Then nothing happens

    Scenario: The speaker talking on does not cut a reply they have not heard
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker keeps talking
      Then nothing happens

    Scenario: A reply arriving while the speaker's words wait stays silent
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the assistant replies "I found three of them."
      Then nothing happens

    Scenario: The held reply still waits while the speaker may go on
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker says "And the logs too."
      Then the assistant says nothing yet

    Scenario: The held reply is spoken once the speaker stays silent after their words
      Given the speaker is talking
      And the assistant replied "I found three of them."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant starts saying "I found three of them."
      And the assistant hears "And the logs too."

    Scenario: The held reply is spoken after a noise
      Given the speaker is talking
      And the assistant replied "I found three of them."
      When the speaker only makes a noise
      Then the assistant starts saying "I found three of them."

  Rule: A noise resumes the reply it cut

    Scenario: A cough after an interruption resumes what was left unsaid
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the assistant still has to say "Let me look at your notes." then "I found three of them."

    Scenario: A noise without an interruption is ignored
      Given the assistant is silent
      When the speaker only makes a noise
      Then nothing happens

    Scenario: A sound too short to be heard does not resume the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker makes a sound too short to be heard
      Then nothing happens

    Scenario: Words still being transcribed after a short sound reach the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker began some words
      And the speaker cut the assistant off
      And the speaker began some words
      And the speaker made a sound too short to be heard
      And the speaker said "Wait, I have a question."
      When the speaker stays silent
      Then the assistant hears "Wait, I have a question." as an interruption

  Rule: Words drop the reply they cut and reach the assistant as an interruption

    Scenario: Words after an interruption drop the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker says "Wait, I have a question."
      Then the assistant has nothing left to say

    Scenario: Words after an interruption tell the assistant it was cut off
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait, I have a question."
      When the speaker stays silent
      Then the assistant hears "Wait, I have a question." as an interruption

    Scenario: Words without an interruption reach the assistant plainly
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

    Scenario: Only the words that cut the assistant off reach it as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait, I have a question."
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant hears "And the logs too."

  Rule: A stop cuts the assistant's voice, however short
    A single word such as « stop » holds too little voice to cut the assistant off, so the words,
    once understood as a stop, cut the voice themselves and drop the rest of the reply.

    Scenario: A stop said over the assistant's voice stops it
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant has nothing left to say

    Scenario: A stop that cut the assistant's voice reaches the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the assistant hears "Stop." as an interruption

    Scenario: A stop that cut the assistant's voice is acknowledged
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the bridge acknowledges "Stop."

    Scenario: A stop after the assistant's voice ended stops nothing
      Given the assistant is silent
      And the assistant said "I found three of them."
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: A stop after the speaker cut the assistant off does not stop the voice twice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: A stop while the assistant is silent reaches the assistant plainly
      Given the assistant is silent
      And the speaker asked to stop with "Stop."
      When the speaker stays silent
      Then the assistant hears "Stop."

  Rule: An order to one of the user's tools is run by the bridge, and reaches the assistant only when it fails
    A sentence the bridge recognises as an order to one of the user's tools, such as « VLC pause », runs
    once the turn settles: the assistant takes no turn and the bridge says nothing. Naming the tool wins
    over the stop route, so « stop VLC » stops the player and leaves the assistant's voice alone. An order
    that cannot run, or fails, reaches the assistant as the speaker's words, with what failed, so that the
    assistant can do it another way.

    Scenario: An order said alone runs once the turn settles
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge runs the order "VLC pause."

    Scenario: An order that runs does not reach the assistant
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: An order that runs is not acknowledged
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: An order said after other words reaches the assistant with them
      Given the assistant is silent
      And the speaker said "Wait."
      And the speaker gave the order "VLC pause."
      When the speaker stays silent
      Then the assistant hears "Wait. VLC pause."

    Scenario: Words said after an order reach the assistant with it
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker said "Then tell me the time."
      When the speaker stays silent
      Then the assistant hears "VLC pause. Then tell me the time."

    Scenario: An order naming a tool does not cut the assistant's voice, even when it sounds like a stop
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Stop VLC.", which sounds like a stop
      Then the assistant's voice is not stopped

    Scenario: An order that failed reaches the assistant with what failed
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then the assistant hears "VLC pause." with the failure "VLC is not running"

    Scenario: An order that failed is not acknowledged
      Given the assistant is silent
      And the speaker gave the order "VLC pause."
      And the speaker stayed silent
      When the order "VLC pause." fails because "VLC is not running"
      Then the bridge acknowledges nothing

  Rule: An order said without a tool's name runs as a named order does, but a stop stays a stop
    An order said without the name of a tool, such as « pause » or « next », runs once the turn settles,
    without a turn of the assistant, and leaves the assistant's voice alone; which tools it reaches is
    decided when it runs, and a failure reaches the assistant as for a named order. Only an order that
    can be undone is recognised without a name. Words that the stop route also takes, such as « stop »
    said alone, which some grammars read as a pause, stay a stop: they cut the assistant's voice and
    reach the assistant.

    Scenario: An order said without a name runs once the turn settles
      Given the assistant is silent
      And the speaker gave the order "Pause." without a name
      When the speaker stays silent
      Then the bridge runs the order "Pause."

    Scenario: An order said without a name does not cut the assistant's voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Pause." without a name
      Then the assistant's voice is not stopped

    Scenario: An order said without a name that sounds like a stop cuts the assistant's voice
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker gives the order "Stop." without a name, which sounds like a stop
      Then the assistant's voice stops when the stop is understood

    Scenario: An order said without a name that sounds like a stop reaches the assistant
      Given the assistant is silent
      And the speaker gave the order "Stop." without a name, which sounds like a stop
      When the speaker stays silent
      Then the assistant hears "Stop."

  Rule: A program of the user cuts everything the bridge plays and stops the assistant's work
    A program of the same user, such as a timer, may cut the bridge off through local control: the
    assistant's voice, what it still had to say, the synthesis under way, the clips and the hold music
    stop at once, and nothing of it comes back. The assistant's tools are refused until the speaker's next
    words, as after a spoken stop, and the assistant is told, in a fixed sentence, what was cut.

    Scenario: A cut stops what the bridge plays
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then everything the bridge plays stops at the cut

    Scenario: A cut drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then the assistant has nothing left to say

    Scenario: A cut abandons the synthesis under way
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When a program cuts the bridge off
      Then the synthesis under way is abandoned

    Scenario: A cut stops the hold music
      Given the hold music plays
      When a program cuts the bridge off
      Then the hold music stops

    Scenario: The hold music awaited does not come after a cut
      Given the assistant is working on "Where are we?"
      And a program cut the bridge off
      When the wait goes on
      Then the hold music does not start

    Scenario: A noise after a cut does not resume a reply the speaker had cut
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And a program cut the bridge off
      When the speaker only makes a noise
      Then the assistant says nothing yet

    Scenario: Words after a cut reach the assistant plainly
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And a program cut the bridge off
      And the speaker said "Wait."
      When the speaker stays silent
      Then the assistant hears "Wait."

    Scenario: A reply after a cut plays from the cut, not after what it cut
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And a program cut the bridge off
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the bridge tells it says "Shall I open them?" from 5.0 s

    Scenario: A cut during the goodbye keeps the session going
      Given the assistant is silent
      And the assistant is saying goodbye with "See you tomorrow."
      When a program cuts the bridge off
      Then the session goes on

    Scenario: A cut refuses the assistant's tools until the speaker's next words
      Given the assistant is silent
      When a program cuts the bridge off
      Then the assistant's tools are refused

    Scenario: The assistant is told that a cut stopped its reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When a program cuts the bridge off
      Then the assistant is told that its reply was cut off

    Scenario: The assistant is told that a cut came while it was silent
      Given the assistant is silent
      When a program cuts the bridge off
      Then the assistant is told that the bridge was cut off while silent

  Rule: A short word of approval said over the bridge does not cut it, any other word does
    A word shorter than the voice needed to cut the assistant off is known only once transcribed.
    While the bridge talks, a word of approval from the list of the language, such as « yes », « hm » or
    « all right », lets it go on; any other word cuts it then, and drops the rest of the reply as words do.
    A longer sentence cuts the voice as soon as it is detected, whatever it says. No word stops the hold
    music, which the mix lowers under every voice.

    Scenario: A word of approval said over the assistant's voice does not cut it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the speaker approves with "Yes."
      Then the assistant's voice is not stopped

    Scenario: A word of approval said over the hold music leaves it playing
      Given the hold music plays
      When the speaker approves with "Yes."
      Then the hold music is not stopped again

    Scenario: Another short word said over the assistant's voice cuts it once transcribed
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant's voice stops

    Scenario: Another short word said over the assistant's voice drops the rest of the reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant has nothing left to say

    Scenario: Another short word that cut the assistant's voice reaches it as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker said "No." over the voice
      When the speaker stays silent
      Then the assistant hears "No." as an interruption

    Scenario: Another short word said over the hold music leaves it to the mix
      Given the hold music plays
      When the speaker says "No." over the voice
      Then the hold music is not stopped again

    Scenario: A short word said over a reply the speaker has not heard does not cut it
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the speaker says "No." over the voice
      Then the assistant's voice is not stopped

  Rule: Speaking cuts what plays even after a first short word
    A first short word is transcribed while the bridge still plays: the voice detected after it
    still cuts the assistant's voice. The hold music only goes down under it, in the mix.

    Scenario: Speaking after a word of approval cuts the assistant's voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker approved with "Yes."
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: Speaking after a word of approval leaves the hold music to the mix
      Given the hold music plays
      And the speaker approved with "Yes."
      When the speaker starts talking
      Then the hold music is not stopped again

    Scenario: Words of approval followed by a voice that cut the reply reach the assistant as an interruption
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker approved with "Yes."
      And the speaker started talking
      And the speaker only made a noise
      When the speaker stays silent
      Then the assistant hears "Yes." as an interruption

    Scenario: Speaking again after a cut does not cut a reply that arrived since
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Wait."
      And the assistant replied "Shall I open them?"
      When the speaker starts talking
      Then the assistant's voice is not stopped

  Rule: Words reach the assistant once the speaker stays silent, joined into one message
    A speaker who thinks aloud pauses mid-sentence: words wait for a silence long enough
    that the speaker has finished, so that the assistant neither hears nor answers half a thought.

    Scenario: Words do not reach the assistant at once
      Given the assistant is silent
      When the speaker says "Where are we?"
      Then the assistant hears nothing yet

    Scenario: Words said in pieces reach the assistant as one message
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker said "a ticket for the logs."
      When the speaker stays silent
      Then the assistant hears "I would like... a ticket for the logs."

    Scenario: A speaker who goes on after a pause holds their words back
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker went on
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: A speaker who goes on before their words are transcribed holds them back
      Given the assistant is silent
      And the speaker began some words
      And the speaker went on
      And the speaker said "I would like..."
      When the speaker stays silent
      Then the assistant hears nothing yet

    Scenario: Only the silence after the last words lets them reach the assistant
      Given the assistant is silent
      And the speaker said "I would like..."
      And the speaker said "a ticket for the logs."
      When the silence after the first words ends
      Then the assistant hears nothing yet

    Scenario: A noise after a pause does not hold the words back
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker went on
      And the speaker only made a noise
      When the speaker stays silent
      Then the assistant hears "I would like a ticket."

    Scenario: A sound too short to be heard after a pause does not hold the words back
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker went on
      And the speaker made a sound too short to be heard
      When the speaker stays silent
      Then the assistant hears "I would like a ticket."

    Scenario: Words already sent are not sent again
      Given the assistant is silent
      And the speaker said "I would like a ticket."
      And the speaker stayed silent
      And the speaker said "For the logs."
      When the speaker stays silent
      Then the assistant hears "For the logs."

  Rule: Words are acknowledged once the speaker stays silent, after what they said

    Scenario: Words are acknowledged after the speaker's words
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge acknowledges "Where are we?"

    Scenario: Words are not acknowledged at once
      Given the assistant is silent
      When the speaker says "The repository is clean."
      Then the bridge acknowledges nothing

    Scenario: A speaker who goes on after a pause is not acknowledged
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker went on
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: A reply that comes first makes the acknowledgement useless
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the assistant replied "Good."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: Only the silence after the last words acknowledges them
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker said "And the logs too."
      When the silence after the first words ends
      Then the bridge acknowledges nothing

    Scenario: A noise is not acknowledged
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the bridge acknowledges nothing

  Rule: Only one acknowledgement is played until the assistant replies

    Scenario: Words already acknowledged are not acknowledged again before the assistant replies
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: A reply lets the next words be acknowledged
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker stayed silent
      And the assistant said "Good."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges "And the logs too."

    Scenario: The assistant learns that the words it hears will be acknowledged
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?" with an acknowledgement to come

    Scenario: The assistant learns that words heard after an acknowledgement will not be acknowledged again
      Given the assistant is silent
      And the speaker said "The repository is clean."
      And the speaker stayed silent
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the assistant hears "And the logs too." with no acknowledgement to come

  Rule: Words are not acknowledged while the assistant is already replying

    Scenario: Words said while a reply is being voiced are not acknowledged
      Given the assistant is silent
      And the assistant replied "Good."
      And the speaker said "And the logs too."
      When the speaker stays silent
      Then the bridge acknowledges nothing

    Scenario: Words of approval said while the assistant talks are not acknowledged
      Given the assistant is silent
      And the assistant is saying "Let me look at your notes."
      And the speaker approved with "Yes."
      When the speaker stays silent
      Then the bridge acknowledges nothing

  Rule: Hold music plays while the assistant works and stays silent
    The assistant works from the words it was given, or from a turn it started on its own,
    until the assistant tells the bridge it is done; its own replies change nothing to it.
    A turn that ends with an agent still at work keeps it working; shells and monitors left
    in the background do not, so the music plays exactly while the board shows an agent at work.
    Words that the acknowledgement fully answers, such as "Can you hear me?", give the assistant
    nothing to do: they bring no music, unless they were said in pieces, over the assistant's voice,
    or while the assistant was already at work. Once it plays, the music is never stopped for a voice,
    a clip or the sound of the user's tools: the mix lowers it under every sound of a higher priority
    and brings it back up. It stops only once the assistant is done, or on a cut.

    Scenario: Words given to the assistant bring the hold music after a wait
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: A long wait while the assistant works starts the hold music
      Given the assistant is working on "Where are we?"
      When the wait goes on
      Then the hold music starts

    Scenario: Words the acknowledgement answers bring no hold music
      Given the assistant is silent
      And the speaker said "Can you hear me?", which its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for no hold music

    Scenario: Words the acknowledgement answers keep the hold music of an assistant at work
      Given the assistant started working on its own
      And the speaker said "Can you hear me?", which its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words the acknowledgement answers, said over the assistant, bring the hold music
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And the speaker cut the assistant off
      And the speaker said "Can you hear me?", which its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words said in pieces bring the hold music even when the last piece is answered
      Given the assistant is silent
      And the speaker said "The logs."
      And the speaker said "Can you hear me?", which its acknowledgement answers
      When the speaker stays silent
      Then the bridge waits for the hold music

    Scenario: Words of approval given while the assistant still talks wait for the end of its voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the speaker approved with "Yes."
      When the speaker stays silent
      Then the hold music waits for the end of that voice

    Scenario: A reply of the assistant at work waits for the end of its voice before the hold music
      Given the assistant is working on "Where are we?"
      And the assistant replied "Let me look at your notes."
      When the assistant's voice for "Let me look at your notes." is ready
      Then the hold music waits for the end of that voice

    Scenario: A reply of several sentences waits for its last one
      Given the assistant is working on "Where are we?"
      And the assistant replied "I found it." then "Let me look at your notes."
      When the assistant's voice for "I found it." is ready
      Then the bridge waits for no hold music

    Scenario: A reply once the assistant is done leaves no room for music
      Given the assistant is silent
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the bridge waits for no hold music

    Scenario: A reply that comes before the end of the wait leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant replied "Good."
      When the wait goes on
      Then nothing happens

    Scenario: An assistant done before the end of the wait leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant is done
      When the wait goes on
      Then nothing happens

    Scenario: A reply once the assistant was done at work leaves no room for music
      Given the assistant is working on "Where are we?"
      And the assistant is done
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the bridge waits for no hold music

    Scenario: An assistant done stops the hold music
      Given the hold music plays
      When the assistant is done
      Then the hold music stops

    Scenario: A turn the assistant starts on its own brings the hold music after a wait
      Given the assistant is silent
      When the assistant starts working on its own
      Then the bridge waits for the hold music

    Scenario: A turn the assistant starts on its own while it talks waits for the end of its voice
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      When the assistant starts working on its own
      Then the hold music waits for the end of that voice

    Scenario: A turn the assistant starts on its own while the speaker talks brings no music yet
      Given the speaker is talking
      When the assistant starts working on its own
      Then nothing happens

    Scenario: The first sentence of the reply leaves the hold music to the mix
      Given the hold music plays
      And the assistant replied "Good."
      When the assistant's voice for "Good." is ready
      Then the hold music is not stopped again

    Scenario: A reply that cannot be voiced leaves the hold music playing
      Given the hold music plays
      And the assistant replied "Good."
      When the assistant's voice for "Good." fails
      Then the hold music is not stopped again

    Scenario: Speaking leaves the hold music to the mix
      Given the hold music plays
      When the speaker starts talking
      Then the hold music is not stopped again

    Scenario: Speaking over a reply drops the wait for the hold music after it
      Given the assistant is working on "Where are we?"
      And the assistant replied "Let me look at your notes."
      And the assistant's voice for "Let me look at your notes." was ready
      And the speaker cut the assistant off
      When the wait goes on
      Then nothing happens

    Scenario: The hold music does not start while the speaker begins some words
      Given the assistant is working on "Where are we?"
      And the speaker began some words
      When the wait goes on
      Then the hold music does not start

    Scenario: The wait for the hold music starts again once it could not start for the speaker
      Given the assistant is working on "Where are we?"
      And the speaker began some words
      When the wait goes on
      Then the bridge waits for the hold music from now on

    Scenario: The hold music does not start while the speaker's words wait
      Given the assistant is working on "Where are we?"
      And the speaker said "And the logs too."
      When the wait goes on
      Then the hold music does not start

    Scenario: The hold music already playing does not start twice
      Given the hold music plays
      And the speaker approved with "Yes."
      And the speaker stayed silent
      When the wait goes on
      Then the hold music does not start

  Rule: The bridge says that the assistant does not answer when it never has
    The assistant may wait on its screen, before its first turn, for a confirmation nobody can
    give without a screen, such as Claude Code's warning about development channels. It then never
    tells the bridge anything, and the hold music would play forever. Once the assistant has told
    the bridge it works or is done, words it does not take at once are only queued behind its turn.

    Scenario: Words given to an assistant never heard from wait for its answer
      Given the assistant has not answered since the bridge started
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the assistant to answer

    Scenario: Words given to an assistant heard from do not wait for its answer
      Given the assistant has not answered since the bridge started
      And the assistant told the bridge it works
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge does not wait for the assistant to answer

    Scenario: Words given to an assistant done before do not wait for its answer
      Given the assistant has not answered since the bridge started
      And the assistant is done
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge does not wait for the assistant to answer

    Scenario: An assistant that never answers is said to wait on its screen
      Given the speaker's words reached an assistant that never answered
      When the wait for an answer goes on
      Then the bridge says that the assistant does not answer

    Scenario: An assistant that never answers no longer counts as working
      Given the speaker's words reached an assistant that never answered
      When the wait for an answer goes on
      Then the assistant no longer counts as working

    Scenario: An assistant that starts working before the end of the wait is not said to wait
      Given the speaker's words reached an assistant that never answered
      And the assistant told the bridge it works
      When the wait for an answer goes on
      Then nothing happens

    Scenario: An assistant done before the end of the wait is not said to wait
      Given the speaker's words reached an assistant that never answered
      And the assistant is done
      When the wait for an answer goes on
      Then nothing happens

    Scenario: Only the wait for the latest words counts
      Given the speaker's words reached an assistant that never answered
      And the speaker said "And the logs too."
      And the speaker stayed silent
      When the wait for the earlier words goes on
      Then nothing happens

    Scenario: The hold music does not start after the assistant was said not to answer
      Given the speaker's words reached an assistant that never answered, with a long wait for the music
      And the wait for an answer went on
      When the wait goes on
      Then nothing happens

  Rule: A recording the assistant plays takes its turn like a sentence of its reply
    The assistant can have the bridge play an audio file to the speaker. It is heard after what it
    still has to say, and plays as a clip asked, above the sound of the user's tools and the hold music.

    Scenario: A recording played while the assistant is silent is made ready at once
      Given the assistant is silent
      When the assistant plays the recording "sample.wav"
      Then the assistant starts saying the recording "sample.wav"

    Scenario: A recording waits for the sentences still to say
      Given the assistant is silent
      And the assistant replied "Here it is." then "Listen."
      When the assistant plays the recording "sample.wav"
      Then the assistant still has to say "Here it is." and "Listen." before the recording "sample.wav"

    Scenario: A ready recording plays as a clip asked
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      When the recording "sample.wav" is ready
      Then the recording plays as a clip asked

    Scenario: The assistant's voice does not play as a clip
      Given the assistant is silent
      And the assistant replied "Here it is."
      When the assistant's voice for "Here it is." is ready
      Then the assistant's voice plays

    Scenario: A ready recording leaves the hold music to the mix
      Given the hold music plays
      And the assistant played the recording "sample.wav"
      When the recording "sample.wav" is ready
      Then the hold music is not stopped again

  Rule: A clip asked pauses while the speaker talks over it, and only a stop stops it
    The mix pauses a clip asked as soon as the speaker talks and plays it on from where it was once
    they are quiet, so their voice, their words or a noise over it neither cut it nor play it again
    from its beginning, and their words reach the assistant plainly. A stop still stops it. The mix
    tells when what plays in turn pauses and resumes, so the planned end of the clip, and of what
    follows it, moves by as long as the pause: a stop said after the end first planned, while the
    clip is paused or after it resumed, still stops it, and the hold music waits for the end moved.

    Scenario: Speaking over a clip asked does not stop it
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the speaker starts talking
      Then the assistant's voice is not stopped

    Scenario: Words said over a clip asked do not stop it
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker says "Louder."
      Then the assistant's voice is not stopped

    Scenario: Words said over a clip asked reach the assistant plainly
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      And the speaker said "Louder."
      When the speaker stays silent
      Then the assistant hears "Louder."

    Scenario: A noise over a clip asked does not play it again
      Given the assistant is playing the recording "sample.wav" for 10 s
      And the speaker started talking
      When the speaker only makes a noise
      Then the assistant does not say the recording "sample.wav" again

    Scenario: A stop said over a clip asked stops it
      Given the assistant is playing the recording "sample.wav" for 10 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: Speaking over the assistant's voice before a clip still cuts both
      Given the assistant is replying "Listen." then the recording "sample.wav"
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: A stop said while a clip is paused stops it after its first planned end
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop said after a paused clip resumed stops it before its moved end
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the clip resumed at 4 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A stop said after the moved end of a clip stops nothing
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the clip resumed at 1.5 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: The end of a clip still arriving moves with its pause
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      And the first piece of the recording "sample.wav" was ready
      And the clip paused under the speaker at 1 s
      And the clip resumed at 4 s
      And the rest of the recording "sample.wav" arrived
      When the speaker asks to stop with "Stop."
      Then the assistant's voice stops when the stop is understood

    Scenario: A reply voiced while a clip is paused leaves the clip to the speaker's voice
      Given the assistant is playing the recording "sample.wav"
      And the clip paused under the speaker at 1 s
      And the assistant replied "Nice."
      And the assistant's voice for "Nice." was ready
      When the speaker starts talking at 6 s
      Then the assistant's voice is not stopped

    Scenario: A clip that resumes without having paused moves nothing
      Given the assistant is playing the recording "sample.wav"
      And the clip resumed at 4 s
      When the speaker asks to stop with "Stop."
      Then the assistant's voice is not stopped

    Scenario: The hold music waits for the moved end of a clip
      Given the assistant is working on "Play me something."
      And the assistant played the recording "sample.wav"
      And the recording "sample.wav" was ready
      And the clip paused under the speaker at 5 s
      When the clip resumes at 7 s
      Then the hold music waits for the end of that voice

  Rule: The bridge announces the agents at work once nobody speaks
    The bridge says how many agents are at work each time their count changes to two or more,
    from clips voiced at startup. A single agent at work, or none, is never announced: the hold
    music already tells that the assistant works. It never cuts the assistant's voice nor the speaker's: the
    announcement waits for the end of the assistant's reply and of the speaker's words, and only the
    latest count is said.

    Scenario: A second agent starting while all is silent is announced at once
      Given the assistant is silent
      When an agent starts and 2 are at work
      Then the bridge announces 2 at work

    Scenario: An agent finishing is announced with the agents left at work
      Given the assistant is silent
      When an agent finishes and 2 are left at work
      Then the bridge announces 2 at work

    Scenario: A single agent at work is not announced
      Given the assistant is silent
      When an agent starts and 1 is at work
      Then the bridge announces nothing

    Scenario: An agent finishing with a single one left is not announced
      Given the assistant is silent
      When an agent finishes and 1 is left at work
      Then the bridge announces nothing

    Scenario: The last agent finishing is not announced
      Given the assistant is silent
      When an agent finishes and 0 are left at work
      Then the bridge announces nothing

    Scenario: An agent resumed is announced with the agents at work
      Given the assistant is silent
      When an agent is resumed and 2 are at work
      Then the bridge announces 2 at work

    Scenario: An agent paused and resumed while the speaker talks is announced once
      Given the speaker is talking
      And an agent finished and 2 are left at work
      And an agent was resumed and 3 are at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge announces 3 at work only

    Scenario: A count falling below two drops the announcement still waiting
      Given the speaker is talking
      And an agent started and 2 are at work
      And an agent finished and 1 is left at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge announces nothing

    Scenario: An agent starting while the assistant replies waits for its reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When an agent starts and 2 are at work
      Then the bridge announces nothing

    Scenario: The announcement follows the last sentence of the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And an agent started and 2 are at work
      When the assistant's voice for "I found three of them." is ready
      Then the announcement follows the assistant's voice

    Scenario: The announcement follows a reply that cannot be voiced
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And an agent started and 2 are at work
      When the assistant's voice for "I found three of them." fails
      Then the bridge announces 2 at work

    Scenario: An agent starting while the speaker talks waits for their words
      Given the speaker is talking
      When an agent starts and 2 are at work
      Then nothing happens

    Scenario: An agent starting while the speaker begins some words waits for them
      Given the assistant is silent
      And the speaker began some words
      When an agent starts and 2 are at work
      Then nothing happens

    Scenario: The announcement follows the acknowledgement of the speaker's words
      Given the speaker is talking
      And an agent started and 2 are at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the announcement follows the acknowledgement

    Scenario: The announcement is made after a sound too short to be heard
      Given the assistant is silent
      And the speaker began some words
      And an agent started and 2 are at work
      When the speaker makes a sound too short to be heard
      Then the bridge announces 2 at work

    Scenario: The announcement is made after a noise
      Given the speaker is talking
      And an agent started and 2 are at work
      When the speaker only makes a noise
      Then the bridge announces 2 at work

    Scenario: Only the latest count is announced
      Given the speaker is talking
      And an agent started and 2 are at work
      And an agent started and 3 are at work
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge announces 3 at work only

    Scenario: An announcement is made once
      Given the assistant is silent
      And an agent started and 2 are at work
      When the speaker only makes a noise
      Then nothing happens

    Scenario: The announcement leaves the hold music to the mix
      Given the hold music plays
      When an agent starts and 2 are at work
      Then the hold music is not stopped again

    Scenario: An announcement after the assistant's reply leaves the hold music to the end of its voice
      Given the assistant is working on "Where are we?"
      And the assistant replied "Good."
      And an agent started and 2 are at work
      When the assistant's voice for "Good." is ready
      Then the hold music waits for the end of that voice

    Scenario: An assistant done after an announcement stops the hold music
      Given the hold music plays
      And an agent started and 2 are at work
      When the assistant is done
      Then the hold music stops

    Scenario: An agent changing during the goodbye is not announced
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the assistant's voice for "See you tomorrow." was ready
      When an agent starts and 2 are at work
      Then nothing happens

  Rule: A program of the user has the bridge say a notification at the first pause
    A program of the same user, such as a timer that rings or a task that ends, may ask the bridge to say a
    sentence, with its kind. What is heard has three priorities, set by the bridge from the kind of sound
    and never by the program: the speaker's voice and the assistant's first, then the notifications,
    then the hold music and the sound of the user's tools. A notification is voiced at once, never plays
    over a voice, and is said at the first pause, once nobody speaks and the assistant has nothing left
    to say; the hold music goes down under it, in the mix. One that finds no pause before the delay set for its kind
    is never said. The assistant is told, from fixed sentences, the kind of each notification said or
    never said, never its words.

    Scenario: A notification is voiced as soon as it is asked
      Given the assistant is silent
      When a program asks to say "Your tea is ready." as a timer
      Then the bridge voices the notification "Your tea is ready."

    Scenario: A notification waits for a pause no longer than the delay of its kind
      Given the assistant is silent
      When a program asks to say "Your tea is ready." as a timer
      Then the notification waits for a pause at most 60.0 s

    Scenario: A notification voiced while all is silent is said at once
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says the notification "Your tea is ready."

    Scenario: The assistant is told the kind of a notification said
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the assistant is told that a timer notification was said

    Scenario: A notification is not said over the speaker
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification is not said while the speaker begins some words
      Given the assistant is silent
      And the speaker began some words
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification follows the acknowledgement of the speaker's words
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the notification follows the acknowledgement

    Scenario: A notification is not said over the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification follows the last sentence of the assistant's reply
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the assistant's voice for "I found three of them." is ready
      Then the notification follows the assistant's voice

    Scenario: A notification is not said during the goodbye
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge says no notification

    Scenario: A notification leaves the hold music to the mix
      Given the hold music plays
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the hold music is not stopped again

    Scenario: A notification while the assistant works brings no new wait for the hold music
      Given the assistant is working on "Where are we?"
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." is ready
      Then the bridge waits for no hold music

    Scenario: A reply after a notification plays after it
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 7.0 s

    Scenario: Notifications are said in the order they were asked
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And a program asked to say "The tests pass." as a task
      And the voice of the notification "The tests pass." was ready
      And the voice of the notification "Your tea is ready." was ready
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge says "Your tea is ready." then "The tests pass."

    Scenario: A notification is said once
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the speaker only makes a noise
      Then nothing happens

    Scenario: A notification still waiting after a cut is said at the next pause
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And a program cut the bridge off
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge says the notification "Your tea is ready."

    Scenario: A notification that finds no pause before its delay is never said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      And the notification "Your tea is ready." expired
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge says no notification

    Scenario: The assistant is told the kind of a notification never said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      When the notification "Your tea is ready." expires
      Then the assistant is told that a timer notification was never said

    Scenario: A notification already said does not expire
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      And the voice of the notification "Your tea is ready." was ready
      When the notification "Your tea is ready." expires
      Then nothing happens

    Scenario: A notification whose voice fails is never said
      Given the assistant is silent
      And a program asked to say "Your tea is ready." as a timer
      When the voice of the notification "Your tea is ready." fails
      Then the assistant is told that a timer notification was never said

    Scenario: A voice that comes for a notification already expired is not said
      Given the speaker is talking
      And a program asked to say "Your tea is ready." as a timer
      And the notification "Your tea is ready." expired
      When the voice of the notification "Your tea is ready." is ready
      Then nothing happens

  Rule: The acknowledgements and announcements the bridge plays count in what it plays
    The bridge plays its acknowledgements, announcements and warnings itself, from clips voiced at startup,
    then tells turn taking how long each one lasts. The reply plays after them, the hold music waits for
    their end, and the speaker's words cut them. The voice alone does not: without headphones, a clip
    comes back to the microphone as voice before it is transcribed, and would cut itself; its words
    come back as the bridge's own and are dropped as noise.

    Scenario: A reply after an acknowledgement plays after it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 7.0 s

    Scenario: A reply after an announcement plays after it
      Given the assistant is silent
      And an agent started and 2 are at work
      And the announcement played for 2.0 s
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 7.0 s

    Scenario: An announcement after the assistant's voice plays after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the bridge tells it says "Shall I open them?" from 8.0 s

    Scenario: The hold music waits for the end of the acknowledgement
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      When the acknowledgement plays for 2.0 s
      Then the bridge waits for the hold music for 2.0 s

    Scenario: An acknowledgement while no hold music is awaited brings none
      Given the assistant is silent
      And the speaker said "Can you hear me?", which its acknowledgement answers
      And the speaker stayed silent
      When the acknowledgement plays for 2.0 s
      Then nothing happens

    Scenario: Words said over an acknowledgement cut it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker says "No." over the acknowledgement
      Then the acknowledgement stops

    Scenario: Words that cut an acknowledgement reach the assistant plainly
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the speaker said "No." over the acknowledgement
      When the speaker stays silent
      Then the assistant hears "No."

    Scenario: A word of approval said over an acknowledgement does not cut it
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker approves with "Yes." over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: Words said as an acknowledgement ends cut nothing
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 1.0 s
      When the speaker says "No." over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: The voice alone does not cut an acknowledgement, which its own echo would do
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      When the speaker's voice is detected over the acknowledgement
      Then the acknowledgement is not stopped

    Scenario: Cutting the assistant's voice also drops an announcement queued after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker cut the assistant off
      And the speaker said "Wait."
      And the speaker stayed silent
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the bridge tells it says "Shall I open them?" from 5.0 s

    Scenario: A word that cuts the assistant's voice also drops an announcement queued after it
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker said "No." over the voice
      And the speaker stayed silent
      And the assistant replied "Shall I open them?"
      When the assistant's voice for "Shall I open them?" is ready
      Then the bridge tells it says "Shall I open them?" from 5.0 s

    Scenario: A reply resumed after a noise does not wait for an announcement the cut dropped
      Given the assistant is silent
      And the assistant is saying "I found three of them."
      And the announcement played for 2.0 s
      And the speaker cut the assistant off
      And the speaker only made a noise
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 5.0 s

    Scenario: A reply after words that cut an acknowledgement does not wait for its end
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the speaker stayed silent
      And the acknowledgement played for 2.0 s
      And the speaker said "No." over the acknowledgement
      And the speaker stayed silent
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 6.0 s

    Scenario: An announcement over the hold music brings no new wait for it
      Given the hold music plays
      When the announcement plays for 2.0 s
      Then nothing happens

  Rule: A goodbye ends the session once the speaker has heard it

    Scenario: The goodbye ends the session when its voice ends
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." is ready
      Then the bridge leaves when that voice ends

    Scenario: The goodbye waits for the sentences before it
      Given the assistant is silent
      And the assistant replied "It is pushed."
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "It is pushed." is ready
      Then the bridge does not leave yet
      And the assistant starts saying "See you tomorrow."

    Scenario: A goodbye that cannot be voiced still ends the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      When the assistant's voice for "See you tomorrow." fails
      Then the bridge leaves at once

    Scenario: Words said over the goodbye keep the session going
      Given the assistant is silent
      And the assistant is saying goodbye with "See you tomorrow."
      And the speaker cut the assistant off
      And the speaker said "Wait, one more thing."
      When the speaker stays silent
      Then the assistant hears "Wait, one more thing." as an interruption
      And the session goes on

    Scenario: A noise over the goodbye still ends the session
      Given the assistant is silent
      And the assistant said goodbye with "See you tomorrow."
      And the speaker cut the assistant off
      And the speaker only made a noise
      When the assistant's voice for "See you tomorrow." is ready
      Then the bridge leaves when that voice ends

  Rule: The assistant's voice plays as it arrives
    The speech server streams the voice of a sentence in pieces. The first piece plays at once,
    and the next sentence is synthesized once the whole voice of this one has arrived, so only one
    sentence is synthesized at a time. A synthesis whose voice is no longer wanted is abandoned,
    so the server stops voicing it.

    Scenario: The first piece of a voice plays before the rest arrives
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the assistant's voice plays

    Scenario: The next sentence waits for the whole voice of the one before
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the first piece of the assistant's voice for "Let me look at your notes." is ready
      Then the assistant says nothing yet

    Scenario: The next sentence is synthesized once the voice of the one before has arrived
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the first piece of the assistant's voice for "Let me look at your notes." was ready
      When the rest of the assistant's voice for "Let me look at your notes." arrives
      Then the assistant starts saying "I found three of them."

    Scenario: Speaking over a voice still arriving abandons its synthesis
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the speaker starts talking
      Then the synthesis under way is abandoned

    Scenario: Speaking over a voice still arriving stops it
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the speaker starts talking
      Then the assistant's voice stops

    Scenario: A noise resumes a sentence whose voice was still arriving
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      And the speaker cut the assistant off
      When the speaker only makes a noise
      Then the assistant starts saying "I found three of them."

    Scenario: Speaking while the assistant is silent abandons no synthesis
      Given the assistant is silent
      When the speaker starts talking
      Then no synthesis is abandoned

    Scenario: A voice that breaks off moves on to the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the first piece of the assistant's voice for "Let me look at your notes." was ready
      When the assistant's voice for "Let me look at your notes." fails
      Then the assistant starts saying "I found three of them."

  Rule: The bridge tells which sentence of its voice is heard from when
    Without headphones, the speaker's microphone picks up the bridge's own voice, which comes
    back as words. Telling each sentence and when it begins to play lets the hearing side
    recognise those words as the bridge's own.

    Scenario: A sentence is told from when its voice starts to play
      Given the assistant is silent
      And the assistant replied "I found three of them."
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 5.0 s

    Scenario: A sentence is told from the end of the voice before it
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the first piece of the assistant's voice for "I found three of them." is ready
      Then the bridge tells it says "I found three of them." from 3.0 s

    Scenario: A later piece of a sentence does not tell it again
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the rest of the assistant's voice for "I found three of them." arrives
      Then the bridge tells nothing it says

    Scenario: A voice held while the speaker talks is not told
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the speaker started talking
      When the assistant's voice for "I found three of them." is ready
      Then the bridge tells nothing it says

    Scenario: A recording is not told as words
      Given the assistant is silent
      And the assistant played the recording "sample.wav"
      When the recording "sample.wav" is ready
      Then the bridge tells nothing it says

  Rule: The bridge warns once when the assistant's voice cannot be made
    A speech server that restarts during a session fails every sentence until it is back, and
    the speaker would only hear silence. The first failure warns them with a sentence recorded
    in advance; the next failures do not repeat it, until a voice plays again.

    Scenario: A reply that cannot be voiced warns that the voice is lost
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the assistant's voice for "Let me look at your notes." fails
      Then the bridge warns that the voice is lost

    Scenario: The warning comes before the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      When the assistant's voice for "Let me look at your notes." fails
      Then the warning comes before the assistant starts saying "I found three of them."

    Scenario: The next failure does not warn again
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." failed
      When the assistant's voice for "I found three of them." fails
      Then the bridge does not warn that the voice is lost

    Scenario: The next failure still moves on to the next sentence
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant replied "Shall I open them?"
      And the assistant's voice for "Let me look at your notes." failed
      When the assistant's voice for "I found three of them." fails
      Then the assistant starts saying "Shall I open them?"

    Scenario: A voice that plays again warns again at the next failure
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." failed
      And the first piece of the assistant's voice for "I found three of them." was ready
      When the assistant's voice for "I found three of them." fails
      Then the bridge warns that the voice is lost

    Scenario: A failure for an older sentence does not warn
      Given the assistant is silent
      And the assistant replied "Let me look at your notes." then "I found three of them."
      And the assistant's voice for "Let me look at your notes." was ready
      When the voice of an older sentence fails
      Then nothing happens

  Rule: Reloaded settings apply from the next wait
    The bridge reloads its settings when asked to, while the conversation goes on. A wait already
    under way keeps the length it started with; the waits that follow take the new settings.

    Scenario: Reloading the settings does nothing at once
      Given the assistant is silent
      When the settings are reloaded with a settle of 2.0 s, music after 3.0 s and an answer awaited for 20.0 s
      Then nothing happens

    Scenario: A wait under way keeps the length it started with
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the settings are reloaded with a settle of 2.0 s, music after 3.0 s and an answer awaited for 20.0 s
      Then nothing happens

    Scenario: The speaker's next words wait for the reloaded settle
      Given the assistant is silent
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s and an answer awaited for 20.0 s
      When the speaker says "Where are we?"
      Then the bridge waits for 2.0 s of silence

    Scenario: The hold music waits for the reloaded delay
      Given the assistant is silent
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s and an answer awaited for 20.0 s
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits for the hold music for 3.0 s

    Scenario: An assistant never heard from is waited for as long as the reloaded settings say
      Given the assistant has not answered since the bridge started
      And the settings were reloaded with a settle of 2.0 s, music after 3.0 s and an answer awaited for 20.0 s
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the bridge waits 20.0 s for the assistant to answer

  Rule: A rebuilt voice is taken between turns
    A reload that changes the voice voices the clips again in the background, and one that changes
    the hold music or the clips builds them again. The new set is taken at once when nothing is
    said, heard or held, and otherwise waits for the conversation to go quiet, so that a reply or
    the hold music never changes halfway through.

    Scenario: A rebuilt voice is taken at once when the conversation is quiet
      Given the assistant is silent
      When the bridge has rebuilt its voice
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the reply under way
      Given the assistant is replying "Let me look at your notes." then "I found three of them."
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the reply is voiced
      Given the assistant is silent
      And the assistant replied "I found three of them."
      And the bridge rebuilt its voice
      When the assistant's voice for "I found three of them." is ready
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits while the speaker talks
      Given the speaker is talking
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice waits for the speaker's words to be forwarded
      Given the assistant is silent
      And the speaker said "Where are we?"
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the speaker's words are forwarded
      Given the assistant is silent
      And the speaker said "Where are we?"
      And the bridge rebuilt its voice
      When the speaker stays silent
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the hold music to stop
      Given the hold music plays
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken once the hold music stops
      Given the hold music plays
      And the bridge rebuilt its voice
      When the assistant is done
      Then the bridge takes the rebuilt voice

    Scenario: A rebuilt voice waits for the goodbye
      Given the assistant is silent
      And the assistant said goodbye with "Goodbye."
      When the bridge has rebuilt its voice
      Then the bridge does not take the rebuilt voice yet

    Scenario: A rebuilt voice is taken only once
      Given the assistant is silent
      And the bridge rebuilt its voice
      When the speaker makes a sound too short to be heard
      Then the bridge does not take the rebuilt voice again

  Rule: Nothing the speaker says is taken until the voice is ready
    The bridge starts with Claude Code, before the speech server can speak, so that the session
    does not wait for it to load. Until the voice is ready, no reply could be voiced: what the
    speaker says is dropped, neither forwarded to the assistant nor run as an order, and their
    voice cuts nothing.

    Scenario: Words said while the voice loads are dropped
      Given the voice is loading
      When the speaker says "Where are we?"
      Then the bridge drops "Where are we?"

    Scenario: Words said while the voice loads never reach the assistant
      Given the voice is loading
      When the speaker says "Where are we?"
      Then the assistant hears nothing yet

    Scenario: An order said while the voice loads is not run
      Given the voice is loading
      When the speaker gives the order "pause the music" without a name
      Then the bridge drops "pause the music"

    Scenario: A noise while the voice loads is not dropped as words
      Given the voice is loading
      When the speaker only makes a noise
      Then nothing happens

    Scenario: The speaker's voice while the voice loads cuts nothing
      Given the voice is loading
      When the speaker starts talking
      Then nothing happens

    Scenario: Words said once the voice is ready reach the assistant
      Given the voice is loading
      And the voice became ready
      And the speaker said "Where are we?"
      When the speaker stays silent
      Then the assistant hears "Where are we?"

  Rule: While the voice loads, the bridge says so and plays its startup music
    The speech server takes about two minutes to load. A clip recorded at an earlier start says
    that the voice is starting, then a startup music, unlike the hold music, plays until the voice
    is ready; the hold music waits for it. Once ready, the bridge says so with the voice itself.

    Scenario: The bridge says that the voice is starting
      Given the bridge started before the voice
      When the voice is found loading
      Then the bridge says that the voice is starting

    Scenario: The startup music plays after the notice
      Given the bridge started before the voice
      When the voice is found loading
      Then the startup music starts after the notice

    Scenario: A voice found loading again says nothing more
      Given the voice is loading
      When the voice is found loading
      Then nothing happens

    Scenario: The hold music waits for the voice
      Given the voice is loading
      And the assistant told the bridge it works
      When the wait goes on
      Then the hold music does not start

    Scenario: The startup music stops once the voice is ready
      Given the voice is loading
      When the voice becomes ready
      Then the startup music stops

    Scenario: The bridge says it is ready once the voice is
      Given the voice is loading
      When the voice becomes ready
      Then the assistant starts saying "Ready to start."

    Scenario: A voice ready at once says nothing of its readiness
      Given the bridge started before the voice
      When the voice becomes ready
      Then nothing happens

    Scenario: A voice ready again changes nothing
      Given the voice is loading
      And the voice became ready
      When the voice becomes ready
      Then nothing happens
