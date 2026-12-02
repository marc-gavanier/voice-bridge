# Aican

Talk to a [Claude Code](https://code.claude.com) session from your phone, hands-free and without looking at a screen. You speak in a Mumble app; the bridge transcribes what you say, hands it to Claude Code as a [channel](https://code.claude.com/docs/en/channels-reference) message, and reads Claude's replies back into your headset. Everything but the Claude model itself runs on your own machines.

## How it works

```mermaid
flowchart LR
    phone["Mumble app<br/>on the phone"]
    server["Mumble server"]
    subgraph machine["Your machine, with an NVIDIA GPU"]
        claude["Claude Code session"]
        bridge["Aican<br/>Silero, Whisper, MiniLM"]
        voxtral["Voxtral<br/>vLLM, systemd user unit"]
        hook["aican-tool-hook<br/>PreToolUse hook"]
        accepted["Your accepted tools<br/>MCP servers on stdio"]
        service["aican-serve-tool<br/>one per accepted D-Bus tool"]
        app["An application on D-Bus,<br/>such as VLC through MPRIS"]
        flag[("stop flag")]
        activity["aican-activity-hook<br/>UserPromptSubmit, PreToolUse, Stop, StopFailure,<br/>SessionEnd, SubagentStart, SubagentStop hooks"]
        tools["Any program that plays sound,<br/>such as a music player"]
        output["Aican output<br/>pw-record, a PipeWire output<br/>the bridge creates and removes"]
        programs["Your own programs,<br/>such as a systemd timer"]
        reload["aican-reload"]
        pidfile[("PID file")]
        config[("config.toml")]
    end
    api["Anthropic API"]
    app["Claude app"]

    phone <-->|"voice, Opus over TLS"| server
    server <-->|"voice, Opus over TLS<br/>pinned certificate"| bridge
    claude -->|"starts, MCP over stdio"| bridge
    claude -->|"starts, MCP over stdio"| accepted
    claude -->|"starts, MCP over stdio"| service
    service -->|"accepted calls on the session bus,<br/>or the launch of its desktop entry or of its launch command"| app
    bridge -->|"channel message"| claude
    claude -->|"reply, board and play tools"| bridge
    bridge -->|"reads a file Claude asks to play"| clips[("clips directories")]
    bridge -.->|"what it hears and plays, as WAV takes,<br/>only when the settings turn it on"| recordings[("recordings directory")]
    bridge -->|"creates, removes"| flag
    claude -->|"before each tool"| hook -->|"reads"| flag
    claude -->|"turn or agent starts or ends,<br/>an agent calls a tool"| activity -->|"busy, idle, agent started, acted or finished,<br/>JSON lines over a Unix socket"| bridge
    bridge -->|"HTTP, one sentence at a time"| voxtral
    tools -->|"plays to"| output -->|"raw PCM over a pipe"| bridge
    programs -->|"Cut, Announce<br/>D-Bus on the session bus"| bridge
    bridge -->|"writes, holds locked, removes"| pidfile
    reload -->|"reads"| pidfile
    reload -->|"SIGHUP"| bridge
    bridge -->|"reads again on SIGHUP"| config
    claude <-->|"HTTPS"| api
    app -.->|"Remote Control, optional"| claude
```

1. **Your Mumble app** sends your voice to a Mumble server.
2. **The bridge** listens to one person only: the user whose client certificate matches `transport.mumble.speaker_certificate_hash`. A sound counts as voice when it is loud enough and [Silero VAD](https://github.com/snakers4/silero-vad) recognises speech in it, so a loud noise alone is neither transcribed nor taken for an interruption. Before that, with `livekit` as `input_processing.adapter`, WebRTC's echo canceller takes out of what is heard the bridge's own sound coming back through the phone's microphone, set against what the bridge played as long before as the echo comes back, a delay the bridge follows as it changes, so that its echo is not taken for your voice ([ADR-064](docs/decisions/ADR-064-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md), [ADR-071](docs/decisions/ADR-071-the-bridge-follows-the-delay-of-the-echo-with-gcc-phat-from-pyroomacoustics.md)). Silero's model, 2 MB, is downloaded from its repository at a pinned commit and checked against its SHA-256 on first start. About 0.8 s of silence ends a sentence; with `smart_turn` as `end_of_turn.adapter`, [Smart Turn](https://github.com/pipecat-ai/smart-turn) judges from the audio after a 0.2 s pause whether you have finished: it ends the sentence there when you have, and waits up to 2 s of silence when you have not.
3. **Whisper**, through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the GPU, transcribes the sentence. Without headphones, the phone's microphone picks up the bridge's own voice, which comes back as words; the bridge keeps each sentence it said with the moment it began to play, and drops as noise the words that match one of the sentences of the last `echo_filter.window` seconds ([ADR-044](docs/decisions/ADR-044-the-bridge-drops-its-own-sentences-heard-back-in-the-transcripts.md)). [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) compares them, letting through a transcript that is distorted or cut: four words or more count as an echo when they are at least `echo_filter.likeness` alike with a stretch of what was said, sentences joined in the order they played; fewer words only when they match one whole sentence, such as an acknowledgement, so that a « oui » or an option you repeat from a question still reaches Claude.
4. **The `voice` channel** pushes the text into the Claude Code session once you have kept silent for `end_of_turn.settle` since the end of your voice, 1.2 s by default: speaking again within it holds the words back, and the sentences said with pauses reach Claude as one message, so Claude neither hears nor answers half a thought ([ADR-012](docs/decisions/ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md)). With them, the bridge plays a short acknowledgement in Claude's voice, without waiting for Claude: none if Claude is still voicing or saying a reply, or if one already played since Claude last replied, otherwise one suited to what you said: a small multilingual model, MiniLM, turns your words into a vector of their meaning and compares it with the example sentences of fourteen routes set in one TOML file per language in [`languages/`](src/aican/configuration/languages), such as a request, a question, a reported problem, an unfinished sentence, a compliment, a yes that launches an action or one that only agrees, or a stop; the closest route above its threshold gives one of its sentences, a neutral one that only says the message arrived plays when no route is close enough, or, when the words end with a question mark, one that only says the bridge looks into it, such as « Je regarde. » ([ADR-032](docs/decisions/ADR-032-a-question-no-route-understands-gets-a-neutral-acknowledgement-of-its-own.md)), and the same sentence never plays twice in a row, even from two routes ([ADR-010](docs/decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), [ADR-025](docs/decisions/ADR-025-the-acknowledgements-follow-a-reviewed-set-of-principles.md)). The sentences are synthesized once, when Voxtral is ready, kept in memory, and cached on disk under `cache_directory`, so later starts do not voice them again. The acknowledgement is chosen as your words are pushed, and they reach Claude with it in an `acknowledgement` attribute, so the instructions tell Claude not to acknowledge a second time. With `acknowledgement.adapter = "claude_code"`, a Claude model may write it instead, as [Acknowledgements written by Claude](#acknowledgements-written-by-claude) says.
   When your words ask to stop, such as « stop », « laisse tomber » or « ne fais pas ça », the bridge creates the file `assistant.claude_code.stop_flag`, and the next sentence that does not ask to stop removes it. While it exists, `aican-tool-hook`, a `PreToolUse` hook the launcher registers, refuses Claude and its agents every tool but `reply`, `TaskStop`, `ToolSearch`, which loads `TaskStop` when Claude Code defers it, `SubagentHandback`, with which a stopped agent hands back what it did, and the tools of your accepted applications, so Claude stops from its next tool call; a tool already running still runs to its end ([ADR-062](docs/decisions/ADR-062-a-stop-lets-taskstop-be-loaded-and-a-stopped-agent-hand-back.md)). The router hears the verb, not what it is aimed at, so « Tu peux l'arrêter, c'est bon », said of a video playing, is taken as a stop and acknowledged as one; your applications' tools stay allowed so that Claude can still stop the one you meant ([ADR-063](docs/decisions/ADR-063-a-stop-spares-the-tools-of-the-users-applications.md)).
   Claude itself only talks and hands out work, so that you can keep talking while the work goes on ([ADR-015](docs/decisions/ADR-015-the-main-agent-delegates-in-voice-sessions.md)): the instructions tell it to hand every task that is not instant to a background agent and end its turn at once, and the same hook enforces it. It refuses the main agent every tool but speaking (`reply`, `end_session`, `play`), starting and steering agents (`Agent`, `SendMessage`, `TaskStop`, `ListAgents`, `Workflow`, and the bridge's `board`), reading (`Read`, `Grep`, `Glob`), loading tools and skills (`ToolSearch`, `Skill`), scheduling (`ScheduleWakeup`, `CronCreate`, `CronList`, `CronDelete`) and the task list (`TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TodoWrite`), with a reason that tells it to delegate; the agents it starts keep every tool. Claude Code marks an agent's tool call with an `agent_id`, absent from the main agent's. This holds in every session the launcher starts, even when you type; to let Claude work by itself, start Claude Code without the launcher.
   With a `hold_music.source` set, music fills the wait whenever Claude works and stays silent, without Claude having to say so ([ADR-014](docs/decisions/ADR-014-claude-codes-hooks-tell-when-claude-works.md)). Claude works from the moment your words are pushed to it, or from a turn Claude Code starts on its own, such as a background agent reporting back, until Claude Code's `Stop` hook reports no agent left in the background, or `StopFailure` or `SessionEnd` runs: shells and monitors left in the background do not count, so the music plays only while the board can show an agent at work ([ADR-055](docs/decisions/ADR-055-a-stop-keeps-claude-at-work-only-while-an-agent-is.md)): `aican-activity-hook`, which the launcher registers on those hooks and on `UserPromptSubmit`, tells the bridge over the Unix socket `assistant.claude_code.activity_socket`. The music starts `hold_music.delay`, 2 s by default, after any voice still playing ends, rises over `hold_music.fade_in`, waits while you speak, while your words wait to reach Claude, and after an acknowledgement or announcement until its end, and never starts twice. Once it plays, nothing but Claude being done, or a cut, stops it: under a voice, yours or the bridge's, a clip or the sound of your programs, it goes down in the mix and comes back up after a quiet time, as the sound of your programs does, read only as far as it is heard, so that it resumes where it was ([ADR-065](docs/decisions/ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). When Claude is done it falls over `hold_music.fade_out`, and the next hold picks up the track where it left off. The music is read through the audio source port that `play` also uses, with a file, a folder or a live stream as its adapter, and decoded as it plays, a little ahead: a file loops at its end; a folder plays its tracks, subfolders included, in a shuffled order, reshuffled after each pass, the first of a pass never the last of the one before; a stream, an HTTP or HTTPS address such as an Icecast or Shoutcast radio in `[hold_music.source.stream]`, cannot be resumed, so it is opened at each hold and closed when the hold ends, gives up after `timeout`, 10 s by default, to open or to read, and is reconnected by FFmpeg within as long when it drops. A Subsonic server, such as Navidrome, gives songs drawn at random from its library, [set as below](#hold-music-from-a-subsonic-server). A source that gives no audio, or a track that fails before any sound, leaves the rest of the hold silent and is logged as `hold music silent`; a track cut after its first sound gives way to the next one. After an interrupt with Escape, Claude Code runs no `Stop` hook, so the music goes on until you speak or the next turn ends. Words whose acknowledgement fully answers them, those of the routes marked `answers` in the language file, presence, thanks and compliment, such as « Tu m'entends ? » answered by « Je t'entends. », give Claude nothing to do, and bring no music, unless Claude was already at work, they were said in pieces, or you cut Claude off with them ([ADR-026](docs/decisions/ADR-026-words-the-acknowledgement-answers-bring-no-hold-music.md)).
   Until one of Claude Code's hooks has told the bridge that Claude works or is done, the bridge cannot know that the session takes your words: Claude Code may still wait on its screen for a confirmation, such as the warning that `--dangerously-load-development-channels` shows at every launch, while the `voice` channel already runs. Words that reach such a session and get no hook within `assistant.claude_code.unanswered_after`, 10 s by default, stop the hold music and get the language file's `unanswered` sentence instead, « Claude ne répond pas : la session attend sans doute une confirmation sur l'écran de l'ordinateur. » in French, voiced like a reply; the next words wait again, and the session takes them all once it is confirmed ([ADR-033](docs/decisions/ADR-033-the-bridge-says-when-claude-code-never-answered.md)). Once a hook has been heard, words Claude Code does not take at once are only queued behind its turn, and the bridge says nothing.
   The bridge also keeps the board of the agents at work, as a dashboard would on a screen ([ADR-016](docs/decisions/ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)). The same hook, registered on `SubagentStart` and `SubagentStop` too, tells it each agent that starts, with its id and type, and each one that finishes, with its last message; Claude Code waits for it on these two, so that a stop and the start that follows it arrive in order. An agent resumed with `SendMessage` stops then starts again: its entry goes back to work with its first start time and a count of its resumes. An agent without a type, or one never seen starting, such as Claude Code's internal agents, is not counted. The background tasks listed on `Stop` and `SubagentStop` give each agent the description of its task, and heal the board ([ADR-022](docs/decisions/ADR-022-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)): a background agent no longer listed is finished, and a listed one the board never heard of is added. The same hook, registered on `PreToolUse` beside the tool hook but run in the background, tells the bridge each tool call of an agent, which Claude Code marks with the agent's `agent_id` ([ADR-028](docs/decisions/ADR-028-the-board-tells-each-agents-latest-action.md)): a short action, stamped when the hook runs, such as the command's own `description` (« Watch the CI »), `Read board.py`, `WebFetch code.claude.com` or `Agent Find the endpoints`, never a command, a path, an address or a file's content, on one line of at most 120 characters. Claude reads the board with the `board` tool, which returns the agents at work, since when and on what, with their latest action, its moment and the count of actions, so that it can say what a task is doing right now, and the twenty latest that finished with their last message, so it can say what runs even after its context was summarized. The board also says whether it can be trusted: when no hook told the bridge that Claude was busy within 30 s of a message forwarded to it, the hooks may be failing, and the tool answers `"reliable": false` with the reason until the next stop that lists the tasks. Each time the number of agents at work changes and is two or more, going up or down, the bridge says how many tasks are in progress, only as a count and never what they do, such as « Deux tâches en cours. » or « Plus de dix tâches en cours. » ([ADR-019](docs/decisions/ADR-019-the-bridge-announces-only-two-or-more-tasks-at-work.md), [ADR-045](docs/decisions/ADR-045-the-bridge-counts-the-tasks-at-work-up-to-ten.md)); one agent at work, or none, is never announced, since the hold music already tells it. The sentences, for two to ten tasks and beyond, are in each language's TOML file, voiced at startup and cached like the acknowledgements. An announcement never cuts a voice: it waits for the end of Claude's reply and of your words, says only the latest count when several changes came meanwhile, drops it when the count fell below two meanwhile, and the hold music goes down under it.
5. **Claude** answers with the `reply` tool, and **[Voxtral](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603)** speaks the answer, sentence by sentence. The bridge asks the speech server to stream each sentence's voice as raw PCM, and plays each piece as it arrives, about 0.15 s after asking, whatever the length of the sentence; the next sentence is asked for once the whole voice of this one has arrived ([ADR-029](docs/decisions/ADR-029-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)). Each piece goes through the post-processing of the voice, which paces it to `post_processing.speed` with FFmpeg's `atempo` filter, at the server's rate, before it is resampled to Mumble's 48 kHz ([ADR-050](docs/decisions/ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md)); the acknowledgements and announcements, voiced once at startup, are asked for whole. Each sentence is voiced whole, the first one included, since its first sound comes as soon with a long sentence as with a short one ([ADR-041](docs/decisions/ADR-041-the-first-sentence-is-voiced-whole.md)).
   Claude can also let you hear an audio file, such as a recording or samples to compare, with the `play` tool: an absolute `path` and an optional `label`, a few words said just before the file ([ADR-021](docs/decisions/ADR-021-claude-plays-audio-files-from-one-directory.md), [ADR-040](docs/decisions/ADR-040-claude-plays-clips-streamed-from-a-list-of-directories.md)). The clips come from an audio source with the folder as its adapter, the same port the hold music reads: the bridge plays only a file inside one of `clips.source.folder.directories`, `~/.local/state/aican/clips` alone by default, once its path is resolved with links followed, with an audio suffix (`.aac`, `.flac`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav`), and whose first sound FFmpeg decodes; otherwise the tool answers with the reason, for Claude to fix its call. Its size and length are not limited: when its turn comes, the file is decoded as it plays, in pieces of half a second sent at most five seconds ahead of what was heard, and it takes its turn like a sentence of a reply, after what Claude still has to say. It plays on a layer of its own, above the sound of your programs and the hold music, which go down to nothing under it, and Claude's next sentence waits for its end. When you speak over it, it is not cut: it falls to nothing within `ducking.drop` and pauses, then plays on from where it was once you have been quiet for `ducking.quiet`, whether you said words, which reach Claude plainly, or only made a noise; only a stop, such as « stop », stops it, even past the end first planned, since the bridge moves that end by as long as each pause ([ADR-065](docs/decisions/ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). The tool's description gives Claude the directories, and the instructions tell it to have a file copied into one of them first.

The sound of your own tools, such as a music player, comes into the call too, with nothing proper to any of them ([ADR-046](docs/decisions/ADR-046-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)). At start, the bridge runs PipeWire's `pw-record` as an audio output of its own, named `aican`, with the lowest priority, so it never becomes the default; the output goes away when the bridge stops, and nothing needs setting up on the machine. Whatever a program plays to that output, chosen in its own settings or the desktop's, or given in `PULSE_SINK` to an application the bridge launches, as [An application on D-Bus](#an-application-on-d-bus) says, reaches you mixed under the bridge's voice; the bridge's voice never goes through it, and silence is not sent. `tool_sound.pipewire.target` takes the sound of an existing output instead, and `tool_sound.adapter = "none"` leaves it out. Every sound the bridge mixes has a priority, the same rule moving each one below the voice ([ADR-065](docs/decisions/ADR-065-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)): your voice and the bridge's, its acknowledgements, announcements and notifications included, first; then a clip Claude plays; then the sound of your programs; then the hold music. Whenever a sound of a higher priority plays, or you speak, a lower one goes down at once to `ducking.lowered` of its level within `ducking.drop`, 0.3 within 0.15 s by default, then fades on to nothing within `ducking.fade`, 5 s, as it lasts; once they have all been quiet for `ducking.quiet`, 0.5 s, it comes back up within `ducking.rise`, 1.5 s. So the hold music falls silent under the sound of your programs, and both under a clip. Your voice counts from the first sound voice detection keeps, before it is long enough to cut Claude off, until your sentence ends or is dismissed as noise. A clip, which plays in turn, falls straight to nothing within `ducking.drop` instead, so that it pauses as soon as you speak. At nothing, a sound that can resume, the hold music or a clip, pauses and plays on from where it was; the sound of your programs is live, and keeps playing unheard: pausing the program itself is not done yet (#223). Cutting Claude off, or asking it to stop, stops the bridge's voice and its clip, never that sound nor the hold music. This assumes a headset or a close microphone: a microphone that hears the music from loudspeakers may take singing for your voice and keep it down.

Your own programs, such as a timer that rings or a task that ends, can cut the bridge off or have it say a notification, through its interface `io.github.tin_can_agents.Aican` on your session bus, which only your own session reaches ([ADR-058](docs/decisions/ADR-058-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md); see [Local control](#local-control)). A cut stops at once Claude's voice, what it still had to say, the synthesis under way, the acknowledgements and announcements, and the hold music, and nothing of it comes back; as after a spoken stop, Claude's tools are refused until your next words, and Claude is told, in a fixed sentence of the language file, whether you missed the end of its reply, and asked to stop its work and wait for you. A notification is a sentence and a kind, such as `timer` or `task`: the bridge voices it at once and says it at the first pause, once nobody speaks, your words have reached Claude and Claude has nothing left to say, never over a voice; the hold music goes down under it, and your words cut it as they cut an acknowledgement. What is heard has its priorities set by the bridge from the kind of sound, never by the program: your voice and Claude's first, then the notifications, which wait for a pause, then a clip, the sound of your tools and the hold music, which go down under them. A notification that finds no pause within the delay of its kind, set in `local_control.notifications`, or whose voice fails, is never said. Claude is told the kind of each notification said, so it does not repeat it, or never said, so it can tell you one came; never its words.

Speaking while Claude talks cuts its voice: the bridge pauses the reply, and closes the stream of the sentence still arriving, so the server stops voicing it. If what interrupted was only noise, the reply resumes; if you said something, the rest of the reply is dropped and your words reach Claude marked as an interruption. A reply you have not heard a sound of yet is not cut: it waits for the end of your words and plays after them. A word as short as « stop » holds less voice than `voice_activity.barge_in`, so it does not cut Claude off as you say it: once transcribed and understood as a stop, it cuts the voice itself and drops the rest of the reply. Any other short word does the same once transcribed, about 0.7 s after you stop speaking, the end of turn and Whisper's time, and up to `end_of_turn.smart_turn.unfinished_silence` later when Smart Turn judges it unfinished, such as « ou alors… »; it also stops an acknowledgement or announcement still playing, while the hold music only goes down under your voice. A word of approval, one or several of the list `approvals` of the language's TOML file in [`languages/`](src/aican/configuration/languages), such as « oui », « hm » or « d'accord », cuts nothing: it reaches Claude like any words, and the next sentence of the reply waits for it. A voice detected after a first short word still cuts what plays. Your voice alone never cuts an acknowledgement or an announcement, since its own echo without headphones would: your words do, once transcribed; the reply that follows them waits for their end ([ADR-048](docs/decisions/ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). Claude's work in progress goes on either way.

Saying the session is over, in your own words, ends it: Claude calls the `end_session` tool with a goodbye, asking you to confirm when in doubt; the bridge says the goodbye after any reply still to come, then sends SIGTERM to the process ID `claude-voice.sh` passes as `AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`, its own, and the launcher passes it on to Claude Code; the bridge ends with it. Speaking over the goodbye keeps the session going. `claude-voice.sh --continue` resumes the conversation later ([ADR-011](docs/decisions/ADR-011-a-goodbye-ends-claude-code-with-sigterm.md)).

```mermaid
sequenceDiagram
    actor you as You
    participant bridge as Aican
    participant claude as Claude Code
    participant voxtral as Voxtral

    opt Voxtral still loads when the session starts
        bridge->>you: the voice is starting, recorded at an earlier start, then the startup music
        Note over bridge: what you say is dropped:<br/>nothing reaches Claude, no order runs
        voxtral-->>bridge: health answers
        bridge->>you: ready to start, then the greeting, in the voice
    end
    you->>bridge: speak
    Note over bridge: Silero hears voice,<br/>Smart Turn after a short pause,<br/>or 0.8 s of silence, ends the sentence
    bridge->>bridge: Whisper transcribes
    opt you go on within end_of_turn.settle
        you->>bridge: speak again
        bridge->>bridge: Whisper transcribes, joins the pieces
    end
    bridge->>claude: channel message, once you stayed silent
    bridge->>you: acknowledgement, recorded at startup
    claude->>bridge: reply tool
    loop each sentence
        bridge->>voxtral: synthesize, streamed
        loop each piece of the voice
            voxtral-->>bridge: speech
            bridge->>you: play, paced and resampled
        end
    end
    opt Claude works and stays silent, unless the acknowledgement answered you
        bridge->>you: hold music, until Claude is done
        Note over bridge: never started while you speak, never started twice;<br/>down under every voice, clip or program, back up after a quiet time
    end
    opt no hook heard yet from Claude Code, within assistant.claude_code.unanswered_after
        bridge->>you: Claude does not answer, a confirmation probably waits on its screen
    end
    claude-->>bridge: hooks: busy, then idle once no agent is left in the background
    opt an agent calls a tool
        claude-->>bridge: hook, not waited for: agent acted, with a short action and its moment
    end
    opt an agent starts or finishes
        claude-->>bridge: hooks: agent started, or finished with its last message
        bridge->>you: how many tasks are in progress, when two or more, recorded at startup, once nobody speaks
    end
    opt Claude lets you hear an audio file
        claude->>bridge: play tool, a path in a clips directory and a label
        bridge-->>claude: sent, or why the file is refused
        bridge->>you: the label, then the file streamed as it is decoded, after what Claude still has to say
        Note over bridge: paused while you speak, played on from where it was once you are quiet;<br/>only a stop stops it
    end
    opt a program plays to the bridge's output
        bridge->>you: its sound, under the voice and the clips
        Note over bridge: down quickly as soon as you or the bridge speak or a clip plays,<br/>fading on as it lasts, back up after a quiet time
    end
    opt you ask what runs
        claude->>bridge: board tool
        bridge-->>claude: agents at work with their latest action, and finished
    end
    opt a program of yours cuts the bridge off, on the session bus
        Note over bridge: Claude's voice, what it still had to say,<br/>the clips and the hold music stop; the stop flag is created
        bridge->>claude: channel message of the bridge: what was cut, stop the work and wait
    end
    opt a program of yours asks to say a notification of a kind, on the session bus
        bridge->>voxtral: synthesize the sentence at once
        Note over bridge: waits for the first pause: nobody speaks,<br/>your words have gone, Claude has nothing left to say
        bridge->>you: the notification, the hold music going down under it
        bridge->>claude: channel message of the bridge: a notification of that kind was said, or never was within its delay
    end
    opt you speak while Claude talks
        bridge->>bridge: pause the reply
        alt only noise, or the bridge's own words heard back
            bridge->>you: resume the reply
        else words
            bridge->>claude: channel message, marked as an interruption
            Note over bridge: the rest of the reply is dropped
        end
    end
    opt you say a short word while the bridge talks or plays, too briefly to cut it off
        bridge->>bridge: Whisper transcribes it
        alt a word of approval of the language, such as « oui » or « hm »
            Note over bridge: the voice and the hold music go on
        else any other word
            Note over bridge: the voice, an acknowledgement or announcement stop,<br/>the hold music goes down; the rest of the reply is dropped
            bridge->>claude: channel message, marked as an interruption if it cut the reply
        end
    end
    opt you give an order to one of your tools, such as « pause VLC » or « VLC stop »
        bridge->>bridge: Whisper transcribes, the order is recognised from the accepted sheets
        Note over bridge: Claude's voice is not cut, even by « stop VLC »
        bridge->>bridge: once you stayed silent, run the command on the session bus
        alt done
            Note over bridge: nothing is said and Claude takes no turn
        else not runnable or failed
            bridge->>claude: channel message, with what failed in order_failed
        end
    end
    opt you ask to stop while Claude talks, too briefly to cut it off
        bridge->>bridge: Whisper transcribes, the stop route matches
        Note over bridge: the voice stops, the rest of the reply is dropped
        bridge->>claude: channel message, marked as an interruption
    end
    opt you change the voice and run aican-reload
        bridge->>voxtral: one sentence in the new voice
        alt refused, such as a model Voxtral does not serve
            Note over bridge: the running voice stays, the log says why
        else voiced
            bridge->>voxtral: every acknowledgement and announcement again, in the background
            Note over bridge: the old voice and clips play until the whole set is ready,<br/>then the new ones are taken once nothing is said, heard or held
        end
    end
```

## Requirements

- Linux with an NVIDIA GPU able to hold Voxtral and Whisper together, about 14 GB of video memory.
- [uv](https://docs.astral.sh/uv/). It brings Python 3.14 and, with the `cuda` extra, the CUDA libraries Whisper needs on the GPU.
- A Mumble server, version 1.5 or later. Voice reaches the bridge through the server's TLS connection, which [pymumble-rev](https://github.com/AidenOfficial/PyMumble) requires.
- A Mumble app on the phone, such as [Mumla](https://mumla-app.gitlab.io/) on Android.
- Claude Code with channels enabled. Channels are a research preview: a channel outside Anthropic's allowlist loads with `--dangerously-load-development-channels`, which the launcher passes.
- [PipeWire](https://pipewire.org/) with its `pw-record` tool, only to bring the sound of your own programs into the call; without it, the bridge logs that the sound cannot be captured and goes on.
- [Graphviz](https://graphviz.org/), only to draw the architecture diagram.

## Install

```bash
uv sync --extra cuda
```

The `cuda` extra brings cuBLAS and cuDNN for CUDA 12, about a gigabyte, which `scripts/with-cuda.sh` points Whisper at and the launcher adds itself ([ADR-004](docs/decisions/ADR-004-cuda-libraries-from-pip.md)). Without it, `uv sync` installs no NVIDIA package: Whisper then runs on the CPU, or on the GPU with the CUDA libraries of the system.

OpenTelemetry's SDK and its file exporter come with every install, to [keep traces and metrics on the machine](#read-the-traces-and-metrics). `uv sync --extra otel` adds zero-code instrumentation and the OTLP and Prometheus exporters, to [export traces, metrics and the log](#export-traces-metrics-and-the-log) to a collector instead; `--extra sentry` adds Sentry, to [report errors](#report-errors-to-sentry). The launcher adds them itself when [their variables are set](#one-tool-per-signal). `--extra livekit` adds LiveKit's SDK, about 30 MB, whose WebRTC echo canceller [cancels the echo](#cancel-the-echo) when the settings choose it, and pyroomacoustics with SciPy, about 40 MB, which follow its delay; the launcher does not add it, so install it with `uv sync --extra cuda --extra livekit`.

## Configure

The bridge reads `~/.config/aican/config.toml`; `--config` points at another file. Each step of the voice chain has its own section, which names the adapter that fills it with `adapter`; the adapter's own settings sit in a sub-section named after it, and what holds whatever the adapter stays in the step's section, such as `[transport]` with `adapter = "mumble"` and `[transport.mumble]` ([ADR-035](docs/decisions/ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)). Variables named `AICAN_<KEY>`, or `AICAN_<SECTION>__<KEY>` for a key inside a section, one `__` per level, such as `AICAN_TRANSPORT__MUMBLE__PASSWORD`, override the file. An unknown key, a sub-section of an adapter the step did not choose, or a missing value stops the bridge at start. Start from [`config.example.toml`](config.example.toml) and keep the file readable by you only, since it holds the server password:

```bash
mkdir -p ~/.config/aican
cp config.example.toml ~/.config/aican/config.toml
chmod 600 ~/.config/aican/config.toml
```

Every key, its default and what it does are described in the settings themselves, and the documentation is generated from the schema they produce, the common settings of each step and those of each adapter, so it cannot fall out of step with the code ([ADR-052](docs/decisions/ADR-052-only-the-adapters-that-declare-a-tool-import-it.md)). It is never committed: write it with

```bash
scripts/settings-doc.sh settings.md
```

or download it as the `settings` artifact of any run of the Checks workflow.

### Hold music from a Subsonic server

Navidrome, and any other server of the [Subsonic API](https://www.subsonic.org/pages/api.jsp), can give the hold music: the bridge asks `getRandomSongs` for a batch of songs, plays them in turn, each from its `stream`, and asks for another batch when it runs out; each hold picks up the song where the last one stopped ([ADR-056](docs/decisions/ADR-056-hold-music-from-a-live-stream-or-a-subsonic-server-falls-silent-when-they-fail.md)).

```toml
[hold_music.source]
adapter = "subsonic"

[hold_music.source.subsonic]
url = "https://navidrome.example.org"
user = "marc"
genre = "Jazz"
stream_format = "opus"
```

The password is best kept out of `config.toml`, in the [tools' environment file](#one-tool-per-signal), `~/.config/aican/environment`, readable by you only, whose variables the launcher passes to the bridge:

```bash
AICAN_HOLD_MUSIC__SOURCE__SUBSONIC__PASSWORD=…
```

It never travels: each request carries a token, the MD5 of the password and of a salt drawn afresh, as the Subsonic API asks, and the log names a song by its artist and title, never by its address. A server out of reach, an HTTP error, a wrong password or an empty library leaves the hold silent and is logged as `hold music silent`.

### Acknowledgements written by Claude

The acknowledgement can be written by a small Claude model rather than drawn from the router's sentences, as a trial ([ADR-070](docs/decisions/ADR-070-claude-code-may-write-the-acknowledgement-and-the-router-stays-its-fallback.md)):

```toml
[acknowledgement]
adapter = "claude_code"
wait = 0.6

[acknowledgement.claude_code]
model = "haiku"
```

The bridge runs Claude Code, the `claude` program as installed and logged in to your Claude subscription, as a process that stays open and reads one message per line, `--input-format stream-json`, with no tool, no MCP server, no hook, no slash command, no saved session and no thinking, in an empty folder, with only `HOME`, `PATH`, the user, the locale, `XDG_CONFIG_HOME`, `XDG_RUNTIME_DIR` and `CLAUDE_CONFIG_DIR` of its environment. A session that would be paid by an API key rather than the subscription, as its first message tells, is refused. The bridge reads no key nor token, and gives none. A spare session is always started and warmed by a first message, the language's `warm_up`; each session writes `acknowledgement.claude_code.turns` acknowledgements, 5 by default, and is then replaced by the spare.

As soon as a piece of what you said is transcribed, its words are sent to the model, with the instructions of the language's `[phrasing]` table; its sentence is checked, then voiced. When your words are ready to reach Claude, they wait at most `acknowledgement.wait` seconds for that sentence; the router's sentence plays instead when it comes later, when no session is warm, when Claude Code fails, or when the sentence breaks a rule: empty, markup the voice cannot say or a second line, the sentence played just before, or a pattern of the language's `forbidden` list, such as a commitment with « on », a stop or a goodbye announced, or a word about the model itself; its length is never refused, and the prompt only asks for a short one. The routes of `routed`, stop and end by default, always keep the router's sentence. The router still decides alone whether your words ask to stop, whether they bring hold music and whether a short word approves, and only French has a `[phrasing]` table: in another language the router says every acknowledgement. Each acknowledgement is reported as a `aican.acknowledgement.chosen` [event](#events), with its source and delays.

The section reloads while the bridge runs: changing it starts new sessions, and the router answers until they are warm; going back to `router` ends them.

### Reload the settings

Most settings change while the bridge runs, without restarting it or the Claude Code session ([ADR-057](docs/decisions/ADR-057-the-bridge-reloads-its-free-settings-on-sighup.md), [ADR-059](docs/decisions/ADR-059-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)). Edit `config.toml`, then:

```bash
uv run aican-reload
```

It sends `SIGHUP`, the standard signal for a reload, to the bridge named by its PID file, `$XDG_RUNTIME_DIR/aican/bridge.pid`, which the bridge writes at start and removes when it ends; `kill -HUP` on that process does the same, but not `pkill -HUP`, which also reaches `uv`. Saving the file does nothing by itself: a file is read only when you ask, never half written. The bridge reads it again in the background and validates it whole; a file that cannot be read, is not TOML or holds an invalid value keeps the running settings, and the log says why. Otherwise these apply from the next frame, utterance or wait, while the conversation goes on:

- the thresholds and durations of `[voice_activity]`, `voice_activity.silero.voice_probability` included;
- `end_of_turn.silence` and `end_of_turn.settle`, and with Smart Turn its `short_pause`, `unfinished_silence` and `turn_threshold`;
- `echo_filter.window`, `fewest_words` and `likeness`;
- `input_processing.reference_delay` and `jitter`, `input_processing.livekit.stream_delay`, and `every`, `window`, `longest`, `strength` and `agreement` of `[input_processing.follow]`, which keep the delay followed;
- `lowered`, `drop`, `fade`, `quiet` and `rise` of `[ducking]`, and `tool_sound.held`;
- `hold_music.delay`, `assistant.claude_code.unanswered_after` and `understanding.threshold`.

A wait already under way, such as the settle after your words, keeps the length it started with. These are rebuilt, and taken between turns, once nothing is said, heard or held:

- the voice: `speech_synthesis.gain`, `speech_synthesis.openai.model`, `voice`, `first_audio_timeout` and `health`, `post_processing.speed`, and `cache_directory`. A new voice is first asked for one sentence: when the speech server refuses it, as Voxtral does for a model it does not serve, the running voice stays and the log gives the server's answer. Otherwise every acknowledgement and announcement is voiced again in the background, from the cache when it already holds them; the old voice says the replies and the old clips play until the whole set is ready, and only then is the cache pruned of the old voice's clips, so switching back voices them again. A change of `first_audio_timeout` or `health` alone voices nothing again;
- the hold music: `hold_music.volume`, `fade_in`, `fade_out` and `source`; a new source is read as it plays, as at start, so one that cannot be read gives silence, and a volume or fade changed on the same source keeps its place in it;
- `clips.volume`;
- the echo filter with its `adapter`, at once: going from `none` to `rapidfuzz`, the sentences said before are not known, so the first echo may get through;
- `[logging]` and `log_retention`, at once: a section `dictConfig` refuses keeps the running logging, and the log says why;
- `telemetry.opentelemetry.directory` and `retention`, at once, when the telemetry is written to files; the new files also carry the voice, speed, silence and settle now running;
- `hang_after`, at once;
- `[acknowledgement]`, at once: the router answers until the new Claude Code sessions are warm.

Every other setting that changed is named in the log as needing a restart, and keeps its running value until then: `language`, which Claude Code receives once in the channel's instructions; the speech server's `url`, `timeout` and `connect_timeout`; `clips.source`, listed to Claude once in the `play` tool's description; `log_file`, given to the hooks in Claude Code's settings; a `first_audio_timeout` above the running `timeout`; the models of Whisper, Silero, Smart Turn and the understanding; Mumble and PipeWire. So does a whole section whose `adapter` changed, except `settle`, `tool_sound.held` and `reference_delay` and `jitter` of `[input_processing]`, which every adapter of their section shares, and `[echo_filter]`. A key set by a `AICAN_*` variable wins over the file at every reload, and the log names the variable when the file changes it. The rehearsal does not reload: started from a terminal, it ends with it on `SIGHUP`.

### Authorize your tools

Each tool of `[[tools]]` is accepted or refused once, in the terminal, before the voice session opens, never by voice ([ADR-049](docs/decisions/ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md)). The launcher's first step is `aican-authorize`, which asks about every declared tool neither accepted nor refused, one question each, answered `y` or `n`:

```bash
uv run aican-authorize
uv run aican-authorize --alias chrono
```

- Accepting a tool lets Claude and the bridge run it, and draws up its command sheet by running its description protocol; a tool declared only by its D-Bus name is never run nor started, its sheet comes from the descriptions it links, or else from its D-Bus introspection. Refusing it, or leaving it unanswered, runs nothing and draws up no sheet. A choice is kept and not asked about again.
- With `--alias`, the named tools are asked about again whatever was chosen: that is how a refusal is undone, or an acceptance withdrawn.
- At each start, a tool removed from `[[tools]]` loses its sheet and its access. An accepted tool declared another way is asked about again.
- When the file of an accepted tool's program changes, its sheet is drawn up again and compared with the commands accepted: the same commands, or fewer, ask nothing; a new command, or one whose parameters changed, is asked about, and refusing it refuses the tool. Drawing up the new sheet runs the new version under the earlier acceptance. The linked descriptions of a tool and its desktop entry are read at each start and count as its program: a change in them is compared the same way. A link that cannot be read, such as during a network failure, keeps the accepted sheet, and the start says why; pin a commit in the link to freeze a description. A console script whose package was upgraded, or a server started through `uvx`, `npx` or an interpreter, keeps the same file: run `aican-sheets` after upgrading it.
- The choices are kept in `authorizations.state.json`, next to the sheets: for each tool, accepted or refused, the declaration, the fingerprint of its program and the commands accepted with their parameters, tools with no sheet included.
- In a voice session, an accepted tool's MCP server is added to the session as `tool-<alias>`, letters and digits between dashes, and allowed whole, so Claude uses it with no prompt and the tool hook lets the main agent call it directly, even after a stop ([ADR-063](docs/decisions/ADR-063-a-stop-spares-the-tools-of-the-users-applications.md)); an accepted tool with a `dbus` name and no `mcp` server gets the bridge's own service under that name, `aican-serve-tool --alias <alias>`, which serves its accepted commands ([below](#an-application-on-d-bus)); an accepted `command` made of letters, digits and `._+/-` is allowed to Claude's agents through `Bash`. Nothing is written to your own Claude Code settings: `aican-claude-settings` generates them for the session.

### Command sheets

A command sheet lists what the bridge may later run on one of your tools by itself, without a turn of Claude's (#130). It is drawn up when the tool is accepted. `aican-sheets` draws up again the sheet of every accepted tool, or only of those named with `--alias`, says for each where its sheet went and which sources it tried, and asks in the terminal about any new or changed command; a tool that is not accepted is never run:

```bash
uv run aican-sheets
uv run aican-sheets --alias VLC --alias chrono
```

No language model takes part: each source reads a description the tool itself publishes in a standard format ([ADR-047](docs/decisions/ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md)).

| Source | Reads | Runs the tool only when |
|---|---|---|
| `mcp` | the `tools/list` of the tool's MCP server, with its tools' annotations | its `mcp` server is declared |
| `dbus` | the D-Bus introspection files the tool links in `dbus_description`, read at `dbus_path`, with their `tp:docstring` as descriptions, and the launch of its desktop entry; without links, the introspection of every object of the running application on the session bus | never: nothing is started nor asked to find out what an application offers; without links, the application must already be running |
| `cobra` | `<program> __complete`, the completion protocol of Go programs built with [cobra](https://cobra.dev) | the program is an ELF binary that holds cobra and its completion command |
| `argcomplete` | the completion of Python programs built with [argcomplete](https://github.com/kislyuk/argcomplete) | the script, or the module a console script runs, carries the `PYTHON_ARGCOMPLETE_OK` mark in its first 1024 bytes, as argcomplete itself requires |

A program is run without a shell, with a fixed argument list, from an empty temporary directory, its input closed, with only `PATH`, `HOME` and a neutral locale in its environment; it is killed with its children past its timeout, and an answer over 1 MiB is refused. Any other program is never run, not even with `--help`.

A sheet is an MCP tool listing, the result of `tools/list`, so any MCP library reads it: each command has a `name`, a `title`, an `inputSchema` and, when the source tells, `annotations` such as `readOnlyHint`. Its `_meta` says how the command is run, under `aican/action`, and the sheet's own `_meta` gives the alias, the source and every source tried with its outcome. A tool no source describes gets no sheet, and loses the one it had: it has no direct orders, though Claude may still use it.

### An application on D-Bus

An application that publishes its actions on the session bus, such as a media player through [MPRIS](https://specifications.freedesktop.org/mpris-spec/latest/), is declared with the introspection files of the interfaces it implements, the object they live at and its desktop entry or the command that launches it, and is never started nor asked anything to draw up its sheet ([ADR-051](docs/decisions/ADR-051-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md)):

```toml
[[tools]]
alias = "vlc"
desktop = "vlc"
dbus = "org.mpris.MediaPlayer2.vlc"
dbus_path = "/org/mpris/MediaPlayer2"
dbus_description = [
  "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.xml",
  "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.Player.xml",
]
```

- `dbus_description` takes https links or local paths, at most 1 MiB each; a link whose final address after redirections is not https is refused. An introspection file names interfaces, not the object that carries them, so `dbus_path` gives it; MPRIS puts it at `/org/mpris/MediaPlayer2`.
- `desktop` names the file `<desktop>.desktop` in the `applications` folder of `$XDG_DATA_HOME`, then of each `$XDG_DATA_DIRS`. Its `Exec` key tells whether the launch takes addresses (`%u`, `%U`) or files (`%f`, `%F`), one or several, or nothing; an entry whose `TryExec` program is not installed, hidden, or not an application gives no launch, and the start says so.
- `launch`, instead of `desktop`, declares the program and arguments that launch the application, such as `launch = ["cvlc", "--control", "dbus"]` for VLC without its window and with its MPRIS interface ([ADR-061](docs/decisions/ADR-061-a-tool-may-declare-the-command-that-launches-it-and-every-launch-is-told-the-bridges-output.md)). The question in the terminal shows it, a change to it asks again, and its program's file counts in the fingerprint as a `command` does. Its launch takes any number of absolute paths or addresses, put after its arguments; a program that is not installed gives no launch, and the start says so. Declaring both `desktop` and `launch` is refused.
- The sheet holds a command for each method, a `Get` for each readable property and a `Set` for each writable one, and `launch`. It never changes while the bridge runs.
- In a voice session, `aican-serve-tool --alias <alias>` serves over MCP on stdio the accepted commands of that sheet, and only those whose name and parameters `authorizations.state.json` attests; a tool refused, never chosen or declared another way serves nothing. A method or property is called on the session bus through a [dbus-fast](https://github.com/Bluetooth-Devices/dbus-fast) proxy built from the sheet, never by introspecting the application and never starting it through D-Bus activation, with each JSON value checked against its D-Bus type first. `launch` runs `gio launch <entry> <targets>`, or, for a declared `launch`, `setsid --fork` from util-linux with the command followed by the targets, so that the program runs in a session of its own and outlives the service; both run without a shell and with their output kept off the MCP stream, each target an absolute path or an absolute URI with its scheme, never one starting with a dash; anything else is refused before anything runs. The call returns once the program is started, without waiting for it to end; a declared program not found on the `PATH` is refused first. Either way, the launch is given `PULSE_SINK`, the variable PulseAudio clients and PipeWire's PulseAudio server read for the output to play to, set to `tool_sound.pipewire.sink`, or to `tool_sound.pipewire.target` when it is set, so that the application's sound reaches the call; with `tool_sound.adapter = "none"` it is not set. An application started through D-Bus activation, or one already running that `gio launch` only asks to open the targets, keeps its own output. A tool runs once, under its declared `dbus` name ([ADR-068](docs/decisions/ADR-068-a-tool-runs-once-and-a-launch-opens-its-targets-in-the-running-instance.md)): before either launch, the service asks the bus whether that name has an owner. If it has, nothing starts: the targets are opened in the running tool through MPRIS's `OpenUri` for one target, or `org.freedesktop.Application.Open`, when the accepted sheet holds it; without such a command, or without targets, `launch` answers that the tool already runs. After a start, `launch` answers `done` only once the name is taken, within `command_sheets.dbus.timeout`, and fails otherwise. Any `<name>.instance…` found on the bus is named in the answer, as running without the bridge driving it.

### Direct orders

An order to one of your running tools, such as « pause VLC », runs on the session bus without a turn of Claude's ([ADR-066](docs/decisions/ADR-066-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md)). The bridge recognises:

- the alias then the title of an accepted D-Bus method that takes no argument, such as « VLC stop » or « VLC play pause », in any case and punctuation;
- the sentences of [Home Assistant's intents](https://github.com/OHF-Voice/intents) that name a tool, matched with [hassil](https://github.com/OHF-Voice/hassil), for the intents of the standard tables: pause, resume, next, previous and volume on an MPRIS player;
- the language pack's `[orders]` sentences, `stop` for the MPRIS `Stop` and `quit` for its `Quit`, which win over Home Assistant's.

Only accepted commands of accepted tools run, as with `aican-serve-tool`. Once you stay silent, the bridge runs the order and says nothing. An order it cannot run, because the tool has no such accepted command or is not running, or because the call fails, reaches Claude as your words, with the reason in the `order_failed` attribute of the channel message, so that Claude does it another way. Naming the tool wins over the stop route: « stop VLC » stops the player and leaves Claude's voice alone.

An order said without a name, such as « pause », « mets la musique en pause », « suivant » or « règle le volume à 30 % », is recognised from Home Assistant's sentences without a name, and only for an order that can be undone: stop and quit always need the name ([ADR-067](docs/decisions/ADR-067-an-order-without-a-name-reaches-the-tools-that-play-as-the-bridge-watches-them-on-the-session-bus.md)). The bridge watches, on the session bus, which accepted tools are running, under their own name or under an instance name below it such as `org.mpris.MediaPlayer2.vlc.instance4242`, and which of them play, from the MPRIS `PlaybackStatus`:

- « pause » pauses every tool that plays;
- « resume » plays again only the tools the bridge paused and that are still paused;
- next, previous and the volume go to the tool that started playing last; when none plays, or when several played before the bridge started watching and none since, the order reaches Claude with the reason in `order_failed`, and the bridge says nothing itself.

Words the stop route also takes stay a stop, even when Home Assistant reads them as a pause, as it does with « stop » alone in English, German or Dutch: they cut Claude's voice and reach Claude.

### Local control

Any program of yours drives the running bridge through D-Bus on your session bus ([ADR-058](docs/decisions/ADR-058-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md)): the bridge owns the name `io.github.tin_can_agents.Aican` and answers at `/io/github/tin_can_agents/Aican`, interface `io.github.tin_can_agents.Aican`, described in [`interfaces/io.github.tin_can_agents.Aican.xml`](interfaces/io.github.tin_can_agents.Aican.xml). Any D-Bus tool calls it, such as `busctl` from systemd or `gdbus` from GLib:

```bash
busctl --user call io.github.tin_can_agents.Aican /io/github/tin_can_agents/Aican \
  io.github.tin_can_agents.Aican Cut
busctl --user call io.github.tin_can_agents.Aican /io/github/tin_can_agents/Aican \
  io.github.tin_can_agents.Aican Announce ss "Le thé est prêt." timer
systemd-run --user --on-active=10min busctl --user call io.github.tin_can_agents.Aican \
  /io/github/tin_can_agents/Aican io.github.tin_can_agents.Aican Announce ss "Dix minutes." timer
```

| Method | Does | Fails with |
|---|---|---|
| `Cut()` | stops Claude's voice, what it still had to say, the synthesis under way, the clips and the hold music; refuses Claude's tools but `reply`, `TaskStop`, `ToolSearch`, `SubagentHandback` and those of your accepted applications until your next words; tells Claude what was cut. The notifications still waiting and the sound of your tools are kept | — |
| `Announce(s sentence, s kind)` | has the bridge say the sentence at the first pause, without cutting anything, and tells Claude the kind once it is said or never was | `.Error.UnknownKind`, a kind `local_control.notifications` does not name; `.Error.NothingToSay`, a sentence of spaces only; `.Error.TooLong`, over 300 characters once its spaces are joined |

| Priority | Sounds | When something higher sounds |
|---|---|---|
| High | your voice, Claude's voice | your voice cuts Claude's, as before |
| Medium | the notifications | wait for the first pause; never said past the delay of their kind |
| Low | a clip Claude plays, then the sound of your tools, then the hold music | each goes down under every sound above it, and back up, by the rule of `[ducking]`; a clip pauses under your voice and only a stop stops it |

- `local_control.notifications` names the kinds a program may ask for and the seconds each may wait for a pause: a `timer` a minute and a `task` ten by default. The program chooses neither the priority nor the delay.
- Only your own session reaches your session bus, so no other user's program reaches the bridge. Every call is logged with its caller.
- A second bridge finds the name taken and runs without local control; `local_control.adapter = "none"` leaves the session bus alone.
- The interface file can be linked as a tool's `dbus_description`, so that Claude, too, may cut the bridge or have it say something, once you accept it:

```toml
[[tools]]
alias = "bridge"
dbus = "io.github.tin_can_agents.Aican"
dbus_path = "/io/github/tin_can_agents/Aican"
dbus_description = ["https://raw.githubusercontent.com/tin-can-agents/aican/<commit>/interfaces/io.github.tin_can_agents.Aican.xml"]
```

### Migrate from the settings by tool

An older `config.toml` has sections named after tools, such as `[mumble]`, and after functions, such as `[hearing]`. Each step now has its own section ([ADR-035](docs/decisions/ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)), and an older file stops the bridge at start on its first unknown key. Move each old section as follows; the keys keep their names unless said otherwise, and the keys not listed stay where they are: `language`, `log_file`, `log_retention`, `logging`, `hang_after` and `cache_directory`.

- `[mumble]` becomes `[transport.mumble]`.
- `[whisper]` becomes `[speech_recognition.faster_whisper]`.
- `[hearing]` splits in two:
  - `volume_threshold`, `longest`, `shortest_voice`, `preroll`, `barge_in` and `barge_window` go to `[voice_activity]`, and `voice_probability` to `[voice_activity.silero]`;
  - `silence` and `settle` go to `[end_of_turn]`;
  - `smart_turn = true` becomes `adapter = "smart_turn"` in `[end_of_turn]`, and `smart_turn = false` is removed;
  - `short_pause`, `unfinished_silence` and `turn_threshold` go to `[end_of_turn.smart_turn]` with Smart Turn chosen, and are removed otherwise, since that section is refused when Smart Turn is not the adapter.
- `voice_probability`, once in `[voice_activity]`, goes to `[voice_activity.silero]`: it is Silero's scale, which another detector would not share.
- `[speech]` splits in three: `gain` goes to `[speech_synthesis]`, `speed` to `[post_processing]`; `url`, `model`, `voice`, `timeout` and `health` go to `[speech_synthesis.openai]`. A `speed` left in `[speech_synthesis]` is refused with a message that says where it went.
- `[speech_synthesis.openai]` also takes two new keys, `connect_timeout` and `first_audio_timeout`, `5.0` and `10.0` by default, which may not exceed `timeout`: an older `timeout` below ten seconds now stops the start unless they are set no higher, and a `timeout` of zero, once accepted, is refused.
- `[understanding]` keeps `threshold`; `model` and `revision` go to `[understanding.onnx]`, and `stop_flag` to `[assistant.claude_code]`.
- `[claude]` becomes `[assistant.claude_code]`, which also takes the top-level `claude_pid`, `activity_socket` and `instructions_file`.
- `[hold_music]` keeps `delay`, `volume`, `fade_in` and `fade_out`; `file = "…"` becomes `adapter = "file"` in `[hold_music.source]` and `path = "…"` in `[hold_music.source.file]`.
- `[clips]` keeps `volume`; `directories` goes to `[clips.source.folder]`. The older `directory`, `largest` and `longest`, removed before ([ADR-040](docs/decisions/ADR-040-claude-plays-clips-streamed-from-a-list-of-directories.md)), are still refused with a message that says what replaced them.
- The top-level `telemetry_directory` and `telemetry_retention` become `directory` and `retention` in `[telemetry.opentelemetry]`.

The variables follow the same paths: `AICAN_MUMBLE__PASSWORD` becomes `AICAN_TRANSPORT__MUMBLE__PASSWORD`, and `AICAN_SPEECH__URL`, which the launcher also reads to find Voxtral, becomes `AICAN_SPEECH_SYNTHESIS__OPENAI__URL`. The launcher already passes the Claude Code process as `AICAN_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`. For example, with Smart Turn and hold music:

```toml
[hearing]
smart_turn = true
settle = 1.5
turn_threshold = 0.6

[hold_music]
file = "/home/user/Music/attente.ogg"
volume = 0.2
```

becomes:

```toml
[end_of_turn]
adapter = "smart_turn"
settle = 1.5

[end_of_turn.smart_turn]
turn_threshold = 0.6

[hold_music]
volume = 0.2

[hold_music.source]
adapter = "file"

[hold_music.source.file]
path = "/home/user/Music/attente.ogg"
```

### One tool per signal

Each signal goes to the tool you choose, several at once if you like, and nothing leaves the machine unless you set one:

| Signal | Tool | Where to set it |
|---|---|---|
| The log | Any handler of Python's `logging`: file, journald, syslog | `[logging]` in `config.toml`, [below](#send-the-log-elsewhere) |
| Traces, metrics and events, kept on the machine | OTLP JSON Lines files next to the log, read with `jq` or loaded by any tool that reads OTLP | Nothing: the default, [below](#read-the-traces-and-metrics); `OTEL_SDK_DISABLED=true` turns it off |
| Traces, metrics, events, and the log again | An OpenTelemetry collector, which can route each signal to its own backend | `OTEL_*` variables in the tools' environment file, [below](#export-traces-metrics-and-the-log) |
| Metrics, read by Prometheus itself | [Prometheus](https://prometheus.io/), which scrapes `http://localhost:9464/metrics` | `OTEL_METRICS_EXPORTER=prometheus` in the tools' environment file, [below](#export-traces-metrics-and-the-log) |
| Errors | Sentry, or GlitchTip and Bugsink, free and self-hosted, which take the same SDK | `SENTRY_*` variables in the tools' environment file, [below](#report-errors-to-sentry) |

The bridge's own settings stay in `config.toml`. The tools keep the environment variables their own documentation gives, which their SDKs read: `scripts/claude-voice.sh` reads them from `~/.config/aican/environment`, one `KEY=value` per line, `#` for comments, and passes them to the bridge only, not to Claude Code. It installs and starts what they need: the `otel` extra and `opentelemetry-instrument` when an OTLP endpoint is set or an `OTEL_*_EXPORTER` other than `none` is chosen, the `sentry` extra when `SENTRY_DSN` is. Keep the file readable by you only, since a DSN is a secret:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
SENTRY_DSN=https://key@o0.ingest.sentry.io/0
SENTRY_ENVIRONMENT=home
```

### Send the log elsewhere

The `[logging]` section replaces the default log with any setup of Python's [`logging`](https://docs.python.org/3/library/logging.html): loggers pick what is logged and at which level, handlers where it goes, formatters what a line looks like. `version = 1` and `disable_existing_loggers = false` are set for you, so the bridge's loggers, created before the section applies, keep logging. A section `dictConfig` refuses stops the bridge at start with `invalid [logging] section:` and the reason; at a [reload](#reload-the-settings), it keeps the running logging and logs the same reason.

To the systemd journal, through the `/dev/log` socket it listens on, with `httpx` quieted, then read it with `journalctl -t aican -f`:

```toml
[logging.formatters.journal]
format = "%(levelname)s %(name)s %(message)s"

[logging.handlers.journal]
class = "logging.handlers.SysLogHandler"
address = "/dev/log"
formatter = "journal"
"." = { ident = "aican: " }

[logging.loggers.httpx]
level = "WARNING"

[logging.root]
level = "INFO"
handlers = ["journal"]
```

To a syslog server on the network, a handler with `address = ["logs.example.org", 514]` sends over UDP; add `socktype = "ext://socket.SOCK_STREAM"` for TCP, which connects at start, so an unreachable server stops the bridge. To keep the file as well, add a handler of class `aican.libraries.rotation.daily.DailyFile`, the default's, with its `filename` and the number of days `kept`, and list both handlers in `root`.

To an OpenTelemetry collector, see below: the log joins the traces and metrics there, and the section's handlers keep writing it.

### Read the traces and metrics

By default, without a container or a collector to run, the bridge writes its traces, metrics and events to `~/.local/state/aican/telemetry/`, next to the log ([ADR-020](docs/decisions/ADR-020-traces-and-metrics-kept-in-local-files-by-default.md), [ADR-024](docs/decisions/ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)):

- `traces.jsonl`, one trace per turn, as described [below](#export-traces-metrics-and-the-log), written in batches every few seconds and when the bridge stops;
- `metrics.jsonl`, the bridge's metrics, cumulative since the start, written every minute and when the bridge stops; `OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, changes the pace;
- `logs.jsonl`, the [events](#events) of each utterance forwarded to Claude and each acknowledgement played, as OpenTelemetry log records, written in batches every few seconds and when the bridge stops.

Every line names the run's settings that shape a turn as resource attributes: `aican.language`, `aican.hearing.silence`, `aican.hearing.settle`, `aican.hearing.smart_turn`, `aican.hearing.turn_threshold`, `aican.whisper.model`, `aican.speech.model`, `aican.speech.voice`, `aican.speech.speed`, `aican.speech.pace`, the method that paces the speech, `atempo`, and `aican.claude.model` and `aican.claude.subagent_model`, `default` when unset, so that runs with different settings can be told apart; after a reload that changes one of them, or the files' directory or retention, the lines that follow carry the values now running, and the metrics count again from zero. Exported over OTLP, the resource comes from `opentelemetry-instrument` instead, and `OTEL_RESOURCE_ATTRIBUTES` sets it.

Each line is one export request in the [OTLP JSON encoding](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding), the format of OpenTelemetry's [file exporter](https://opentelemetry.io/docs/specs/otel/protocol/file-exporter/), written by the official [`opentelemetry-exporter-otlp-json-file`](https://pypi.org/project/opentelemetry-exporter-otlp-json-file/). Each file is rotated at midnight, like the log, into a compressed copy named after its day, such as `traces.jsonl.2026-11-14.gz`, and only `telemetry.opentelemetry.retention` days are kept ([Keep the files](#keep-the-files)). The OpenTelemetry Collector's [`otlpjsonfile` receiver](https://github.com/open-telemetry/opentelemetry-collector-contrib/tree/main/receiver/otlpjsonfilereceiver) can replay them into any backend later.

The count and the median of each step, in seconds, over every turn kept:

```bash
zcat -f ~/.local/state/aican/telemetry/traces.jsonl* | jq -s -r '[.[].resourceSpans[].scopeSpans[].spans[] | {name, s: (((.endTimeUnixNano | tonumber) - (.startTimeUnixNano | tonumber)) / 1e9)}] | group_by(.name)[] | (map(.s) | sort) as $d | "\(.[0].name)\t\($d | length)\t\($d[($d | length) / 2 | floor])"'
```

The median response latency, the wait you hear:

```bash
zcat -f ~/.local/state/aican/telemetry/traces.jsonl* | jq -s '[.[].resourceSpans[].scopeSpans[].spans[] | select(.name == "turn") | .attributes[] | select(.key == "response.latency") | .value.doubleValue] | sort | .[length / 2 | floor]'
```

What was said, what the bridge understood and how it acknowledged it, one line each, oldest first:

```bash
zcat -f $(ls -tr ~/.local/state/aican/telemetry/logs.jsonl*) | jq -r '.resourceLogs[].scopeLogs[].logRecords[] | select(.eventName == "aican.utterance.forwarded") | (.attributes | map({(.key): .value}) | add) as $a | [$a["aican.utterance.text"].stringValue, ($a["aican.route.name"].stringValue // $a["aican.route.fallback"].stringValue // "-"), ($a["aican.acknowledgement.sentence"].stringValue // "-")] | @tsv'
```

`OTEL_SDK_DISABLED=true`, the SDK's standard switch, in the [tools' environment file](#one-tool-per-signal) turns the files off; the bridge still creates them, empty.

#### Events

Each utterance forwarded to Claude, and each acknowledgement played, is one [OpenTelemetry log record](https://opentelemetry.io/docs/specs/otel/logs/data-model/) named by its `eventName`, at `INFO`, timed by its `timeUnixNano`. The bridge only reports them; reading them, to build a corpus of what was said or to tune the routes, is left to tools outside it.

- `aican.utterance.forwarded`, when the words reach Claude: `aican.utterance.text`, the transcription, pieces said with pauses joined; `aican.utterance.interrupted`, whether they cut Claude's voice; `aican.voice.end_time_unix_nano`, the end of the last voice; `aican.route.name`, the route taken, left out when none is; `aican.route.fallback`, when no route is taken, the pool the acknowledgement came from instead, `neutral` or `neutral_question`; `aican.route.ranking`, the three closest routes, closest first, each a `route` and its cosine `score`; `aican.acknowledgement.sentence`, the acknowledgement played after the words, left out when none is.
- `aican.acknowledgement.played`, when an acknowledgement is played: `aican.acknowledgement.sentence` and the `aican.utterance.text` it answers.
- `aican.acknowledgement.chosen`, with `acknowledgement.adapter = "claude_code"`, when the acknowledgement is chosen: the `aican.utterance.text`; `aican.acknowledgement.source`, `phrased` when the model wrote it or `routed` when the router gave it; `aican.acknowledgement.reason`, why the router gave it, such as `late`, `no phrase`, `markup`, `forbidden`, `unvoiced` or `kept by the router`; `aican.acknowledgement.sentence`, left out when none plays; and, in seconds, `aican.acknowledgement.wait.duration`, how long your words waited for it, `aican.acknowledgement.phrasing.duration`, how long the model took, and `aican.acknowledgement.voicing.duration`, how long its voice took, each left out when that step did not happen or had not ended.

These files hold what you said, word for word. They stay on the machine, in the XDG state directory, which backups usually leave out, unless you back it up yourself; `telemetry.opentelemetry.retention` bounds how long they are kept. With an OTLP endpoint set, the events go to the collector with the traces, and with them your words.

### Keep the files

The log and the files of `telemetry.opentelemetry.directory` are rotated each day at midnight, local time, by the standard library's [`TimedRotatingFileHandler`](https://docs.python.org/3/library/logging.handlers.html#timedrotatingfilehandler): the day's file is compressed with gzip into a copy named after its day, and a new file starts ([ADR-024](docs/decisions/ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)). A bridge stopped at midnight rotates at its first line of the next day it runs. `zcat -f` reads the compressed copies and the current file alike.

`log_retention` and `telemetry.opentelemetry.retention` set how many compressed days are kept, 30 by default, and `recording.retention` how many days of [recordings](#record-what-the-bridge-hears-and-plays), 7 by default: at each rotation, the oldest beyond that number are deleted. The count is of days the bridge ran, not of calendar days, so a bridge left unused for a week keeps its last 30 days of use. To keep everything, ask for it in words, since nothing then bounds the disk taken:

```toml
log_retention = "forever"

[telemetry.opentelemetry]
retention = "forever"
```

### Record what the bridge hears and plays

The bridge can keep the audio it hears from the speaker and the audio it sends, as WAV files, to listen again to a turn that went wrong or to measure how late its own voice comes back through the phone's microphone ([ADR-053](docs/decisions/ADR-053-the-audio-heard-and-played-is-kept-by-a-sink-the-settings-plug-in.md)). It is off by default, and then nothing is plugged in and nothing is written. Turn it on in its own section:

```toml
[recording]
adapter = "files"
retention = 7
silence = 1.5
longest = 300.0
patience = 0.5
jitter = 0.06

[recording.files]
directory = "~/.local/state/aican/recordings"
heard = true
played = true
```

`heard` keeps what the transport receives from the speaker, before voice detection, so the sounds it dismisses are there too; `played` keeps what the bridge sends, mixed: its voice, the acknowledgements, the clips, the hold music and the tools' sound. Each stream is cut into takes, a take ending after `silence` seconds without sound, 1.5 by default, checked every `patience` seconds, or once it lasts `longest` seconds, five minutes by default, and each take is one WAV file, 16-bit mono at 48 kHz, named after the moment it started, to the millisecond, and its stream, in a folder per day: `2026-11-30/221503.120-heard.wav`, `2026-11-30/221503.904-played.wav`. Both streams are timed on the bridge's clock, and a pause inside a take keeps its length in the file, while a sound late by no more than `jitter`, 60 ms by default, follows the previous one, so a take played and its echo heard can be laid side by side. The log tells each take kept, `kept 221503.120-heard.wav: 3.2 s, longest gap 40 ms`.

The folders are made readable by you only, since they hold your voice. After each take, the days beyond `retention` are deleted, counted as for the log; `"forever"` keeps everything, at about 350 MB an hour of each stream. The audio never goes to the telemetry nor to Sentry. Neither listening nor speaking knows of the recording: the entry point taps the frames the transport receives and the frames the player sends, and hands a copy to it.

### Cancel the echo

Without headphones, the phone's microphone picks up what the bridge plays, its voice, the hold music, the clips and the sound of your programs, and sends it back some time later; voice detection then takes it for your voice, and cuts the reply. The bridge can take that echo out of what it hears before voice detection, with WebRTC's echo canceller through [LiveKit's Python SDK](https://github.com/livekit/python-sdks), which the `livekit` extra installs ([ADR-064](docs/decisions/ADR-064-the-sound-heard-goes-through-an-input-processing-stage-and-cancelling-the-echo-is-its-first-adapter.md)). It is off by default:

```toml
[input_processing]
adapter = "livekit"
reference_delay = 0.5
jitter = 0.06

[input_processing.livekit]
stream_delay = 0.18

[input_processing.follow]
adapter = "pyroomacoustics"
every = 0.25
window = 1.0
longest = 2.0
strength = 0.15
agreement = 0.05
```

Each sound heard is handed, as its reference, what the bridge played `reference_delay` seconds before it, silence where it played nothing; both are laid on the bridge's clock as the [recording](#record-what-the-bridge-hears-and-plays) lays them, a sound late by no more than `jitter` following the previous one. WebRTC is told that the echo comes `stream_delay` seconds after that reference, at most 0.5 s, the most it takes, and finds the rest itself: `reference_delay` and `stream_delay` together are the whole delay of the echo, a median of about 0.68 s in the takes of 2026-11-30, not yet measured on a mobile network. All three apply at a [reload](#reload-the-settings).

That delay changes: each time the phone starts playing again after a silence, and slowly while it plays, as the phone's clock drifts from the bridge's; it ranged from 0.55 to 1.25 s on 2026-11-30, and WebRTC loses the echo some 0.2 s away from the delay it is told. So the bridge follows it: every `every` seconds, in a worker thread, it correlates the last `window` seconds heard, before any processing, with what it played over them and up to `longest` seconds before, with the GCC-PHAT of [pyroomacoustics](https://github.com/LCAV/pyroomacoustics). An estimate whose peak reaches `strength` is trusted; once two in a row agree within `agreement` and differ from the delay followed by more, the reference moves to the new delay less `stream_delay`, and the log says `the echo now comes … ms after it was played`. The following starts from `reference_delay` and `stream_delay` added; `adapter = "none"` keeps that delay fixed. To measure the delay on another network, turn the recording on: it keeps the sound as it was heard, before the echo is taken out, and a take heard while the bridge spoke, set beside the take played, shows how late the echo comes. Without the `livekit` extra, the log says `the livekit extra is not installed` at start and nothing is processed; without pyroomacoustics, it says `it is not installed: the echo's delay stays fixed`. The echo filter on the words, `[echo_filter]`, still drops what gets through.

### Export traces, metrics and the log

Nothing leaves the machine by default. With the `otel` extra installed and an OTLP endpoint set, the bridge exports instead of writing the files, to the collector of your choice:

- **one trace per turn**: a `turn` span from the end of your voice until your next words reach Claude, with a span for each step: `end of turn`, from the end of your voice until the bridge judges your sentence finished, then `transcription` by Whisper, for each piece of what you said, `settle` before your words are pushed, `claude` until its first reply, for each sentence its `first audio`, until the first piece of its voice, then its `synthesis` or `failed synthesis`, until the whole voice arrived or failed, both with the sentence's `rank` in the turn, from 0 for the first, and its length in `characters`, the synthesis with its `audio.duration` in seconds once some voice arrived, and each `playback`, from the first piece of a sentence to the end of its voice, cut where you interrupted; the turn tells whether it was `interrupted` and, once Claude's voice played, its `response.latency`, in seconds from the end of your last voice to the first sound of the reply, acknowledgements aside;
- **metrics**: `aican.turn.duration` and `aican.step.duration` by step, in seconds; `aican.response.latency`, the same response latency as the turns'; `aican.events`, the interruptions and the sounds dismissed as too short; `aican.audio.stall.duration`, the gaps in your audio reaching the bridge;
- **the process and the machine**: memory, CPU, threads, open files, garbage collection, and the machine's CPU, memory, disks and network, from OpenTelemetry's [system metrics instrumentation](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/system_metrics/system_metrics.html);
- **the [events](#events)** of each utterance forwarded and each acknowledgement played, as OTLP logs, so `OTEL_LOGS_EXPORTER=none` drops them too;
- **the log**, alongside the handlers of `[logging]` or the default log, which keep writing.

The bridge exports only when `OTEL_EXPORTER_OTLP_ENDPOINT`, or `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` or `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, is set, or when `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER` or `OTEL_LOGS_EXPORTER` names an exporter other than `none` ([ADR-013](docs/decisions/ADR-013-telemetry-behind-a-port-and-the-otel-extra.md)); it then writes no file. The SDK, the exporters and the log handler come from [zero-code instrumentation](https://opentelemetry.io/docs/zero-code/python/): with an endpoint in the [tools' environment file](#one-tool-per-signal), `scripts/claude-voice.sh` starts the bridge under `opentelemetry-instrument`, with `OTEL_SERVICE_NAME=aican` unless the file sets another.

For Prometheus to scrape the metrics without a collector, choose its exporter and turn off the signals with nowhere to go, since `opentelemetry-instrument` otherwise sends them over OTLP to `localhost:4317`; `OTEL_EXPORTER_PROMETHEUS_HOST` and `OTEL_EXPORTER_PROMETHEUS_PORT` move the endpoint:

```bash
OTEL_METRICS_EXPORTER=prometheus
OTEL_TRACES_EXPORTER=none
OTEL_LOGS_EXPORTER=none
```

### Report errors to Sentry

An error nobody expected stops the bridge, and is first written to the log with its traceback, as `stopped on an unexpected error`, so it reaches every handler of `[logging]`. With the `sentry` extra installed and `SENTRY_DSN` set, the [Sentry SDK](https://docs.sentry.io/platforms/python/) also sends every line logged at `ERROR` or above, with its traceback, as a Sentry event; `SENTRY_ENVIRONMENT` and `SENTRY_RELEASE` are read as usual.

A crash outside Python, in Whisper's CTranslate2, ONNX Runtime or the CUDA driver, raises no exception: [`faulthandler`](https://docs.python.org/3/library/faulthandler.html) writes the stack of every thread to `aican.crash`, next to the log, and the next start logs it at `ERROR` as `the previous run crashed outside Python`, so it reaches the log's handlers and Sentry too; the rehearsal has its own `.crash` file.

A bridge frozen without crashing is caught too: a task re-arms `faulthandler.dump_traceback_later` several times per `hang_after`, so a loop that stops turning for longer gets the stack of every thread written to the `.crash` file without being stopped, and logged at `WARNING` as `the bridge was blocked for over … s` once it resumes.

Nothing said reaches Sentry: the bridge turns off breadcrumbs, which would carry the lines logged before the error, transcripts and replies included, and the local variables of the traceback's frames.

### Add a language

The bridge speaks Arabic, Dutch, English, French, German, Hindi, Italian, Portuguese and Spanish, the nine languages Voxtral has voices for. Each one is two files in [`languages/`](src/aican/configuration/languages), named after its ISO 639-1 code:

- `<code>.toml`: the ISO 639-1 code given to the speech recognizer, the default voice, the tool descriptions, the Whisper hallucinations to drop, the words of approval that do not cut the bridge, and the fourteen routes with their examples, acknowledgements and the thresholds of the stop, presence and end routes; the presence route, marked `greets`, also gives the greeting, one of its sentences drawn at each start; the presence, thanks and compliment routes, marked `answers`, bring no hold music, since their acknowledgement fully answers them. A test asks for at least 15 examples per route, and for the same routes, in the same order, as French.
- `<code>.md`: the instructions Claude is given, when the user has no `assistant.claude_code.instructions_file`.

To add one:

1. Add its code to `Language` in [`settings.py`](src/aican/configuration/settings.py) and to `LANGUAGES` in `tests/configuration/test_language.py`.
2. Copy `en.toml` and `en.md` to `<code>.toml` and `<code>.md` and translate them; write the acknowledgements as a speaker of the language would say them, following the principles of [ADR-025](docs/decisions/ADR-025-the-acknowledgements-follow-a-reviewed-set-of-principles.md), rather than word for word.
3. Add `tests/configuration/test_language_<code>.py`, after the other ones, with real sentences of that language for the routes and for words about stopping that must not stop.
4. Add `<code>.toml`, `<code>.md` and `*_<code>.py` to `[tool.typos.type.localized]` in `pyproject.toml`, so typos checks their names but not their content.
5. Try it with someone who speaks it, read the `understood '…' as <route> (<score>)` lines, and adjust the examples and the route thresholds.

Sentences are cut on Western punctuation, the Arabic question mark, the Devanagari full stop and the CJK marks, so Chinese and Japanese replies are already voiced one sentence at a time. A language Voxtral does not voice needs another speech server with the OpenAI speech API, such as [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI): point `speech_synthesis.openai.url`, `speech_synthesis.openai.model` and `speech_synthesis.openai.voice` at it, and set `speech_synthesis.openai.health` to its health route, or leave it empty if it has none.

### The server certificate

The bridge trusts one certificate only: the server's, pinned like a known SSH host. It refuses anything older than TLS 1.2, and skips the host name check that a self-signed Murmur certificate cannot pass. Export the certificate once, and again whenever the server generates a new one:

```bash
openssl s_client -connect voice.example.org:64738 </dev/null 2>/dev/null \
  | openssl x509 -outform PEM > ~/.config/aican/server.pem
```

### The speaker's certificate

A Mumble user name proves nothing: anyone with the server password can take it. The bridge only listens to the client certificate your Mumble app holds. To find its hash, start the bridge with any value, connect from your phone and say something: the bridge ignores you and logs the hash to copy into `transport.mumble.speaker_certificate_hash`.

```
ignored a transmission from 'you', certificate hash 6f0b58787b96ff978ba512c74a1c3ca4aabab441
```

## Run

From the folder you want Claude Code to work in:

```bash
~/path/to/aican/scripts/claude-voice.sh
```

The launcher first asks in the terminal about each declared tool neither accepted nor refused, as [Authorize your tools](#authorize-your-tools) says. It then starts Voxtral in the background when its health does not answer, which takes about two minutes, longer the first time while the model downloads, and starts Claude Code at once, so that the confirmation below comes within seconds ([ADR-074](docs/decisions/ADR-074-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)). Until Voxtral answers, the bridge takes nothing it hears: it plays the notice that the voice is starting, « Lancement du synthétiseur vocal en cours. », recorded at an earlier start, then the music of `hold_music.startup_source` if set; once Voxtral answers, it says « Prêt à démarrer. » and greets you. A first start, or a new voice, has no recording yet: only the startup music plays. A Voxtral at the address of another machine is neither started nor stopped. The launcher starts Claude Code with the `voice` channel, the MCP servers of the accepted tools and the hooks, which `aican-claude-settings` registers with the socket, stop flag, language and log file read from the config at launch, along with the models of `assistant.claude_code.model` and `assistant.claude_code.subagent_model` when they are set, and the allow rules of the accepted tools: the hooks never read the config themselves, so that editing it under a running session cannot break them, and a change of these settings reaches them at the next launch. Arguments go to Claude Code, so `--resume <session>` works.

1. **Accept the warning.** Claude Code shows a full-screen warning about development channels at every start: choose *I am using this for local development*. Below the banner, `Channels (experimental) messages from server:voice` confirms the channel is registered.
2. **Connect from the phone.** Once Whisper is loaded, the bridge's user appears in the channel; once Voxtral answers, you hear « Prêt à démarrer. » if it was loading, then the greeting, one of the presence acknowledgements such as « Je suis là. ». What you say before is dropped: say it again after the greeting.
3. **Optionally, turn on Remote Control** with `/remote-control`. The voice does not need it, but it lets you see the session and answer permission prompts from the Claude app; without it, Claude waits silently when it needs a permission.

While it runs:

- Wear headphones: otherwise the microphone hears Claude, and its voice cuts itself off each time it comes back. The bridge drops these words rather than sending them to Claude, but the reply still stops and then resumes its sentence from the start.
- Keep the machine awake; a laptop closing its lid goes to sleep.
- Run one voice session at a time: two bridges with the same name on the server push each other off.

To stop, leave Claude Code with `/exit`, or say goodbye. The launcher runs Claude Code as a child and stops Voxtral when it exits, whoever started it, so that the GPU is free again; the next session loads it again ([ADR-074](docs/decisions/ADR-074-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)).

`scripts/voxtral.sh` takes `start`, `stop`, `status` and `logs`; it runs Voxtral with [vLLM](https://docs.vllm.ai) as a systemd user unit, which is active only once Voxtral's health answers, so `start` returns when the voice is ready, or fails after ten minutes, and `start --no-block`, which the launcher uses, returns at once.

## Diagnose

The log tells every step of a turn, timestamped to the millisecond: what was heard with Whisper's scores per segment, each end-of-turn decision of Smart Turn with its probability and the time it saved, what was forwarded to Claude, which acknowledgement was played, when its reply arrived, how long each sentence took to its first audio and to its whole voice, when playback started, which synthesis an interruption cancelled, how fast an interruption stopped it, every stall of more than 100 ms in the audio reaching the bridge with how much audio arrived in the 200 ms after it, about 1x real time after a pause of the client and well above after a network stall, and every user joining, leaving or changing channel on the Mumble server with their session, the speaker marked as such: a disconnection and a reconnection of the speaker leave two lines, the second with a new session. A connection of the bridge that drops logs `disconnected from the transport` with its reason, and `reconnected to the transport` once it is back.

```bash
tail -f ~/.local/state/aican/log/aican.log
```

`scripts/with-cuda.sh uv run aican-rehearsal` tests the voice path without Claude: it joins the server as `rehearsal` and repeats everything you say, through hearing, transcription, synthesis and interruptions, without a Claude Code session.

| Symptom | Where to look |
|---|---|
| No greeting | `scripts/voxtral.sh status`, then the log: `the speech server is loading` without `the speech server is ready` means Voxtral never answered; `scripts/voxtral.sh logs` tells whether the unit failed or its health did not answer within ten minutes |
| What you said at the start got no answer | `dropped while the voice is not ready` in the log: the bridge takes nothing until Voxtral answers |
| Silence instead of the notice that the voice is starting | `no recorded notice says that the voice is starting` in the log: a first start, or a new voice, has no recording of it yet; it is recorded once the voice is ready |
| The bridge says it has lost its voice | `the voice is lost` in the log: the speech server stopped answering during the session, often because Voxtral restarted. The sentences asked meanwhile are lost, and Claude's next replies are refused with `not said` until Voxtral's health answers again; `scripts/voxtral.sh status` tells whether it is coming back |
| The wrong acknowledgement, or a stop missed or wrongly taken | Lines `understood '…' as <route> (<score>)`: add the sentence to the right route's examples in the language's TOML file in [`languages/`](src/aican/configuration/languages), or adjust `understanding.threshold` and the thresholds of the stop, presence and end routes |
| Claude's tools are refused after a stop | `stop asked` and `stop lifted` in the log: any sentence that does not ask to stop lifts it |
| Claude says it cannot edit, write or run a command itself | Expected in a session started by `scripts/claude-voice.sh`: `aican-tool-hook` refuses the main agent its working tools, and Claude should hand the task to a background agent. To run it once by hand: `echo '{"tool_name": "Bash"}' \| uv run aican-tool-hook` prints the refusal, and the same input with an `"agent_id"` prints nothing |
| Claude does not know one of your tools, or asks for a permission to use it | The tool is not accepted, or was accepted as declared another way: its `decision` and `declaration` are in `authorizations.state.json`, next to the sheets. `uv run aican-authorize --alias <alias>` asks about it again; the next launch adds its server, `tool-<alias>`, which `/mcp` lists in the session. A tool with only a `command` has no MCP server, so Claude is not told about it |
| Claude cannot drive an application on D-Bus | `/mcp` in the session lists `tool-<alias>` with the commands accepted; none at all: the tool has no sheet, see the start's line for it, such as `dbus-description: unreadable: …`. A call answered `the application is not running: launch it first` needs `launch`, which a sheet has only when `desktop` names an entry that launches an application or `launch` names an installed program. `uv run aican-serve-tool --alias <alias>` starts the service by hand, reading MCP on its standard input |
| The start says that a tool's descriptions cannot be read | A link failed, often the network: the accepted sheet is kept as it was until the link reads again |
| Acknowledgements written by Claude seldom play | `aican.acknowledgement.chosen` events with `routed` and their `reason`: `late` calls for a longer `acknowledgement.wait`, `no phrase` with `no warm Claude Code session` in the log for a session not warm yet, and `phrase refused as …` lines name the rule a sentence broke |
| No acknowledgement after you speak | `acknowledgements ready` in the log: until Voxtral has voiced them, the bridge has none to play |
| `server:voice · no MCP server configured with that name` | The session was not started with `scripts/claude-voice.sh` |
| The bridge hears you but Claude never answers | `/mcp` in the session, then the log for `forwarded` lines |
| Nothing you say appears in the log | Look for `ignored a transmission`: the certificate hash differs from `transport.mumble.speaker_certificate_hash` |
| `certificate verify failed` | The server has a new certificate: export it again |
| A slow turn, without knowing which step took the time | The turn's trace in `traces.jsonl` shows each step, and the [median of each step](#read-the-traces-and-metrics) over all turns; with [telemetry exported](#export-traces-metrics-and-the-log), the same trace in your backend. The log's timing lines tell the same, one by one |
| Claude's voice or your audio stutters, with no stall in the log | Short freezes of the event loop: add `PYTHONASYNCIODEBUG=1` to `~/.config/aican/environment` for a session, and asyncio's [debug mode](https://docs.python.org/3/library/asyncio-dev.html#debug-mode) logs every step that held the loop more than 0.1 s, the length of five audio frames, as `Executing … took … seconds`; it slows everything a little, so remove it afterwards |
| The bridge went silent but still runs | `the bridge was blocked for over … s` in the log, with the stack of every thread at the moment it froze |
| The bridge stopped, and Claude Code lost the `voice` channel | `stopped on an unexpected error` in the log, with its traceback; with `SENTRY_DSN` set, the same error in Sentry. Nothing in the log: a crash outside Python, written to `aican.crash` and logged at the next start |
| The bridge says that Claude does not answer | The session waits on its screen, most often for the warning about development channels that every launch shows: answer it, or open the session with `/remote-control` from the Claude app. The words said meanwhile reach Claude once it is confirmed. No `Claude Code is busy` line at all after that: the hooks fail, see the board's row below |
| No hold music while Claude works, or music that never stops | Lines `Claude Code is busy` and `Claude Code is idle` in the log; none at all: the session was not started with `scripts/claude-voice.sh`, which registers the hooks. Music after an Escape lasts until you speak |
| No count of the tasks in progress when two or more agents are at work | Lines `agent … started` and `agent … finished` in the log; none at all: the session was not started with `scripts/claude-voice.sh`. Then `announced '…'`, or `no announcement ready`: until `announcements ready` is logged, Voxtral has not voiced them. An agent whose start the bridge did not see, such as one started before the bridge, is counted only once a stop lists it among the background tasks. One agent at work, or none, is never announced, on purpose |
| Claude says the board is not reliable | `board read while unreliable since …` and `no news from Claude Code's hooks from … to …` in the log. Then the hooks' own lines: `the activity hook could not tell the bridge that …` when the socket was not there, `the activity hook failed` or `the tool hook failed` with a traceback. None of them: the hook failed before Python started, for example an entry point missing from the checkout it runs from; Claude Code keeps the error in the session's transcript, and `echo '{"hook_event_name": "Nothing"}' \| uv run aican-activity-hook` shows it. The board is reliable again at the next stop that lists the tasks |
| Claude cannot say what runs | `board read by Claude` in the log: without it, Claude did not call the `board` tool; `/mcp` lists it among the `voice` tools |
| The board gives no latest action for an agent at work | Lines `agent … did '…'` in the log, one per tool call of an agent; none at all: the session was started by a launcher older than the `PreToolUse` registration of the activity hook, so relaunch `scripts/claude-voice.sh`. An agent that has called no tool yet has an empty `last_action` |
| Claude cannot play an audio file | `play refused: …` in the log gives the reason, such as a file outside `clips.source.folder.directories`; `clip received from Claude` shows it was accepted, and `voice in … s` with the clip's name that it was played; `clip no longer played: …` means the file was refused when its turn came, and `clip cut short: …` that FFmpeg failed in the middle of it |
| Claude's voice cuts itself off | Lines `interrupted` with no one speaking: use headphones, [cancel the echo](#cancel-the-echo), or raise `voice_activity.volume_threshold`. Lines `dropped '…', the bridge's own words heard back` show the echo reached the microphone |
| The echo still cuts the reply with `livekit` | `echo cancelled by LiveKit, the reference … ms late and the stream delay … ms` at start; `the livekit extra is not installed` instead means nothing cancels it. `the delay of the echo is followed from … ms` at start, then `the echo now comes … ms after it was played` as it changes; without these lines, the delay stays fixed: [record](#record-what-the-bridge-hears-and-plays) a reply heard back, measure how late its echo comes, and set `input_processing.reference_delay` and `input_processing.livekit.stream_delay` to add up to it |
| Words of yours never reach Claude | A line `dropped '…', the bridge's own words heard back` with your words: they repeated a sentence the bridge had just said; raise `echo_filter.likeness` or `echo_filter.fewest_words`, or set `echo_filter.adapter` to `none` with headphones |
| Acknowledgements play, but no reply is ever voiced | `no voice for …` in the log, with the error: the speech server refuses to stream raw PCM ([ADR-029](docs/decisions/ADR-029-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)) |
| A reply's sentences are skipped one after the other, each after a few seconds of silence | `no voice for …` in the log, with `ConnectTimeout` when the speech server did not accept the connection within `speech_synthesis.openai.connect_timeout`, or `TimeoutError` when its first audio did not come within `speech_synthesis.openai.first_audio_timeout`: check that the server runs and is reachable |
| Gaps inside a sentence of Claude's | `playback starts` logged more than once within the sentence: its voice arrived slower than it played, so compare its `first audio in` and `voice in … s for … s of speech` lines |
| Claude answers half a sentence, or its acknowledgement plays while you are still thinking | Lines `joined N pieces said with pauses` show the pauses `end_of_turn.settle` already covered; a `forwarded` line followed within seconds by words that continue it calls for a longer `end_of_turn.settle` |
| With `smart_turn` as `end_of_turn.adapter`, sentences are cut while you pause mid-thought | Lines `turn finished (p=…)` before the cut: raise `end_of_turn.smart_turn.turn_threshold` or `end_of_turn.smart_turn.short_pause`; lines `turn not finished (p=…)` before the cut: raise `end_of_turn.smart_turn.unfinished_silence`; `end of turn judged in … ms` tells what each decision costs |
| The sound of a program does not reach the call | `capturing the tools' sound from …` at start; `the tools' sound cannot be captured` means `pw-record` was not found, and `the capture of the tools' sound ended with code …` gives PipeWire's reason, such as a `tool_sound.pipewire.target` that does not exist. Then check that the program plays to the `aican` output: `pw-link -l` lists what is linked to it. An application the bridge launches is told that output in `PULSE_SINK` only as it starts: one already running keeps its own, and one started through D-Bus activation never sees it |
| A clip Claude plays stays silent | `playback paused` with no `playback resumed` after it: the bridge still hears your voice, or a sound it takes for it, such as other loudspeakers in the room; use a headset, or say « stop » to drop the clip |
| A program's sound stays low | It comes back only once nobody has spoken, and no clip has played, for `ducking.quiet`. Lines `dismissed a sound of …` while you are silent show that the microphone hears something, often the loudspeakers playing that sound: use a headset |
| You want to hear what the bridge heard, or how late its own voice came back | Turn on the [recording](#record-what-the-bridge-hears-and-plays): `recording … to …` at start, then `kept …-heard.wav` and `kept …-played.wav` for each take. A take heard while the bridge spoke, named a few hundred milliseconds after the take played, holds its echo |
| A program cannot reach the bridge on the session bus | `local control listens on the session bus as io.github.tin_can_agents.Aican` at start; otherwise `local control is off: …` says why: no session bus, often a `DBUS_SESSION_BUS_ADDRESS` missing from the bridge's environment, another program owning the name, such as a second bridge, or `local_control.adapter` set to `none`. `busctl --user list \| grep Aican` shows who owns it |
| A program's announcement is refused | The D-Bus error and `local control: a notification of … refused: …` in the log give the reason, such as a kind `local_control.notifications` does not name |
| A notification is never heard | `local control: a … notification asked by …`, then `notification voiced` and `said the notification …`; `telling the assistant of NotificationMissed(…)` without them means it found no pause within the delay of its kind, which `local_control.notifications` sets, and `the notification … could not be voiced` that the speech server failed |
| Claude's tools are refused after a program cut the bridge off | `cut off by a local program: tools refused until the next message` in the log: your next words lift it, as after a spoken stop |
| `aican-reload` says that no bridge runs | `no PID file at …`: the bridge has not started, or ended; `was left by a bridge that has ended`: a bridge stopped without removing it, such as after a crash, and the next start writes it again. `… is held by another bridge` in the log at start: a second bridge runs, and the command reaches the first one |
| A changed setting has no effect | The lines after `reloading the settings from …`: `applied …` names what changed; `… refused, the running values are kept`, what the bridge tried and kept, after its reason: `the voice is kept, the speech server refused …` or `the logging is kept: …`; `a restart is needed for …`, what waits for the next start; `… is set by AICAN_…`, a key the environment holds; `settings not reloaded, the running ones are kept: …`, a file refused with its reason; `nothing changed`, a file saved elsewhere or not saved |
| The old voice still speaks after a reload that changed it | `voicing the clips for …` starts the voicing again of every clip, then `acknowledgements ready` and `announcements ready` end it; until then the old voice and clips play. `the rebuilt voice, clips and hold music are taken between turns` says when they changed: not before Claude's reply, your words and the hold music are over. A second reload during the voicing starts it again for the newer voice |
| An invented sentence arrives, such as "Thank you." | Read its scores in the log; known Whisper hallucinations are filtered per language, as listed in its TOML file in [`languages/`](src/aican/configuration/languages) |

## Architecture

Inside the bridge, one task per stage passes events along; turn taking decides, the others carry out:

```mermaid
flowchart LR
    mumble["Mumble server"]
    subgraph bridge["Aican"]
        transport["Transport<br/>Mumble: pinned certificate, one speaker,<br/>reconnection"]
        player["Player<br/>mixes the voice, the clips, the tools' sound and the hold music,<br/>ducks each below the voice by its priority, keeps what was sent"]
        relay["Tools' sound<br/>pw-record, whole samples, no silence"]
        processing["Input processing<br/>echo cancelled against what was played,<br/>only when the settings turn it on"]
        ears["Ears<br/>loudness, Silero VAD,<br/>Smart Turn"]
        whisper["Transcription<br/>faster-whisper"]
        turns["Turn taking<br/>pure state machine"]
        understanding["Understanding<br/>MiniLM routes, stop flag"]
        channel["Channel<br/>MCP server"]
        board["Work board<br/>agents at work and finished"]
        mouth["Voice<br/>sentences for the ear"]
        telemetry["Telemetry<br/>OpenTelemetry"]
        recording["Recording<br/>takes split at silences,<br/>only when the settings turn it on"]
        orders["Local control<br/>D-Bus, session bus"]
    end
    claude["Claude Code"]
    voxtral["Voxtral"]
    files["traces.jsonl, metrics.jsonl, logs.jsonl<br/>by default"]
    collector["OTLP collector<br/>when an endpoint is set"]
    wavs["YYYY-MM-DD/HHMMSS.mmm-heard.wav, -played.wav"]

    mumble -->|"speaker's audio"| transport -->|"frames at the transport's rate"| processing -->|"frames, the echo taken out"| ears
    player -->|"each frame sent, the reference"| processing
    ears -->|"utterance"| whisper
    ears -->|"voice detected"| turns
    ears -->|"voice started, sentence ended"| player
    output["Aican output<br/>PipeWire"] -->|"raw PCM"| relay -->|"tools layer"| player
    programs["Your programs"] -->|"Cut, Announce"| orders -->|"cut, notification of a known kind"| turns
    turns -->|"what a program did, in fixed sentences"| channel
    whisper -->|"text, or noise"| turns
    turns -->|"sentences said, from when"| whisper
    turns -->|"forward"| understanding -->|"route, stop"| channel -->|"channel message"| claude
    claude -->|"reply"| channel -->|"sentences"| turns
    claude -->|"hooks over a Unix socket"| board -->|"busy, idle, agents changed"| turns
    claude -->|"board tool"| channel -->|"reads"| board
    claude -->|"play tool"| channel -->|"recording"| turns
    turns -->|"synthesize"| mouth <-->|"HTTP"| voxtral
    mouth -->|"speech, length of each clip played"| turns
    turns -->|"play, announce, hold music, stop"| player -->|"each frame as it is sent"| transport -->|"bridge's audio"| mumble
    player -->|"what plays in turn paused, resumed"| turns
    turns -.->|"turns, counts"| telemetry
    transport -.->|"stalls"| telemetry
    telemetry -.->|"OTLP JSON Lines"| files
    telemetry -.->|"OTLP"| collector
    transport -.->|"frames heard, tapped before the input processing"| recording
    player -.->|"frames sent, tapped on the reference"| recording
    recording -.->|"WAV"| wavs
```

The code is split into features, on top of shared libraries; entry points only wire them together. The conversation reaches Claude Code through an assistant port shaped like the [Agent Client Protocol](https://agentclientprotocol.com) ([ADR-037](docs/decisions/ADR-037-the-assistant-is-reached-through-a-port-shaped-like-acp.md)). Everything the bridge sends goes through one player, which mixes its layers as the transport pulls each frame and keeps that frame, timed, as the reference for echo cancellation ([ADR-038](docs/decisions/ADR-038-the-transport-pulls-what-it-sends-from-one-player.md)).

```
src/aican/
  features/
    hearing/       process what is heard against what was played, such as cancelling the echo (WebRTC through LiveKit), detect utterances, transcribe, filter hallucinations and the bridge's own sentences heard back (Silero, Whisper, RapidFuzz)
    speaking/      sentences written for the ear, acknowledgements, from the router or written by a Claude model (Claude Code over stream-json), counts of tasks in progress, synthesis (OpenAI speech API, Voxtral by default) and the post-processing of its voice (FFmpeg's atempo through PyAV), clips Claude plays, the player that mixes all the bridge sends and ducks every sound below the voice by its priority, the relay of that sound from an output the bridge creates (PipeWire's pw-record), the audio source port that the clips and the hold music share and its adapters: a file, a folder, a live HTTP stream and a Subsonic server (httpx), with audio decoded frame by frame by FFmpeg through PyAV
    conversation/  turn taking, interruptions, turn traces and events, the board of agents, the assistant port shaped like ACP and its adapters: Claude Code (MCP channel, hooks, delegation by the main agent) and the rehearsal's echo
    understanding/ routes by meaning for acknowledgements and stops (MiniLM on ONNX Runtime)
    recording/     what the bridge hears and plays, cut into takes at silences, laid on one clock and kept as WAV files for a number of days; plugged in by the entry points only, when the settings ask
    transport/     the transport port: audio in at the transport's rate and out pulled from the player, the speaker's frames, stalls and reconnections; Mumble its first adapter, with the pinned connection and the speaker's certificate (pymumble-rev)
    control/       your tools: accepted or refused in the terminal before the session, their command sheets, drawn up from their MCP server, the D-Bus descriptions they link or their introspection (dbus-fast), their desktop entry, or the completion of cobra and argcomplete programs, the orders your own programs give on the session bus (dbus-fast), and the service that serves the accepted commands of an application on D-Bus over MCP (MCP SDK, dbus-fast, gio launch, or setsid for its own launch command)
  libraries/
    audio/         PCM and WAV with numpy and soxr
    claude_code/   the input and the refusal of Claude Code's PreToolUse hook, the settings that register the hooks, choose the models and allow the accepted tools, and the MCP configuration of their servers
    rotation/      files rotated daily into gzip copies, kept a number of days (logging's TimedRotatingFileHandler)
    pid_file/      a PID file held with flock while its process runs, which tells a running process from a stale file
  configuration/   settings (pydantic-settings), languages, default instructions, and what a reloaded file changes
  entrypoints/     aican-channel, aican-rehearsal, aican-tool-hook, aican-activity-hook, aican-claude-settings, aican-authorize, aican-sheets, aican-serve-tool, aican-reload
```

Each feature holds code shared by its abilities, and each ability is a vertical slice:

```
features/<feature>/
  domain/                pure code shared by the abilities
  implementation/        adapters shared by several abilities, such as the audio sources and the decoder of speaking
  abilities/<ability>/
    domain/              the ability's ports, as typing.Protocol, and its pure logic
    implementation/      the shell that carries out the domain's decisions, and the adapters only this ability uses
```

Turn taking is a pure state machine, `step(state, event) -> (state, commands)`, in [`turn_taking.py`](src/aican/features/conversation/domain/turn_taking.py). Its rules are written as Gherkin scenarios in [`turn_taking.feature`](tests/features/conversation/domain/turn_taking.feature), run by [pytest-bdd](https://pytest-bdd.readthedocs.io). Seven rules govern the imports:

1. Features never import each other; only the entry points assemble them.
2. An ability never imports another ability.
3. A feature's `domain` and `implementation` never import an ability.
4. A feature's `domain` imports only the standard library and the language extensions listed in `LANGUAGE_EXTENSIONS`, none today.
5. An ability's `domain` imports only what rule 4 allows, plus its feature's `domain`.
6. An ability's `implementation` imports only its own ability, its feature's `domain` and `implementation`, `aican.libraries` and outside packages.
7. Only entry points import an ability's `implementation`; a feature's `implementation` is also imported by the implementations of its abilities.

[import-linter](https://import-linter.readthedocs.io) contracts in [`pyproject.toml`](pyproject.toml) check rules 1, 2, 3 and 7, and keep libraries below features; the allow lists of rules 4, 5 and 6 are checked by [`tests/architecture`](tests/architecture) on the import graph built by [grimp](https://grimp.readthedocs.io). No `__init__.py` re-exports an ability: entry points import each ability's module directly.

Inside an ability's `implementation`, the module named after the ability is its shell, and the others are its adapters. Rule 6 is narrowed by [ADR-052](docs/decisions/ADR-052-only-the-adapters-that-declare-a-tool-import-it.md): a shell imports only its domains, the pure audio computations `pcm` and `wav`, and anyio; each outside engine, such as faster-whisper, ONNX Runtime or PyAV, is imported only by the adapters that declare it in its contract; numpy and soxr only by `libraries/audio` and adapters; the Claude Code library only by its adapter. A model's identifiers come from the settings, and each test file is named after the source file it exercises. An exception is one line next to the rule it relaxes, and fails once it is no longer needed.

The diagram of the dependencies between these parts is drawn from the imports, never committed, so it cannot fall out of date:

```bash
uv run pydeps src/aican
```

It writes `docs/architecture.svg`.

The decisions behind this design, and the alternatives they set aside, are recorded in [`docs/decisions/`](docs/decisions).

## Develop

```bash
uv sync
uv run prek install
```

[prek](https://prek.j178.dev) then checks every commit with Ruff, basedpyright in its strictest mode, the import-linter contracts, the purity of the domains with ast-grep, deptry, the lockfile, ShellCheck, gitleaks and the spelling with typos; the hygiene of every text file (final newline, trailing whitespace, merge conflict markers, large files, TOML and YAML syntax) with pre-commit-hooks, `pyproject.toml` with validate-pyproject, and the workflows with actionlint and zizmor; every commit message against [Conventional Commits](https://www.conventionalcommits.org) with commitizen; and, before every push, the same checks again with the tests, with full branch coverage and a time limit, and the dependencies with `uv audit` ([ADR-017](docs/decisions/ADR-017-the-test-suite-runs-on-push-not-on-commit.md)). The CI runs them all on every pull request and on `main`.

```bash
uv run prek run --all-files --hook-stage pre-push
uv run pytest
uv run mutmut run
```

Besides example tests, [Hypothesis](https://hypothesis.readthedocs.io) checks properties of the domains over generated cases, and [mutmut](https://mutmut.readthedocs.io) injects faults into the domains to check the tests catch them; a weekly workflow lists the surviving mutants in its summary and fails if any survives. A line whose mutants change no behaviour, and that no test or simpler code can get rid of, carries `# pragma: no mutate`, alone on its line. [Renovate](https://docs.renovatebot.com) keeps the dependencies, the actions and the actionlint hook up to date.

[`CONTRIBUTING.md`](CONTRIBUTING.md) explains how to propose a change, and [`SECURITY.md`](SECURITY.md) how to report a vulnerability privately.

### Merging

Every change goes through a pull request on a branch named after its Conventional Commits type, such as `feat/…` or `fix/…`. `main` requires signed commits, a linear history and both CI jobs green. GitHub cannot sign the commits its rebase merge recreates, so its merge buttons are refused: the branch is rebased and signed in a local clone, then `main` is fast-forwarded to it.

```bash
git fetch origin
git switch feat/something
git rebase --gpg-sign origin/main
git push --force-with-lease origin feat/something
gh pr checks feat/something --watch
git push origin feat/something:main
```

Only the pull request's branch is force-pushed, with `--force-with-lease` so that a commit pushed by someone else is never overwritten. `main` only moves forward and is never force-pushed. The last command succeeds once both checks have passed on the rebased branch; GitHub then marks the pull request as merged.

## Limits

- Permissions are not answered by voice.
- Without headphones and without [echo cancellation](#cancel-the-echo), the bridge's own voice coming back still cuts the reply, which resumes its sentence from the start: the echo is recognised in the words, after the voice was already detected. With it, the bridge follows the delay of the echo, but until two estimates agree, at the start and after a jump of the delay, half a second to a second of echo may get through; and some echo gets through even at the right delay, which the filter on the words drops.
- Interrupting Claude cuts its voice, not its task; asking it to stop refuses its next tools, not the one already running.
- In a session started by the launcher, Claude never works by itself, even on a typed request; start Claude Code without the launcher for that.
- Only your words cut an acknowledgement or an announcement, once transcribed, so a short one is often over by then; a word of approval transcribed wrong, such as « oui » heard as « non », cuts the voice. The routes read only the words: about a third of real sentences got another kind than a person would pick in the measurements of [ADR-010](docs/decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), and a sentence that quotes or denies a stop, such as « je n'ai pas dit stop », comes close to the stop route.
- The sound of your programs is only lowered under the voices and the clips: nothing pauses the program at zero yet (#223). A program must be pointed at the bridge's output; the bridge moves no stream.
- Voice reaches the bridge over TCP only, the one transport pymumble-rev implements, so a lossy mobile link can delay it.
- Channels are a Claude Code research preview: the bridge serves them on the MCP handshake protocol, since Claude Code does not deliver channel messages on the 2026-07-28 protocol.
- A speech server that restarts during a session loses the sentences asked while it was down: the bridge warns once and refuses Claude's new replies until it answers, but it does not keep them to say later ([ADR-042](docs/decisions/ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md)).
- What you say while Voxtral loads is dropped, not kept for Claude; a Voxtral that never becomes ready leaves the startup music playing, and only the log and `scripts/voxtral.sh logs` say why. The end of a session stops the local Voxtral even when another session or a rehearsal still uses it ([ADR-074](docs/decisions/ADR-074-claude-code-starts-at-once-and-the-bridge-takes-nothing-heard-until-the-voice-is-ready.md)).
- Command sheets are drawn up but not used yet: the bridge does not run direct orders, and a sheet comes only from MCP, D-Bus, cobra or argcomplete; OpenAPI, click, clap, other completions, man pages and `--help` are not read.
- An accepted tool with only a `command` is allowed to Claude's agents, but nothing tells Claude it exists. A new version is noticed only when its program's own file, its linked descriptions or its desktop entry change.
- A D-Bus tool exposes only the methods and properties of its descriptions, not its signals, and an argument of type variant takes only a boolean, a number or a text. Its commands keep their D-Bus names, which Claude Code prefixes with `mcp__tool-<alias>__`: the longest of MPRIS, `org.mpris.MediaPlayer2.Player.PlaybackStatus.Get`, gives 63 characters, and an interface with much longer names may outgrow what a client accepts. The desktop entry is looked up by its file name only, not through the subfolders of `applications`.
- Voxtral's licence, [CC BY-NC 4.0](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603), forbids commercial use.

## License

[MIT](LICENSE)
