# voice-bridge

Talk to a [Claude Code](https://code.claude.com) session from your phone, hands-free and without looking at a screen. You speak in a Mumble app; the bridge transcribes what you say, hands it to Claude Code as a [channel](https://code.claude.com/docs/en/channels-reference) message, and reads Claude's replies back into your headset. Everything but the Claude model itself runs on your own machines.

## How it works

```mermaid
flowchart LR
    phone["Mumble app<br/>on the phone"]
    server["Mumble server"]
    subgraph machine["Your machine, with an NVIDIA GPU"]
        claude["Claude Code session"]
        bridge["voice-bridge<br/>Silero, Whisper, MiniLM"]
        voxtral["Voxtral<br/>vLLM, systemd user unit"]
        hook["voice-bridge-tool-hook<br/>PreToolUse hook"]
        accepted["Your accepted tools<br/>MCP servers on stdio"]
        flag[("stop flag")]
        activity["voice-bridge-activity-hook<br/>UserPromptSubmit, PreToolUse, Stop, StopFailure,<br/>SessionEnd, SubagentStart, SubagentStop hooks"]
        tools["Any program that plays sound,<br/>such as a music player"]
        output["voice-bridge output<br/>pw-record, a PipeWire output<br/>the bridge creates and removes"]
    end
    api["Anthropic API"]
    app["Claude app"]

    phone <-->|"voice, Opus over TLS"| server
    server <-->|"voice, Opus over TLS<br/>pinned certificate"| bridge
    claude -->|"starts, MCP over stdio"| bridge
    claude -->|"starts, MCP over stdio"| accepted
    bridge -->|"channel message"| claude
    claude -->|"reply, board and play tools"| bridge
    bridge -->|"reads a file Claude asks to play"| clips[("clips directories")]
    bridge -->|"creates, removes"| flag
    claude -->|"before each tool"| hook -->|"reads"| flag
    claude -->|"turn or agent starts or ends,<br/>an agent calls a tool"| activity -->|"busy, idle, agent started, acted or finished,<br/>JSON lines over a Unix socket"| bridge
    bridge -->|"HTTP, one sentence at a time"| voxtral
    tools -->|"plays to"| output -->|"raw PCM over a pipe"| bridge
    claude <-->|"HTTPS"| api
    app -.->|"Remote Control, optional"| claude
```

1. **Your Mumble app** sends your voice to a Mumble server.
2. **The bridge** listens to one person only: the user whose client certificate matches `transport.mumble.speaker_certificate_hash`. A sound counts as voice when it is loud enough and [Silero VAD](https://github.com/snakers4/silero-vad) recognises speech in it, so a loud noise alone is neither transcribed nor taken for an interruption. Silero's model, 2 MB, is downloaded from its repository at a pinned commit and checked against its SHA-256 on first start. About 0.8 s of silence ends a sentence; with `smart_turn` as `end_of_turn.adapter`, [Smart Turn](https://github.com/pipecat-ai/smart-turn) judges from the audio after a 0.2 s pause whether you have finished: it ends the sentence there when you have, and waits up to 2 s of silence when you have not.
3. **Whisper**, through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on the GPU, transcribes the sentence. Without headphones, the phone's microphone picks up the bridge's own voice, which comes back as words; the bridge keeps each sentence it said with the moment it began to play, and drops as noise the words that match one of the sentences of the last `echo_filter.window` seconds ([ADR-044](docs/decisions/ADR-044-the-bridge-drops-its-own-sentences-heard-back-in-the-transcripts.md)). [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) compares them, letting through a transcript that is distorted or cut: four words or more count as an echo when they are at least `echo_filter.likeness` alike with a stretch of what was said, sentences joined in the order they played; fewer words only when they match one whole sentence, such as an acknowledgement, so that a « oui » or an option you repeat from a question still reaches Claude.
4. **The `voice` channel** pushes the text into the Claude Code session once you have kept silent for `end_of_turn.settle` since the end of your voice, 1.2 s by default: speaking again within it holds the words back, and the sentences said with pauses reach Claude as one message, so Claude neither hears nor answers half a thought ([ADR-012](docs/decisions/ADR-012-words-wait-for-the-speakers-silence-before-reaching-claude.md)). With them, the bridge plays a short acknowledgement in Claude's voice, without waiting for Claude: none if Claude is still voicing or saying a reply, or if one already played since Claude last replied, otherwise one suited to what you said: a small multilingual model, MiniLM, turns your words into a vector of their meaning and compares it with the example sentences of fourteen routes set in one TOML file per language in [`languages/`](src/voice_bridge/configuration/languages), such as a request, a question, a reported problem, an unfinished sentence, a compliment, a yes that launches an action or one that only agrees, or a stop; the closest route above its threshold gives one of its sentences, a neutral one that only says the message arrived plays when no route is close enough, or, when the words end with a question mark, one that only says the bridge looks into it, such as « Je regarde. » ([ADR-032](docs/decisions/ADR-032-a-question-no-route-understands-gets-a-neutral-acknowledgement-of-its-own.md)), and the same sentence never plays twice in a row, even from two routes ([ADR-010](docs/decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), [ADR-025](docs/decisions/ADR-025-the-acknowledgements-follow-a-reviewed-set-of-principles.md)). The sentences are synthesized once, when Voxtral is ready, kept in memory, and cached on disk under `cache_directory`, so later starts do not voice them again. The acknowledgement is chosen as your words are pushed, and they reach Claude with it in an `acknowledgement` attribute, so the instructions tell Claude not to acknowledge a second time.
   When your words ask to stop, such as « stop », « laisse tomber » or « ne fais pas ça », the bridge creates the file `assistant.claude_code.stop_flag`, and the next sentence that does not ask to stop removes it. While it exists, `voice-bridge-tool-hook`, a `PreToolUse` hook the launcher registers, refuses Claude and its agents every tool but `reply` and `TaskStop`, so Claude stops from its next tool call; a tool already running still runs to its end.
   Claude itself only talks and hands out work, so that you can keep talking while the work goes on ([ADR-015](docs/decisions/ADR-015-the-main-agent-delegates-in-voice-sessions.md)): the instructions tell it to hand every task that is not instant to a background agent and end its turn at once, and the same hook enforces it. It refuses the main agent every tool but speaking (`reply`, `end_session`, `play`), starting and steering agents (`Agent`, `SendMessage`, `TaskStop`, `ListAgents`, `Workflow`, and the bridge's `board`), reading (`Read`, `Grep`, `Glob`), loading tools and skills (`ToolSearch`, `Skill`), scheduling (`ScheduleWakeup`, `CronCreate`, `CronList`, `CronDelete`) and the task list (`TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TodoWrite`), with a reason that tells it to delegate; the agents it starts keep every tool. Claude Code marks an agent's tool call with an `agent_id`, absent from the main agent's. This holds in every session the launcher starts, even when you type; to let Claude work by itself, start Claude Code without the launcher.
   With a `hold_music.source` set, music fills the wait whenever Claude works and stays silent, without Claude having to say so ([ADR-014](docs/decisions/ADR-014-claude-codes-hooks-tell-when-claude-works.md)). Claude works from the moment your words are pushed to it, or from a turn Claude Code starts on its own, such as a background agent reporting back, until Claude Code's `Stop` hook reports nothing left in the background, or `StopFailure` or `SessionEnd` runs: `voice-bridge-activity-hook`, which the launcher registers on those hooks and on `UserPromptSubmit`, tells the bridge over the Unix socket `assistant.claude_code.activity_socket`. The music starts `hold_music.delay`, 2 s by default, after any voice still playing ends, rises over `hold_music.fade_in`, waits while you speak, while your words wait to reach Claude, and after an acknowledgement or announcement until its end, never starts twice, stops when the first sentence of a reply is ready to play, when you speak, unless with a word of approval, or when Claude is done, falling over `hold_music.fade_out`, which delays the reply's voice by as much, comes back after another wait while Claude still works, and picks up the track where it left off, looping at its end. The music is read through the audio source port that `play` also uses, with a file or a folder as its adapter; a folder gives one of its tracks, drawn at start. After an interrupt with Escape, Claude Code runs no `Stop` hook, so the music goes on until you speak or the next turn ends. Words whose acknowledgement fully answers them, those of the routes marked `answers` in the language file, presence, thanks and compliment, such as « Tu m'entends ? » answered by « Je t'entends. », give Claude nothing to do, and bring no music, unless Claude was already at work, they were said in pieces, or you cut Claude off with them ([ADR-026](docs/decisions/ADR-026-words-the-acknowledgement-answers-bring-no-hold-music.md)).
   Until one of Claude Code's hooks has told the bridge that Claude works or is done, the bridge cannot know that the session takes your words: Claude Code may still wait on its screen for a confirmation, such as the warning that `--dangerously-load-development-channels` shows at every launch, while the `voice` channel already runs. Words that reach such a session and get no hook within `assistant.claude_code.unanswered_after`, 10 s by default, stop the hold music and get the language file's `unanswered` sentence instead, « Claude ne répond pas : la session attend sans doute une confirmation sur l'écran de l'ordinateur. » in French, voiced like a reply; the next words wait again, and the session takes them all once it is confirmed ([ADR-033](docs/decisions/ADR-033-the-bridge-says-when-claude-code-never-answered.md)). Once a hook has been heard, words Claude Code does not take at once are only queued behind its turn, and the bridge says nothing.
   The bridge also keeps the board of the agents at work, as a dashboard would on a screen ([ADR-016](docs/decisions/ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)). The same hook, registered on `SubagentStart` and `SubagentStop` too, tells it each agent that starts, with its id and type, and each one that finishes, with its last message; Claude Code waits for it on these two, so that a stop and the start that follows it arrive in order. An agent resumed with `SendMessage` stops then starts again: its entry goes back to work with its first start time and a count of its resumes. An agent without a type, or one never seen starting, such as Claude Code's internal agents, is not counted. The background tasks listed on `Stop` and `SubagentStop` give each agent the description of its task, and heal the board ([ADR-022](docs/decisions/ADR-022-the-board-of-agents-heals-and-says-when-it-cannot-be-trusted.md)): a background agent no longer listed is finished, and a listed one the board never heard of is added. The same hook, registered on `PreToolUse` beside the tool hook but run in the background, tells the bridge each tool call of an agent, which Claude Code marks with the agent's `agent_id` ([ADR-028](docs/decisions/ADR-028-the-board-tells-each-agents-latest-action.md)): a short action, stamped when the hook runs, such as the command's own `description` (« Watch the CI »), `Read board.py`, `WebFetch code.claude.com` or `Agent Find the endpoints`, never a command, a path, an address or a file's content, on one line of at most 120 characters. Claude reads the board with the `board` tool, which returns the agents at work, since when and on what, with their latest action, its moment and the count of actions, so that it can say what a task is doing right now, and the twenty latest that finished with their last message, so it can say what runs even after its context was summarized. The board also says whether it can be trusted: when no hook told the bridge that Claude was busy within 30 s of a message forwarded to it, the hooks may be failing, and the tool answers `"reliable": false` with the reason until the next stop that lists the tasks. Each time the number of agents at work changes and is two or more, going up or down, the bridge says how many tasks are in progress, only as a count and never what they do, such as « Deux tâches en cours. » or « Plus de dix tâches en cours. » ([ADR-019](docs/decisions/ADR-019-the-bridge-announces-only-two-or-more-tasks-at-work.md), [ADR-045](docs/decisions/ADR-045-the-bridge-counts-the-tasks-at-work-up-to-ten.md)); one agent at work, or none, is never announced, since the hold music already tells it. The sentences, for two to ten tasks and beyond, are in each language's TOML file, voiced at startup and cached like the acknowledgements. An announcement never cuts a voice: it waits for the end of Claude's reply and of your words, says only the latest count when several changes came meanwhile, drops it when the count fell below two meanwhile, and stops the hold music while it plays.
5. **Claude** answers with the `reply` tool, and **[Voxtral](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603)** speaks the answer, sentence by sentence. The bridge asks the speech server to stream each sentence's voice as raw PCM, and plays each piece as it arrives, about 0.15 s after asking, whatever the length of the sentence; the next sentence is asked for once the whole voice of this one has arrived ([ADR-029](docs/decisions/ADR-029-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)). Each piece goes through the post-processing of the voice, which paces it to `post_processing.speed` with FFmpeg's `atempo` filter, at the server's rate, before it is resampled to Mumble's 48 kHz ([ADR-050](docs/decisions/ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md)); the acknowledgements and announcements, voiced once at startup, are asked for whole. Each sentence is voiced whole, the first one included, since its first sound comes as soon with a long sentence as with a short one ([ADR-041](docs/decisions/ADR-041-the-first-sentence-is-voiced-whole.md)).
   Claude can also let you hear an audio file, such as a recording or samples to compare, with the `play` tool: an absolute `path` and an optional `label`, a few words said just before the file ([ADR-021](docs/decisions/ADR-021-claude-plays-audio-files-from-one-directory.md), [ADR-040](docs/decisions/ADR-040-claude-plays-clips-streamed-from-a-list-of-directories.md)). The clips come from an audio source with the folder as its adapter, the same port the hold music reads: the bridge plays only a file inside one of `clips.source.folder.directories`, `~/.local/state/voice-bridge/clips` alone by default, once its path is resolved with links followed, with an audio suffix (`.aac`, `.flac`, `.m4a`, `.mp3`, `.ogg`, `.opus`, `.wav`), and whose first sound FFmpeg decodes; otherwise the tool answers with the reason, for Claude to fix its call. Its size and length are not limited: when its turn comes, the file is decoded as it plays, in pieces of half a second sent at most five seconds ahead of what was heard, and it takes its turn like a sentence of a reply: after what Claude still has to say, stopping the hold music, cut when you speak and played again from its start after a mere noise. The tool's description gives Claude the directories, and the instructions tell it to have a file copied into one of them first.

The sound of your own tools, such as a music player, comes into the call too, with nothing proper to any of them ([ADR-046](docs/decisions/ADR-046-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)). At start, the bridge runs PipeWire's `pw-record` as an audio output of its own, named `voice-bridge`, with the lowest priority, so it never becomes the default; the output goes away when the bridge stops, and nothing needs setting up on the machine. Whatever a program plays to that output, chosen in its own settings or the desktop's, reaches you mixed under the bridge's voice; the bridge's voice never goes through it, and silence is not sent. `tool_sound.pipewire.target` takes the sound of an existing output instead, and `tool_sound.adapter = "none"` leaves it out. Whenever someone speaks, you or the bridge, that sound goes down at once to `tool_sound.lowered` of its level within `tool_sound.drop`, 0.3 within 0.15 s by default, then fades on to nothing within `tool_sound.fade`, 10 s, as the exchange lasts; once nobody has spoken for `tool_sound.quiet`, 2 s, it comes back up within `tool_sound.rise`, 1.5 s. Your voice counts from the first sound voice detection keeps, before it is long enough to cut Claude off, until your sentence ends or is dismissed as noise. Cutting Claude off, or asking it to stop, stops the bridge's voice and the hold music, never that sound. The hold music gives way to it: it does not start while a program sounds, falls as soon as one starts, and waits again until they have been quiet for a second ([ADR-048](docs/decisions/ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). At zero the program keeps playing unheard: pausing it needs the direct orders of [#130](https://github.com/marc-gavanier/voice-bridge/issues/130). This assumes a headset or a close microphone: a microphone that hears the music from loudspeakers may take singing for your voice and keep it down.

Speaking while Claude talks cuts its voice: the bridge pauses the reply, and closes the stream of the sentence still arriving, so the server stops voicing it. If what interrupted was only noise, the reply resumes; if you said something, the rest of the reply is dropped and your words reach Claude marked as an interruption. A reply you have not heard a sound of yet is not cut: it waits for the end of your words and plays after them. A word as short as « stop » holds less voice than `voice_activity.barge_in`, so it does not cut Claude off as you say it: once transcribed and understood as a stop, it cuts the voice itself and drops the rest of the reply. Any other short word does the same once transcribed, about 0.7 s after you stop speaking, the end of turn and Whisper's time, and up to `end_of_turn.smart_turn.unfinished_silence` later when Smart Turn judges it unfinished, such as « ou alors… »; it also stops the hold music, and an acknowledgement or announcement still playing. A word of approval, one or several of the list `approvals` of the language's TOML file in [`languages/`](src/voice_bridge/configuration/languages), such as « oui », « hm » or « d'accord », cuts nothing: it reaches Claude like any words, and the next sentence of the reply waits for it. A voice detected after a first short word still cuts what plays. Your voice alone never cuts an acknowledgement or an announcement, since its own echo without headphones would: your words do, once transcribed; the reply that follows them, and the hold music, wait for their end ([ADR-048](docs/decisions/ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). Claude's work in progress goes on either way.

Saying the session is over, in your own words, ends it: Claude calls the `end_session` tool with a goodbye, asking you to confirm when in doubt; the bridge says the goodbye after any reply still to come, then sends SIGTERM to Claude Code, whose process ID `claude-voice.sh` passes as `VOICE_BRIDGE_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`, and the bridge ends with it. Speaking over the goodbye keeps the session going. `claude-voice.sh --continue` resumes the conversation later ([ADR-011](docs/decisions/ADR-011-a-goodbye-ends-claude-code-with-sigterm.md)).

```mermaid
sequenceDiagram
    actor you as You
    participant bridge as voice-bridge
    participant claude as Claude Code
    participant voxtral as Voxtral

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
        bridge->>you: hold music, until a reply is ready or Claude is done
        Note over bridge: never while you speak or a program sounds,<br/>never started twice
    end
    opt no hook heard yet from Claude Code, within assistant.claude_code.unanswered_after
        bridge->>you: Claude does not answer, a confirmation probably waits on its screen
    end
    claude-->>bridge: hooks: busy, then idle once nothing is left in the background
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
    end
    opt a program plays to the bridge's output
        bridge->>you: its sound, under the voice
        Note over bridge: down quickly as soon as you or the bridge speak,<br/>fading on as the exchange lasts, back up after a quiet time
    end
    opt you ask what runs
        claude->>bridge: board tool
        bridge-->>claude: agents at work with their latest action, and finished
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
            Note over bridge: the voice, an acknowledgement or announcement,<br/>and the hold music stop; the rest of the reply is dropped
            bridge->>claude: channel message, marked as an interruption if it cut the reply
        end
    end
    opt you ask to stop while Claude talks, too briefly to cut it off
        bridge->>bridge: Whisper transcribes, the stop route matches
        Note over bridge: the voice stops, the rest of the reply is dropped
        bridge->>claude: channel message, marked as an interruption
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

OpenTelemetry's SDK and its file exporter come with every install, to [keep traces and metrics on the machine](#read-the-traces-and-metrics). `uv sync --extra otel` adds zero-code instrumentation and the OTLP and Prometheus exporters, to [export traces, metrics and the log](#export-traces-metrics-and-the-log) to a collector instead; `--extra sentry` adds Sentry, to [report errors](#report-errors-to-sentry). The launcher adds them itself when [their variables are set](#one-tool-per-signal).

## Configure

The bridge reads `~/.config/voice-bridge/config.toml`; `--config` points at another file. Each step of the voice chain has its own section, which names the adapter that fills it with `adapter`; the adapter's own settings sit in a sub-section named after it, and what holds whatever the adapter stays in the step's section, such as `[transport]` with `adapter = "mumble"` and `[transport.mumble]` ([ADR-035](docs/decisions/ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)). Variables named `VOICE_BRIDGE_<KEY>`, or `VOICE_BRIDGE_<SECTION>__<KEY>` for a key inside a section, one `__` per level, such as `VOICE_BRIDGE_TRANSPORT__MUMBLE__PASSWORD`, override the file. An unknown key, a sub-section of an adapter the step did not choose, or a missing value stops the bridge at start. Start from [`config.example.toml`](config.example.toml) and keep the file readable by you only, since it holds the server password:

```bash
mkdir -p ~/.config/voice-bridge
cp config.example.toml ~/.config/voice-bridge/config.toml
chmod 600 ~/.config/voice-bridge/config.toml
```

| Key | Default | Meaning |
|---|---|---|
| `language` | `en` | `ar`, `de`, `en`, `es`, `fr`, `hi`, `it`, `nl` or `pt`: the language Whisper transcribes, the default voice, the greeting, the acknowledgements and the default instructions |
| `transport.adapter` | `mumble` | What carries the voice between you and the bridge; Mumble is the only adapter |
| `transport.mumble.host`, `transport.mumble.port` | required, `64738` | The Mumble server |
| `transport.mumble.password` | required | The server password |
| `transport.mumble.username` | `claude` | The bridge's name on the server |
| `transport.mumble.server_certificate` | required | The server certificate the bridge trusts; see below |
| `transport.mumble.speaker_certificate_hash` | required | The certificate hash of the one person the bridge listens to; see below |
| `voice_activity.adapter` | `silero` | What tells voice from noise; Silero VAD is the only adapter |
| `voice_activity.*` | see [`settings.py`](src/voice_bridge/configuration/settings.py) | Thresholds and durations of voice detection, whatever the detector: `volume_threshold`, `longest`, `shortest_voice`, `preroll`, `barge_in`, `barge_window`; the start stops when `shortest_voice` exceeds `barge_in`, since an interruption could then be dismissed as too short |
| `voice_activity.silero.url`, `voice_activity.silero.hash` | Silero VAD's `silero_vad.onnx` at commit `4c00cd14be0ff5b8bd6846a6eec72741aac837f2` of its repository, `sha256:597d30b3ec076608d059477bb14cfeffdf951bf5cae370d38f65d33bbfe82004` | Where Silero's model is downloaded from on first start, and the hash, in [pooch](https://www.fatiando.org/pooch/)'s `algorithm:digest` form, the download must match or the start stops |
| `voice_activity.silero.voice_probability` | `0.5` | The probability, as Silero scores it, from which a sound counts as voice, if it is also loud enough |
| `end_of_turn.adapter` | `silence` | What ends a sentence: `silence` after `end_of_turn.silence`, or `smart_turn`, when [Smart Turn](https://github.com/pipecat-ai/smart-turn) judges, after a short pause, that you have finished, the silence staying as a fallback. Smart Turn's model, 9 MB, is downloaded from Hugging Face on first start |
| `end_of_turn.silence` | `0.8` | The silence that ends a sentence, and Smart Turn's fallback |
| `end_of_turn.settle` | `1.2` | The silence after the end of your voice before your words reach Claude with their acknowledgement; speaking again within it holds them back and joins the next words to them, so a pause mid-thought is neither answered nor sent in pieces. Every reply comes that much later |
| `end_of_turn.smart_turn.short_pause`, `end_of_turn.smart_turn.turn_threshold` | `0.2`, `0.5` | The pause after which Smart Turn is asked, shorter than `end_of_turn.silence`, and the probability above which the turn counts as finished. The `[end_of_turn.smart_turn]` section stops the start unless `smart_turn` is the adapter |
| `end_of_turn.smart_turn.unfinished_silence` | `2.0` | The silence that ends a sentence Smart Turn judged unfinished, longer than `end_of_turn.silence`, so a pause mid-thought does not cut it |
| `end_of_turn.smart_turn.model`, `end_of_turn.smart_turn.file`, `end_of_turn.smart_turn.revision` | `pipecat-ai/smart-turn-v3`, `smart-turn-v3.2-cpu.onnx`, `f766f81d3cfdf7737ac64aad813d91bbfd56bf93` | The Hugging Face repository of Smart Turn's model, the ONNX file in it, and the commit, branch or tag of it to download |
| `speech_recognition.adapter` | `faster_whisper` | What transcribes your sentences; faster-whisper is the only adapter |
| `speech_recognition.faster_whisper.model`, `.revision`, `.device`, `.compute_type` | `large-v3-turbo`, none, `auto`, `default` | The faster-whisper model, the commit, branch or tag of its Hugging Face repository to download (none follows `main`), and how it runs |
| `echo_filter.adapter` | `rapidfuzz` | What recognises the bridge's own sentences heard back by the speaker's microphone: `rapidfuzz` compares each transcript with what the bridge said, or `none` lets every transcript through. With headphones nothing comes back, and the filter only risks dropping words of yours that repeat four or more words of a sentence said just before |
| `echo_filter.window` | `20.0` | How long after a sentence begins to play its words may come back, in seconds: the length of the sentence, the silence that ends an utterance and the transcription |
| `echo_filter.fewest_words` | `4` | The fewest words compared as a fragment of what was said; fewer are an echo only when they match one whole sentence |
| `echo_filter.likeness` | `0.75` | How alike, from 0 to 1, a transcript must be with what was said to be dropped; above 0 and at most 1. The one echo of the trial of #35 whose sentence is known, « que l'essai est un sens le milieu. » for « Pour que l'essai ait un sens, le micro… », scores 0.82; the speaker's own sentences tried in the tests score 0.68 and below |
| `understanding.adapter` | `onnx` | The encoder that routes the acknowledgements: an ONNX model and its tokenizer downloaded from Hugging Face, the only adapter |
| `understanding.threshold` | `0.6` | The cosine similarity to its closest example a sentence needs to take a route; the presence route asks 0.7, and the end and stop routes 0.75, set in each language's TOML file in [`languages/`](src/voice_bridge/configuration/languages); 0.6 sits above the 0.5 to 0.65 that MiniLM gives two unrelated sentences ([ADR-030](docs/decisions/ADR-030-the-acknowledgement-thresholds-sit-above-the-noise-of-unrelated-sentences.md)). The model, 220 MB, is downloaded from Hugging Face on first start |
| `understanding.onnx.model`, `understanding.onnx.file`, `understanding.onnx.tokenizer`, `understanding.onnx.revision` | `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q`, `model_optimized.onnx`, `tokenizer.json`, `faf4aa4225822f3bc6376869cb1164e8e3feedd0` | The Hugging Face repository of the encoder, the ONNX model and the tokenizer in it, and the commit, branch or tag of it to download. Another encoder changes the cosine similarities, so `understanding.threshold` and the routes' thresholds may need calibrating again ([ADR-030](docs/decisions/ADR-030-the-acknowledgement-thresholds-sit-above-the-noise-of-unrelated-sentences.md)) |
| `assistant.adapter` | `claude_code` | The assistant the bridge talks to; Claude Code is the only adapter, and the rehearsal answers with its own echo whatever this says |
| `assistant.claude_code.model` | none | The model of the Claude Code session that talks to you, an alias such as `sonnet` or a full name such as `claude-sonnet-5-5`, passed as the `model` key of the settings `voice-bridge-claude-settings` writes; unset, Claude Code picks it from its own settings. `/model` still changes it during the session ([ADR-031](docs/decisions/ADR-031-the-voice-session-may-run-on-a-faster-model-than-its-agents.md)) |
| `assistant.claude_code.subagent_model` | none | The model of the background agents that get none another way, passed as `CLAUDE_CODE_SUBAGENT_MODEL` in the `env` of the same settings; unset, they run on the session's model. A model Claude passes when it starts an agent, or an agent's own `model` field, wins over it, and a fork always runs on the session's model |
| `assistant.claude_code.unanswered_after` | `10.0` | Seconds after words reach a Claude Code none of whose hooks has been heard yet, before the bridge says that it does not answer and stops the hold music |
| `assistant.claude_code.claude_pid` | none | The Claude Code process the bridge ends after a goodbye; `claude-voice.sh` sets it through `VOICE_BRIDGE_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`. Without it, `end_session` says goodbye and leaves the session open |
| `assistant.claude_code.instructions_file` | `~/.config/voice-bridge/instructions.md` | What Claude is told about the channel; when the file is missing, the language's defaults from [`languages/`](src/voice_bridge/configuration/languages) apply |
| `assistant.claude_code.activity_socket` | `$XDG_RUNTIME_DIR/voice-bridge/activity.sock` | The Unix socket where `voice-bridge-activity-hook` tells the bridge whether Claude works and which agents start, act or finish; a Unix socket path holds at most 107 bytes |
| `assistant.claude_code.stop_flag` | `$XDG_RUNTIME_DIR/voice-bridge/stop` | The file whose presence makes `voice-bridge-tool-hook` refuse Claude's tools after a stop |
| `speech_synthesis.adapter` | `openai` | What voices the replies; a client of the OpenAI speech API is the only adapter |
| `speech_synthesis.gain` | `1.0` | Loudness of the speech; values above 1 raise it without clipping |
| `speech_synthesis.openai.url` | `http://127.0.0.1:8123` | The speech server: Voxtral by default, or any server with the OpenAI speech API (`POST /v1/audio/speech`) that streams raw PCM for the replies, with vLLM-Omni's `stream` field, and returns WAV for the acknowledgements and announcements |
| `speech_synthesis.openai.model` | `mistralai/Voxtral-4B-TTS-2603` | The model the speech server is asked for |
| `speech_synthesis.openai.voice` | the language's | A voice of the speech server, such as Voxtral's `neutral_female` or `fr_female` |
| `speech_synthesis.openai.timeout` | `120.0` | Seconds the bridge waits on the speech server for any step of a request, reading a whole acknowledgement or announcement among them, before giving up on it; above zero, and never below the two timeouts that follow |
| `speech_synthesis.openai.connect_timeout` | `5.0` | Seconds the bridge waits for the speech server to accept the connection before giving up on the sentence and going on to the next. The bridge does not measure its connections, so this is a cautious value rather than a measured one: it leaves room for the two retries of a lost connection request that Linux sends after one and three seconds |
| `speech_synthesis.openai.first_audio_timeout` | `10.0` | Seconds the bridge waits from the request, connection included, to the first audio of a reply's sentence before giving up on it and going on to the next; once the audio flows, only `timeout` applies. Measured over 3,120 sentences from 2026-11-10 to 2026-11-18, the first audio came in 0.15 s at the median, 0.17 s at the 90th percentile, 0.22 s at the 99th and 0.43 s at most: ten seconds is 45 times the 99th percentile, and keeps a server that accepts but never answers from silencing a reply of five sentences for ten minutes, as the 120 s of `timeout` alone did ([ADR-035](docs/decisions/ADR-035-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)) |
| `speech_synthesis.openai.health` | `/health` | The route the bridge polls at start until the speech server answers, and asks before each reply of Claude's; empty for a server without one, which is then taken as ready |
| `post_processing.adapter` | `ffmpeg` | What shapes the voice the speech server returns before it is played; FFmpeg's filters, through PyAV, are the only adapter, and need no settings of their own ([ADR-050](docs/decisions/ADR-050-the-voice-goes-through-a-post-processing-port-and-its-speed-is-one-of-its-effects.md)) |
| `post_processing.speed` | `1.0` | Pace of the speech, from `0.5` to `2.0`: `1.2` speaks a fifth faster at the same pitch. The `ffmpeg` adapter stretches the audio the speech server returns with FFmpeg's `atempo` filter, and the server is asked for no speed; changing it voices the cached acknowledgements and announcements again ([ADR-027](docs/decisions/ADR-027-the-bridge-sets-the-pace-of-the-speech-with-ffmpegs-atempo.md)) |
| `hold_music.source.adapter` | none | Where the music played while you wait for a reply comes from: `file` or `folder`; without a `[hold_music.source]` section, no music plays |
| `hold_music.source.file.path` | required with `file` | An audio file, in any format FFmpeg reads, decoded once at startup |
| `hold_music.source.folder.directories` | required with `folder` | Folders whose audio files, subfolders included, are drawn from, at least one, a leading `~` standing for the home directory: one of them is decoded at startup and plays for the whole run |
| `hold_music.delay`, `hold_music.volume` | `2.0`, `0.3` | How long after Claude starts working, or after the end of its voice, the music starts, and its loudness, below the voice's |
| `hold_music.fade_in`, `hold_music.fade_out` | `1.0`, `0.3` | Seconds the music takes to rise and to fall; the fall plays before a reply's voice and delays it by as much |
| `tool_sound.adapter` | `pipewire` | What brings the sound of your own programs into the call: `pipewire` runs `pw-record` as an output of the bridge's own, or takes the sound of an existing one; `none` leaves it out |
| `tool_sound.pipewire.sink`, `tool_sound.pipewire.description` | `voice-bridge`, `voice-bridge` | The name of the output the bridge creates, which a program is pointed at, and the name the desktop shows for it |
| `tool_sound.pipewire.target` | none | An existing output, by its node name such as `alsa_output.usb-…`, whose sound is taken instead of creating one; `pactl list short sinks` lists them |
| `tool_sound.pipewire.program`, `tool_sound.pipewire.latency` | `pw-record`, `20ms` | The program run, and the latency it asks of PipeWire |
| `tool_sound.held` | `0.2` | The most of that sound held ahead, in seconds; beyond, the oldest is dropped, so the sound never drifts late |
| `tool_sound.lowered`, `tool_sound.drop` | `0.3`, `0.15` | The level, from 0 to below 1, that sound drops to as soon as someone speaks, and the seconds the drop takes |
| `tool_sound.fade` | `10.0` | The seconds it then takes to fade from that level to nothing while someone speaks |
| `tool_sound.quiet`, `tool_sound.rise` | `2.0`, `1.5` | The seconds of quiet before it comes back, and the seconds it takes to rise from nothing to its full level |
| `clips.source.adapter` | `folder` | Where Claude's `play` tool reads audio files; the folder is the only adapter, since the tool's description tells Claude the directories a file must be in |
| `clips.source.folder.directories` | `["~/.local/state/voice-bridge/clips"]` | The directories, with their subdirectories, from which `play` reads audio files, at least one, such as `["~/Music"]`: a leading `~` stands for the home directory, and a directory may itself be a link to another one; a link inside them to a file outside every directory is refused. The former `clips.directory` is refused with a message that names this key |
| `clips.longest`, `clips.largest` | removed | Refused with a message: a clip is streamed, whatever its length and size |
| `clips.volume` | `1.0` | Loudness of the clips, as the file has it by default; the speech's `gain` does not apply to them |
| `telemetry.adapter` | `opentelemetry` | What records the traces, metrics and events; OpenTelemetry is the only adapter, and the standard `OTEL_*` variables choose whether it writes local files or exports over OTLP, see [One tool per signal](#one-tool-per-signal) |
| `telemetry.opentelemetry.directory` | `~/.local/state/voice-bridge/telemetry` | Where the traces, metrics and events are kept when no OTLP endpoint is set, in `traces.jsonl`, `metrics.jsonl` and `logs.jsonl`, each rotated at midnight like the log; see [Read the traces and metrics](#read-the-traces-and-metrics) |
| `telemetry.opentelemetry.retention` | `30` | How many days of the files of `telemetry.opentelemetry.directory` are kept, as `log_retention` does for the log |
| `cache_directory` | `~/.cache/voice-bridge` | Where the voiced acknowledgements and announcements of the tasks in progress are kept between starts; once they are recorded, the clips this start did not ask for, left by an older voice, speed or wording, are removed; deleting it voices them again |
| `log_file` | `~/.local/state/voice-bridge/log/voice-bridge.log` | The bridge's log, rotated at midnight into a compressed `voice-bridge.log.YYYY-MM-DD.gz` |
| `log_retention` | `30` | How many days of the log are kept, the oldest compressed day being deleted at each rotation; `"forever"` deletes none. See [Keep the files](#keep-the-files) |
| `hang_after` | `30.0` | Seconds the bridge's event loop may stay frozen before the stack of every thread is written to the `.crash` file; logged as a warning if the bridge resumes, see [Diagnose](#diagnose) |
| `logging` | none | Where the bridge's log goes, its levels and its format, in the standard library's [`dictConfig`](https://docs.python.org/3/library/logging.config.html#logging-config-dictschema) schema; see below. Without it, the log goes to stderr and to `log_file`. The recorder and the rehearsal keep their own files |
| `tools` | none | Your tools, each a `[[tools]]` table with its `alias`, the name you say, and at least one way to reach it: `command`, the program, found on the `PATH`; `mcp`, its MCP server on stdio, `{ command = "...", args = [...] }` as in an MCP client's configuration; `dbus`, its well-known name on the session bus, such as `org.mpris.MediaPlayer2.vlc`. An alias is made of letters, digits, underscores, spaces and hyphens, starts with no space or hyphen, holds at most 64 characters, and names one tool whatever its case; see [Command sheets](#command-sheets) |
| `command_sheets.directory` | `~/.local/share/voice-bridge/sheets` | Where one sheet per accepted tool is written, `<alias>.json`, beside `authorizations.state.json`, the choices of [Authorize your tools](#authorize-your-tools) |
| `command_sheets.sources` | `["mcp", "dbus", "cobra", "argcomplete"]` | The sources tried for each tool, in this order, each at most once; the first that lists a command makes the sheet, and the next ones are not tried |
| `command_sheets.mcp.timeout` | `10.0` | Seconds the MCP server has to start and list its tools |
| `command_sheets.dbus.timeout`, `command_sheets.dbus.largest` | `5.0`, `64` | Seconds the application on the bus has to describe itself, and the most objects read from its tree |
| `command_sheets.cobra.*`, `command_sheets.argcomplete.*` | `timeout = 5.0`, `depth = 2`, `largest = 500` | Seconds each completion request may take, how many levels of subcommands are asked for, from 1 to 3, and the most commands kept |

### Authorize your tools

Each tool of `[[tools]]` is accepted or refused once, in the terminal, before the voice session opens, never by voice ([ADR-049](docs/decisions/ADR-049-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md)). The launcher's first step is `voice-bridge-authorize`, which asks about every declared tool neither accepted nor refused, one question each, answered `y` or `n`:

```bash
uv run voice-bridge-authorize
uv run voice-bridge-authorize --alias chrono
```

- Accepting a tool lets Claude and the bridge run it, and draws up its command sheet by running its description protocol; a tool declared only by its D-Bus name is never run nor started, its sheet comes from its D-Bus introspection. Refusing it, or leaving it unanswered, runs nothing and draws up no sheet. A choice is kept and not asked about again.
- With `--alias`, the named tools are asked about again whatever was chosen: that is how a refusal is undone, or an acceptance withdrawn.
- At each start, a tool removed from `[[tools]]` loses its sheet and its access. An accepted tool declared another way is asked about again.
- When the file of an accepted tool's program changes, its sheet is drawn up again and compared with the commands accepted: the same commands, or fewer, ask nothing; a new command, or one whose parameters changed, is asked about, and refusing it refuses the tool. Drawing up the new sheet runs the new version under the earlier acceptance. A console script whose package was upgraded, or a server started through `uvx`, `npx` or an interpreter, keeps the same file: run `voice-bridge-sheets` after upgrading it.
- The choices are kept in `authorizations.state.json`, next to the sheets: for each tool, accepted or refused, the declaration, the fingerprint of its program and the commands accepted with their parameters, tools with no sheet included.
- In a voice session, an accepted tool's MCP server is added to the session as `tool-<alias>`, letters and digits between dashes, and allowed whole, so Claude uses it with no prompt and the tool hook lets the main agent call it directly; an accepted `command` made of letters, digits and `._+/-` is allowed to Claude's agents through `Bash`. Nothing is written to your own Claude Code settings: `voice-bridge-claude-settings` generates them for the session.

### Command sheets

A command sheet lists what the bridge may later run on one of your tools by itself, without a turn of Claude's (#130). It is drawn up when the tool is accepted. `voice-bridge-sheets` draws up again the sheet of every accepted tool, or only of those named with `--alias`, says for each where its sheet went and which sources it tried, and asks in the terminal about any new or changed command; a tool that is not accepted is never run:

```bash
uv run voice-bridge-sheets
uv run voice-bridge-sheets --alias VLC --alias chrono
```

No language model takes part: each source reads a description the tool itself publishes in a standard format ([ADR-047](docs/decisions/ADR-047-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md)).

| Source | Reads | Runs the tool only when |
|---|---|---|
| `mcp` | the `tools/list` of the tool's MCP server, with its tools' annotations | its `mcp` server is declared |
| `dbus` | the introspection of every object of the application on the session bus, its methods and properties | never: the application must already be running, and is never started by the request |
| `cobra` | `<program> __complete`, the completion protocol of Go programs built with [cobra](https://cobra.dev) | the program is an ELF binary that holds cobra and its completion command |
| `argcomplete` | the completion of Python programs built with [argcomplete](https://github.com/kislyuk/argcomplete) | the script, or the module a console script runs, carries the `PYTHON_ARGCOMPLETE_OK` mark in its first 1024 bytes, as argcomplete itself requires |

A program is run without a shell, with a fixed argument list, from an empty temporary directory, its input closed, with only `PATH`, `HOME` and a neutral locale in its environment; it is killed with its children past its timeout, and an answer over 1 MiB is refused. Any other program is never run, not even with `--help`.

A sheet is an MCP tool listing, the result of `tools/list`, so any MCP library reads it: each command has a `name`, a `title`, an `inputSchema` and, when the source tells, `annotations` such as `readOnlyHint`. Its `_meta` says how the command is run, under `voice-bridge/action`, and the sheet's own `_meta` gives the alias, the source and every source tried with its outcome. A tool no source describes gets no sheet, and loses the one it had: it has no direct orders, though Claude may still use it.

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

The variables follow the same paths: `VOICE_BRIDGE_MUMBLE__PASSWORD` becomes `VOICE_BRIDGE_TRANSPORT__MUMBLE__PASSWORD`, and `VOICE_BRIDGE_SPEECH__URL`, which the launcher also reads to find Voxtral, becomes `VOICE_BRIDGE_SPEECH_SYNTHESIS__OPENAI__URL`. The launcher already passes the Claude Code process as `VOICE_BRIDGE_ASSISTANT__CLAUDE_CODE__CLAUDE_PID`. For example, with Smart Turn and hold music:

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

The bridge's own settings stay in `config.toml`. The tools keep the environment variables their own documentation gives, which their SDKs read: `scripts/claude-voice.sh` reads them from `~/.config/voice-bridge/environment`, one `KEY=value` per line, `#` for comments, and passes them to the bridge only, not to Claude Code. It installs and starts what they need: the `otel` extra and `opentelemetry-instrument` when an OTLP endpoint is set or an `OTEL_*_EXPORTER` other than `none` is chosen, the `sentry` extra when `SENTRY_DSN` is. Keep the file readable by you only, since a DSN is a secret:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
SENTRY_DSN=https://key@o0.ingest.sentry.io/0
SENTRY_ENVIRONMENT=home
```

### Send the log elsewhere

The `[logging]` section replaces the default log with any setup of Python's [`logging`](https://docs.python.org/3/library/logging.html): loggers pick what is logged and at which level, handlers where it goes, formatters what a line looks like. `version = 1` and `disable_existing_loggers = false` are set for you, so the bridge's loggers, created before the section applies, keep logging. A section `dictConfig` refuses stops the bridge at start with `invalid [logging] section:` and the reason.

To the systemd journal, through the `/dev/log` socket it listens on, with `httpx` quieted, then read it with `journalctl -t voice-bridge -f`:

```toml
[logging.formatters.journal]
format = "%(levelname)s %(name)s %(message)s"

[logging.handlers.journal]
class = "logging.handlers.SysLogHandler"
address = "/dev/log"
formatter = "journal"
"." = { ident = "voice-bridge: " }

[logging.loggers.httpx]
level = "WARNING"

[logging.root]
level = "INFO"
handlers = ["journal"]
```

To a syslog server on the network, a handler with `address = ["logs.example.org", 514]` sends over UDP; add `socktype = "ext://socket.SOCK_STREAM"` for TCP, which connects at start, so an unreachable server stops the bridge. To keep the file as well, add a handler of class `voice_bridge.libraries.rotation.daily.DailyFile`, the default's, with its `filename` and the number of days `kept`, and list both handlers in `root`.

To an OpenTelemetry collector, see below: the log joins the traces and metrics there, and the section's handlers keep writing it.

### Read the traces and metrics

By default, without a container or a collector to run, the bridge writes its traces, metrics and events to `~/.local/state/voice-bridge/telemetry/`, next to the log ([ADR-020](docs/decisions/ADR-020-traces-and-metrics-kept-in-local-files-by-default.md), [ADR-024](docs/decisions/ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)):

- `traces.jsonl`, one trace per turn, as described [below](#export-traces-metrics-and-the-log), written in batches every few seconds and when the bridge stops;
- `metrics.jsonl`, the bridge's metrics, cumulative since the start, written every minute and when the bridge stops; `OTEL_METRIC_EXPORT_INTERVAL`, in milliseconds, changes the pace;
- `logs.jsonl`, the [events](#events) of each utterance forwarded to Claude and each acknowledgement played, as OpenTelemetry log records, written in batches every few seconds and when the bridge stops.

Every line names the run's settings that shape a turn as resource attributes: `voice_bridge.language`, `voice_bridge.hearing.silence`, `voice_bridge.hearing.settle`, `voice_bridge.hearing.smart_turn`, `voice_bridge.hearing.turn_threshold`, `voice_bridge.whisper.model`, `voice_bridge.speech.model`, `voice_bridge.speech.voice`, `voice_bridge.speech.speed`, `voice_bridge.speech.pace`, the method that paces the speech, `atempo`, and `voice_bridge.claude.model` and `voice_bridge.claude.subagent_model`, `default` when unset, so that runs with different settings can be told apart. Exported over OTLP, the resource comes from `opentelemetry-instrument` instead, and `OTEL_RESOURCE_ATTRIBUTES` sets it.

Each line is one export request in the [OTLP JSON encoding](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding), the format of OpenTelemetry's [file exporter](https://opentelemetry.io/docs/specs/otel/protocol/file-exporter/), written by the official [`opentelemetry-exporter-otlp-json-file`](https://pypi.org/project/opentelemetry-exporter-otlp-json-file/). Each file is rotated at midnight, like the log, into a compressed copy named after its day, such as `traces.jsonl.2026-11-14.gz`, and only `telemetry.opentelemetry.retention` days are kept ([Keep the files](#keep-the-files)). The OpenTelemetry Collector's [`otlpjsonfile` receiver](https://github.com/open-telemetry/opentelemetry-collector-contrib/tree/main/receiver/otlpjsonfilereceiver) can replay them into any backend later.

The count and the median of each step, in seconds, over every turn kept:

```bash
zcat -f ~/.local/state/voice-bridge/telemetry/traces.jsonl* | jq -s -r '[.[].resourceSpans[].scopeSpans[].spans[] | {name, s: (((.endTimeUnixNano | tonumber) - (.startTimeUnixNano | tonumber)) / 1e9)}] | group_by(.name)[] | (map(.s) | sort) as $d | "\(.[0].name)\t\($d | length)\t\($d[($d | length) / 2 | floor])"'
```

The median response latency, the wait you hear:

```bash
zcat -f ~/.local/state/voice-bridge/telemetry/traces.jsonl* | jq -s '[.[].resourceSpans[].scopeSpans[].spans[] | select(.name == "turn") | .attributes[] | select(.key == "response.latency") | .value.doubleValue] | sort | .[length / 2 | floor]'
```

What was said, what the bridge understood and how it acknowledged it, one line each, oldest first:

```bash
zcat -f $(ls -tr ~/.local/state/voice-bridge/telemetry/logs.jsonl*) | jq -r '.resourceLogs[].scopeLogs[].logRecords[] | select(.eventName == "voice_bridge.utterance.forwarded") | (.attributes | map({(.key): .value}) | add) as $a | [$a["voice_bridge.utterance.text"].stringValue, ($a["voice_bridge.route.name"].stringValue // $a["voice_bridge.route.fallback"].stringValue // "-"), ($a["voice_bridge.acknowledgement.sentence"].stringValue // "-")] | @tsv'
```

`OTEL_SDK_DISABLED=true`, the SDK's standard switch, in the [tools' environment file](#one-tool-per-signal) turns the files off; the bridge still creates them, empty.

#### Events

Each utterance forwarded to Claude, and each acknowledgement played, is one [OpenTelemetry log record](https://opentelemetry.io/docs/specs/otel/logs/data-model/) named by its `eventName`, at `INFO`, timed by its `timeUnixNano`. The bridge only reports them; reading them, to build a corpus of what was said or to tune the routes, is left to tools outside it.

- `voice_bridge.utterance.forwarded`, when the words reach Claude: `voice_bridge.utterance.text`, the transcription, pieces said with pauses joined; `voice_bridge.utterance.interrupted`, whether they cut Claude's voice; `voice_bridge.voice.end_time_unix_nano`, the end of the last voice; `voice_bridge.route.name`, the route taken, left out when none is; `voice_bridge.route.fallback`, when no route is taken, the pool the acknowledgement came from instead, `neutral` or `neutral_question`; `voice_bridge.route.ranking`, the three closest routes, closest first, each a `route` and its cosine `score`; `voice_bridge.acknowledgement.sentence`, the acknowledgement played after the words, left out when none is.
- `voice_bridge.acknowledgement.played`, when an acknowledgement is played: `voice_bridge.acknowledgement.sentence` and the `voice_bridge.utterance.text` it answers.

These files hold what you said, word for word. They stay on the machine, in the XDG state directory, which backups usually leave out, unless you back it up yourself; `telemetry.opentelemetry.retention` bounds how long they are kept. With an OTLP endpoint set, the events go to the collector with the traces, and with them your words.

### Keep the files

The log and the files of `telemetry.opentelemetry.directory` are rotated each day at midnight, local time, by the standard library's [`TimedRotatingFileHandler`](https://docs.python.org/3/library/logging.handlers.html#timedrotatingfilehandler): the day's file is compressed with gzip into a copy named after its day, and a new file starts ([ADR-024](docs/decisions/ADR-024-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)). A bridge stopped at midnight rotates at its first line of the next day it runs. `zcat -f` reads the compressed copies and the current file alike.

`log_retention` and `telemetry.opentelemetry.retention` set how many compressed days are kept, 30 by default: at each rotation, the oldest beyond that number are deleted. The count is of days the bridge ran, not of calendar days, so a bridge left unused for a week keeps its last 30 days of use. To keep everything, ask for it in words, since nothing then bounds the disk taken:

```toml
log_retention = "forever"

[telemetry.opentelemetry]
retention = "forever"
```

### Export traces, metrics and the log

Nothing leaves the machine by default. With the `otel` extra installed and an OTLP endpoint set, the bridge exports instead of writing the files, to the collector of your choice:

- **one trace per turn**: a `turn` span from the end of your voice until your next words reach Claude, with a span for each step: `end of turn`, from the end of your voice until the bridge judges your sentence finished, then `transcription` by Whisper, for each piece of what you said, `settle` before your words are pushed, `claude` until its first reply, for each sentence its `first audio`, until the first piece of its voice, then its `synthesis` or `failed synthesis`, until the whole voice arrived or failed, both with the sentence's `rank` in the turn, from 0 for the first, and its length in `characters`, the synthesis with its `audio.duration` in seconds once some voice arrived, and each `playback`, from the first piece of a sentence to the end of its voice, cut where you interrupted; the turn tells whether it was `interrupted` and, once Claude's voice played, its `response.latency`, in seconds from the end of your last voice to the first sound of the reply, acknowledgements aside;
- **metrics**: `voice_bridge.turn.duration` and `voice_bridge.step.duration` by step, in seconds; `voice_bridge.response.latency`, the same response latency as the turns'; `voice_bridge.events`, the interruptions and the sounds dismissed as too short; `voice_bridge.audio.stall.duration`, the gaps in your audio reaching the bridge;
- **the process and the machine**: memory, CPU, threads, open files, garbage collection, and the machine's CPU, memory, disks and network, from OpenTelemetry's [system metrics instrumentation](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/system_metrics/system_metrics.html);
- **the [events](#events)** of each utterance forwarded and each acknowledgement played, as OTLP logs, so `OTEL_LOGS_EXPORTER=none` drops them too;
- **the log**, alongside the handlers of `[logging]` or the default log, which keep writing.

The bridge exports only when `OTEL_EXPORTER_OTLP_ENDPOINT`, or `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` or `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, is set, or when `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER` or `OTEL_LOGS_EXPORTER` names an exporter other than `none` ([ADR-013](docs/decisions/ADR-013-telemetry-behind-a-port-and-the-otel-extra.md)); it then writes no file. The SDK, the exporters and the log handler come from [zero-code instrumentation](https://opentelemetry.io/docs/zero-code/python/): with an endpoint in the [tools' environment file](#one-tool-per-signal), `scripts/claude-voice.sh` starts the bridge under `opentelemetry-instrument`, with `OTEL_SERVICE_NAME=voice-bridge` unless the file sets another.

For Prometheus to scrape the metrics without a collector, choose its exporter and turn off the signals with nowhere to go, since `opentelemetry-instrument` otherwise sends them over OTLP to `localhost:4317`; `OTEL_EXPORTER_PROMETHEUS_HOST` and `OTEL_EXPORTER_PROMETHEUS_PORT` move the endpoint:

```bash
OTEL_METRICS_EXPORTER=prometheus
OTEL_TRACES_EXPORTER=none
OTEL_LOGS_EXPORTER=none
```

### Report errors to Sentry

An error nobody expected stops the bridge, and is first written to the log with its traceback, as `stopped on an unexpected error`, so it reaches every handler of `[logging]`. With the `sentry` extra installed and `SENTRY_DSN` set, the [Sentry SDK](https://docs.sentry.io/platforms/python/) also sends every line logged at `ERROR` or above, with its traceback, as a Sentry event; `SENTRY_ENVIRONMENT` and `SENTRY_RELEASE` are read as usual.

A crash outside Python, in Whisper's CTranslate2, ONNX Runtime or the CUDA driver, raises no exception: [`faulthandler`](https://docs.python.org/3/library/faulthandler.html) writes the stack of every thread to `voice-bridge.crash`, next to the log, and the next start logs it at `ERROR` as `the previous run crashed outside Python`, so it reaches the log's handlers and Sentry too; the rehearsal and the recorder have their own `.crash` files.

A bridge frozen without crashing is caught too: a task re-arms `faulthandler.dump_traceback_later` several times per `hang_after`, so a loop that stops turning for longer gets the stack of every thread written to the `.crash` file without being stopped, and logged at `WARNING` as `the bridge was blocked for over … s` once it resumes.

Nothing said reaches Sentry: the bridge turns off breadcrumbs, which would carry the lines logged before the error, transcripts and replies included, and the local variables of the traceback's frames.

### Add a language

The bridge speaks Arabic, Dutch, English, French, German, Hindi, Italian, Portuguese and Spanish, the nine languages Voxtral has voices for. Each one is two files in [`languages/`](src/voice_bridge/configuration/languages), named after its ISO 639-1 code:

- `<code>.toml`: the ISO 639-1 code given to the speech recognizer, the default voice, the tool descriptions, the Whisper hallucinations to drop, the words of approval that do not cut the bridge, and the fourteen routes with their examples, acknowledgements and the thresholds of the stop, presence and end routes; the presence route, marked `greets`, also gives the greeting, one of its sentences drawn at each start; the presence, thanks and compliment routes, marked `answers`, bring no hold music, since their acknowledgement fully answers them. A test asks for at least 15 examples per route, and for the same routes, in the same order, as French.
- `<code>.md`: the instructions Claude is given, when the user has no `assistant.claude_code.instructions_file`.

To add one:

1. Add its code to `Language` in [`settings.py`](src/voice_bridge/configuration/settings.py) and to `LANGUAGES` in `tests/configuration/test_language.py`.
2. Copy `en.toml` and `en.md` to `<code>.toml` and `<code>.md` and translate them; write the acknowledgements as a speaker of the language would say them, following the principles of [ADR-025](docs/decisions/ADR-025-the-acknowledgements-follow-a-reviewed-set-of-principles.md), rather than word for word.
3. Add `tests/configuration/test_language_<code>.py`, after the other ones, with real sentences of that language for the routes and for words about stopping that must not stop.
4. Add `<code>.toml`, `<code>.md` and `*_<code>.py` to `[tool.typos.type.localized]` in `pyproject.toml`, so typos checks their names but not their content.
5. Try it with someone who speaks it, read the `understood '…' as <route> (<score>)` lines, and adjust the examples and the route thresholds.

Sentences are cut on Western punctuation, the Arabic question mark, the Devanagari full stop and the CJK marks, so Chinese and Japanese replies are already voiced one sentence at a time. A language Voxtral does not voice needs another speech server with the OpenAI speech API, such as [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI): point `speech_synthesis.openai.url`, `speech_synthesis.openai.model` and `speech_synthesis.openai.voice` at it, and set `speech_synthesis.openai.health` to its health route, or leave it empty if it has none.

### The server certificate

The bridge trusts one certificate only: the server's, pinned like a known SSH host. It refuses anything older than TLS 1.2, and skips the host name check that a self-signed Murmur certificate cannot pass. Export the certificate once, and again whenever the server generates a new one:

```bash
openssl s_client -connect voice.example.org:64738 </dev/null 2>/dev/null \
  | openssl x509 -outform PEM > ~/.config/voice-bridge/server.pem
```

### The speaker's certificate

A Mumble user name proves nothing: anyone with the server password can take it. The bridge only listens to the client certificate your Mumble app holds. To find its hash, start the bridge with any value, connect from your phone and say something: the bridge ignores you and logs the hash to copy into `transport.mumble.speaker_certificate_hash`.

```
ignored a transmission from 'you', certificate hash 6f0b58787b96ff978ba512c74a1c3ca4aabab441
```

## Run

From the folder you want Claude Code to work in:

```bash
~/path/to/voice-bridge/scripts/claude-voice.sh
```

The launcher first asks in the terminal about each declared tool neither accepted nor refused, as [Authorize your tools](#authorize-your-tools) says. It then starts Voxtral when it is not running and waits until it is ready, about two minutes, longer the first time while the model downloads: the console says so, and Claude Code, and with it the bridge, starts only once Voxtral's health answers. If Voxtral is not ready within ten minutes, the launcher stops and points to `scripts/voxtral.sh logs` ([ADR-042](docs/decisions/ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md)). It then starts Claude Code with the `voice` channel, the MCP servers of the accepted tools and the hooks, which `voice-bridge-claude-settings` registers with the socket, stop flag, language and log file read from the config at launch, along with the models of `assistant.claude_code.model` and `assistant.claude_code.subagent_model` when they are set, and the allow rules of the accepted tools: the hooks never read the config themselves, so that editing it under a running session cannot break them, and a change of these settings reaches them at the next launch. Arguments go to Claude Code, so `--resume <session>` works.

1. **Accept the warning.** Claude Code shows a full-screen warning about development channels at every start: choose *I am using this for local development*. Below the banner, `Channels (experimental) messages from server:voice` confirms the channel is registered.
2. **Connect from the phone.** Once Whisper is loaded and Voxtral answers, you hear the greeting, one of the presence acknowledgements such as « Je suis là. », and the bridge's user appears in the channel.
3. **Optionally, turn on Remote Control** with `/remote-control`. The voice does not need it, but it lets you see the session and answer permission prompts from the Claude app; without it, Claude waits silently when it needs a permission.

While it runs:

- Wear headphones: otherwise the microphone hears Claude, and its voice cuts itself off each time it comes back. The bridge drops these words rather than sending them to Claude, but the reply still stops and then resumes its sentence from the start.
- Keep the machine awake; a laptop closing its lid goes to sleep.
- Run one voice session at a time: two bridges with the same name on the server push each other off.

To stop, leave Claude Code with `/exit`, then free the GPU from Voxtral:

```bash
scripts/voxtral.sh stop
```

`scripts/voxtral.sh` also takes `start`, `status` and `logs`; it runs Voxtral with [vLLM](https://docs.vllm.ai) as a systemd user unit, which is active only once Voxtral's health answers, so `start` returns when the voice is ready, or fails after ten minutes.

## Diagnose

The log tells every step of a turn, timestamped to the millisecond: what was heard with Whisper's scores per segment, each end-of-turn decision of Smart Turn with its probability and the time it saved, what was forwarded to Claude, which acknowledgement was played, when its reply arrived, how long each sentence took to its first audio and to its whole voice, when playback started, which synthesis an interruption cancelled, how fast an interruption stopped it, every stall of more than 100 ms in the audio reaching the bridge with how much audio arrived in the 200 ms after it, about 1x real time after a pause of the client and well above after a network stall, and every user joining, leaving or changing channel on the Mumble server with their session, the speaker marked as such: a disconnection and a reconnection of the speaker leave two lines, the second with a new session. A connection of the bridge that drops logs `disconnected from the transport` with its reason, and `reconnected to the transport` once it is back.

```bash
tail -f ~/.local/state/voice-bridge/log/voice-bridge.log
```

Two more commands help test the voice path without Claude:

- `scripts/with-cuda.sh uv run voice-bridge-rehearsal` joins the server as `rehearsal` and repeats everything you say: hearing, transcription, synthesis and interruptions, without a Claude Code session.
- `uv run voice-bridge-recorder` joins as `recorder` and records the bridge's voice as the server sends it: one WAV per answer in `~/.local/state/voice-bridge/log/recordings/`, and for each one its length, packets, lost audio and longest gap in `recorder.log`. A recording that is complete while the phone heard gaps puts the loss between the server and the phone.

| Symptom | Where to look |
|---|---|
| No greeting | `scripts/voxtral.sh status`, then the log |
| The launcher waits for Voxtral, then stops | `scripts/voxtral.sh logs`: the unit failed or its health did not answer within ten minutes |
| The bridge says it has lost its voice | `the voice is lost` in the log: the speech server stopped answering during the session, often because Voxtral restarted. The sentences asked meanwhile are lost, and Claude's next replies are refused with `not said` until Voxtral's health answers again; `scripts/voxtral.sh status` tells whether it is coming back |
| The wrong acknowledgement, or a stop missed or wrongly taken | Lines `understood '…' as <route> (<score>)`: add the sentence to the right route's examples in the language's TOML file in [`languages/`](src/voice_bridge/configuration/languages), or adjust `understanding.threshold` and the thresholds of the stop, presence and end routes |
| Claude's tools are refused after a stop | `stop asked` and `stop lifted` in the log: any sentence that does not ask to stop lifts it |
| Claude says it cannot edit, write or run a command itself | Expected in a session started by `scripts/claude-voice.sh`: `voice-bridge-tool-hook` refuses the main agent its working tools, and Claude should hand the task to a background agent. To run it once by hand: `echo '{"tool_name": "Bash"}' \| uv run voice-bridge-tool-hook` prints the refusal, and the same input with an `"agent_id"` prints nothing |
| Claude does not know one of your tools, or asks for a permission to use it | The tool is not accepted, or was accepted as declared another way: its `decision` and `declaration` are in `authorizations.state.json`, next to the sheets. `uv run voice-bridge-authorize --alias <alias>` asks about it again; the next launch adds its server, `tool-<alias>`, which `/mcp` lists in the session. A tool with only a `command` has no MCP server, so Claude is not told about it |
| No acknowledgement after you speak | `acknowledgements ready` in the log: until Voxtral has voiced them, the bridge has none to play |
| `server:voice · no MCP server configured with that name` | The session was not started with `scripts/claude-voice.sh` |
| The bridge hears you but Claude never answers | `/mcp` in the session, then the log for `forwarded` lines |
| Nothing you say appears in the log | Look for `ignored a transmission`: the certificate hash differs from `transport.mumble.speaker_certificate_hash` |
| `certificate verify failed` | The server has a new certificate: export it again |
| A slow turn, without knowing which step took the time | The turn's trace in `traces.jsonl` shows each step, and the [median of each step](#read-the-traces-and-metrics) over all turns; with [telemetry exported](#export-traces-metrics-and-the-log), the same trace in your backend. The log's timing lines tell the same, one by one |
| Claude's voice or your audio stutters, with no stall in the log | Short freezes of the event loop: add `PYTHONASYNCIODEBUG=1` to `~/.config/voice-bridge/environment` for a session, and asyncio's [debug mode](https://docs.python.org/3/library/asyncio-dev.html#debug-mode) logs every step that held the loop more than 0.1 s, the length of five audio frames, as `Executing … took … seconds`; it slows everything a little, so remove it afterwards |
| The bridge went silent but still runs | `the bridge was blocked for over … s` in the log, with the stack of every thread at the moment it froze |
| The bridge stopped, and Claude Code lost the `voice` channel | `stopped on an unexpected error` in the log, with its traceback; with `SENTRY_DSN` set, the same error in Sentry. Nothing in the log: a crash outside Python, written to `voice-bridge.crash` and logged at the next start |
| The bridge says that Claude does not answer | The session waits on its screen, most often for the warning about development channels that every launch shows: answer it, or open the session with `/remote-control` from the Claude app. The words said meanwhile reach Claude once it is confirmed. No `Claude Code is busy` line at all after that: the hooks fail, see the board's row below |
| No hold music while Claude works, or music that never stops | Lines `Claude Code is busy` and `Claude Code is idle` in the log; none at all: the session was not started with `scripts/claude-voice.sh`, which registers the hooks. Music after an Escape lasts until you speak |
| No count of the tasks in progress when two or more agents are at work | Lines `agent … started` and `agent … finished` in the log; none at all: the session was not started with `scripts/claude-voice.sh`. Then `announced '…'`, or `no announcement ready`: until `announcements ready` is logged, Voxtral has not voiced them. An agent whose start the bridge did not see, such as one started before the bridge, is counted only once a stop lists it among the background tasks. One agent at work, or none, is never announced, on purpose |
| Claude says the board is not reliable | `board read while unreliable since …` and `no news from Claude Code's hooks from … to …` in the log. Then the hooks' own lines: `the activity hook could not tell the bridge that …` when the socket was not there, `the activity hook failed` or `the tool hook failed` with a traceback. None of them: the hook failed before Python started, for example an entry point missing from the checkout it runs from; Claude Code keeps the error in the session's transcript, and `echo '{"hook_event_name": "Nothing"}' \| uv run voice-bridge-activity-hook` shows it. The board is reliable again at the next stop that lists the tasks |
| Claude cannot say what runs | `board read by Claude` in the log: without it, Claude did not call the `board` tool; `/mcp` lists it among the `voice` tools |
| The board gives no latest action for an agent at work | Lines `agent … did '…'` in the log, one per tool call of an agent; none at all: the session was started by a launcher older than the `PreToolUse` registration of the activity hook, so relaunch `scripts/claude-voice.sh`. An agent that has called no tool yet has an empty `last_action` |
| Claude cannot play an audio file | `play refused: …` in the log gives the reason, such as a file outside `clips.source.folder.directories`; `clip received from Claude` shows it was accepted, and `voice in … s` with the clip's name that it was played; `clip no longer played: …` means the file was refused when its turn came, and `clip cut short: …` that FFmpeg failed in the middle of it |
| Claude's voice cuts itself off | Lines `interrupted` with no one speaking: use headphones, or raise `voice_activity.volume_threshold`. Lines `dropped '…', the bridge's own words heard back` show the echo reached the microphone |
| Words of yours never reach Claude | A line `dropped '…', the bridge's own words heard back` with your words: they repeated a sentence the bridge had just said; raise `echo_filter.likeness` or `echo_filter.fewest_words`, or set `echo_filter.adapter` to `none` with headphones |
| Acknowledgements play, but no reply is ever voiced | `no voice for …` in the log, with the error: the speech server refuses to stream raw PCM ([ADR-029](docs/decisions/ADR-029-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)) |
| A reply's sentences are skipped one after the other, each after a few seconds of silence | `no voice for …` in the log, with `ConnectTimeout` when the speech server did not accept the connection within `speech_synthesis.openai.connect_timeout`, or `TimeoutError` when its first audio did not come within `speech_synthesis.openai.first_audio_timeout`: check that the server runs and is reachable |
| Gaps inside a sentence of Claude's | `playback starts` logged more than once within the sentence: its voice arrived slower than it played, so compare its `first audio in` and `voice in … s for … s of speech` lines |
| Claude answers half a sentence, or its acknowledgement plays while you are still thinking | Lines `joined N pieces said with pauses` show the pauses `end_of_turn.settle` already covered; a `forwarded` line followed within seconds by words that continue it calls for a longer `end_of_turn.settle` |
| With `smart_turn` as `end_of_turn.adapter`, sentences are cut while you pause mid-thought | Lines `turn finished (p=…)` before the cut: raise `end_of_turn.smart_turn.turn_threshold` or `end_of_turn.smart_turn.short_pause`; lines `turn not finished (p=…)` before the cut: raise `end_of_turn.smart_turn.unfinished_silence`; `end of turn judged in … ms` tells what each decision costs |
| The sound of a program does not reach the call | `capturing the tools' sound from …` at start; `the tools' sound cannot be captured` means `pw-record` was not found, and `the capture of the tools' sound ended with code …` gives PipeWire's reason, such as a `tool_sound.pipewire.target` that does not exist. Then check that the program plays to the `voice-bridge` output: `pw-link -l` lists what is linked to it |
| A program's sound stays low | It comes back only once nobody has spoken for `tool_sound.quiet`. Lines `dismissed a sound of …` while you are silent show that the microphone hears something, often the loudspeakers playing that sound: use a headset |
| An invented sentence arrives, such as "Thank you." | Read its scores in the log; known Whisper hallucinations are filtered per language, as listed in its TOML file in [`languages/`](src/voice_bridge/configuration/languages) |

## Architecture

Inside the bridge, one task per stage passes events along; turn taking decides, the others carry out:

```mermaid
flowchart LR
    mumble["Mumble server"]
    subgraph bridge["voice-bridge"]
        transport["Transport<br/>Mumble: pinned certificate, one speaker,<br/>reconnection"]
        player["Player<br/>mixes the voice, the hold music and the tools' sound,<br/>ducks the tools' sound, keeps what was sent"]
        relay["Tools' sound<br/>pw-record, whole samples, no silence"]
        ears["Ears<br/>loudness, Silero VAD,<br/>Smart Turn"]
        whisper["Transcription<br/>faster-whisper"]
        turns["Turn taking<br/>pure state machine"]
        understanding["Understanding<br/>MiniLM routes, stop flag"]
        channel["Channel<br/>MCP server"]
        board["Work board<br/>agents at work and finished"]
        mouth["Voice<br/>sentences for the ear"]
        telemetry["Telemetry<br/>OpenTelemetry"]
    end
    claude["Claude Code"]
    voxtral["Voxtral"]
    files["traces.jsonl, metrics.jsonl, logs.jsonl<br/>by default"]
    collector["OTLP collector<br/>when an endpoint is set"]

    mumble -->|"speaker's audio"| transport -->|"frames at the transport's rate"| ears
    ears -->|"utterance"| whisper
    ears -->|"voice detected"| turns
    ears -->|"voice started, sentence ended"| player
    output["voice-bridge output<br/>PipeWire"] -->|"raw PCM"| relay -->|"tools layer"| player
    relay -->|"tools sounded"| turns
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
    turns -.->|"turns, counts"| telemetry
    transport -.->|"stalls"| telemetry
    telemetry -.->|"OTLP JSON Lines"| files
    telemetry -.->|"OTLP"| collector
```

The code is split into features, on top of shared libraries; entry points only wire them together. The conversation reaches Claude Code through an assistant port shaped like the [Agent Client Protocol](https://agentclientprotocol.com) ([ADR-037](docs/decisions/ADR-037-the-assistant-is-reached-through-a-port-shaped-like-acp.md)). Everything the bridge sends goes through one player, which mixes its layers as the transport pulls each frame and keeps that frame, timed, as the reference for echo cancellation ([ADR-038](docs/decisions/ADR-038-the-transport-pulls-what-it-sends-from-one-player.md)).

```
src/voice_bridge/
  features/
    hearing/       detect utterances, transcribe, filter hallucinations and the bridge's own sentences heard back (Silero, Whisper, RapidFuzz)
    speaking/      sentences written for the ear, acknowledgements, counts of tasks in progress, synthesis (OpenAI speech API, Voxtral by default) and the post-processing of its voice (FFmpeg's atempo through PyAV), clips Claude plays, the player that mixes all the bridge sends and ducks the sound of the user's tools under every voice, the relay of that sound from an output the bridge creates (PipeWire's pw-record), the audio source port that the clips and the hold music share and its adapters: a file and a folder, with audio files decoded frame by frame by FFmpeg through PyAV
    conversation/  turn taking, interruptions, turn traces and events, the board of agents, the assistant port shaped like ACP and its adapters: Claude Code (MCP channel, hooks, delegation by the main agent) and the rehearsal's echo
    understanding/ routes by meaning for acknowledgements and stops (MiniLM on ONNX Runtime)
    recording/     the diagnostic recorder, which keeps its takes as WAV files
    transport/     the transport port: audio in at the transport's rate and out pulled from the player, the speaker's frames, stalls and reconnections; Mumble its first adapter, with the pinned connection and the speaker's certificate (pymumble-rev)
    control/       your tools: accepted or refused in the terminal before the session, and their command sheets, drawn up from their MCP server, their D-Bus introspection (dbus-fast), or the completion of cobra and argcomplete programs
  libraries/
    audio/         PCM and WAV with numpy and soxr
    claude_code/   the input and the refusal of Claude Code's PreToolUse hook, the settings that register the hooks, choose the models and allow the accepted tools, and the MCP configuration of their servers
    rotation/      files rotated daily into gzip copies, kept a number of days (logging's TimedRotatingFileHandler)
  configuration/   settings (pydantic-settings), languages, default instructions
  entrypoints/     voice-bridge-channel, voice-bridge-rehearsal, voice-bridge-recorder, voice-bridge-tool-hook, voice-bridge-activity-hook, voice-bridge-claude-settings, voice-bridge-authorize, voice-bridge-sheets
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

Turn taking is a pure state machine, `step(state, event) -> (state, commands)`, in [`turn_taking.py`](src/voice_bridge/features/conversation/domain/turn_taking.py). Its rules are written as Gherkin scenarios in [`turn_taking.feature`](tests/features/conversation/domain/turn_taking.feature), run by [pytest-bdd](https://pytest-bdd.readthedocs.io). Seven rules govern the imports:

1. Features never import each other; only the entry points assemble them.
2. An ability never imports another ability.
3. A feature's `domain` and `implementation` never import an ability.
4. A feature's `domain` imports only the standard library and the language extensions listed in `LANGUAGE_EXTENSIONS`, none today.
5. An ability's `domain` imports only what rule 4 allows, plus its feature's `domain`.
6. An ability's `implementation` imports only its own ability, its feature's `domain` and `implementation`, `voice_bridge.libraries` and outside packages.
7. Only entry points import an ability's `implementation`; a feature's `implementation` is also imported by the implementations of its abilities.

[import-linter](https://import-linter.readthedocs.io) contracts in [`pyproject.toml`](pyproject.toml) check rules 1, 2, 3 and 7, and keep libraries below features; the allow lists of rules 4, 5 and 6 are checked by [`tests/architecture`](tests/architecture) on the import graph built by [grimp](https://grimp.readthedocs.io). No `__init__.py` re-exports an ability: entry points import each ability's module directly.

Inside an ability's `implementation`, the module named after the ability is its shell, and the others are its adapters. Rule 6 is narrowed by [ADR-052](docs/decisions/ADR-052-only-the-adapters-that-declare-a-tool-import-it.md): a shell imports only its domains, the pure audio computations `pcm` and `wav`, and anyio; each outside engine, such as faster-whisper, ONNX Runtime or PyAV, is imported only by the adapters that declare it in its contract; numpy and soxr only by `libraries/audio` and adapters; the Claude Code library only by its adapter. A model's identifiers come from the settings, and each test file is named after the source file it exercises. An exception is one line next to the rule it relaxes, and fails once it is no longer needed.

The diagram of the dependencies between these parts is drawn from the imports, never committed, so it cannot fall out of date:

```bash
uv run pydeps src/voice_bridge
```

It writes `docs/architecture.svg`.

The decisions behind this design, and the alternatives they set aside, are recorded in [`docs/decisions/`](docs/decisions).

## Develop

```bash
uv sync
uv run prek install
```

[prek](https://prek.j178.dev) then checks every commit with Ruff, basedpyright in its strictest mode, the import-linter contracts, deptry, the lockfile, ShellCheck, gitleaks and the spelling with typos; the hygiene of every text file (final newline, trailing whitespace, merge conflict markers, large files, TOML and YAML syntax) with pre-commit-hooks, `pyproject.toml` with validate-pyproject, and the workflows with actionlint and zizmor; every commit message against [Conventional Commits](https://www.conventionalcommits.org) with commitizen; and, before every push, the same checks again with the tests, with full branch coverage and a time limit, and the dependencies with `uv audit` ([ADR-017](docs/decisions/ADR-017-the-test-suite-runs-on-push-not-on-commit.md)). The CI runs them all on every pull request and on `main`.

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
- Without headphones, the bridge's own voice coming back still cuts the reply, which resumes its sentence from the start: the echo is recognised in the words, after the voice was already detected. Only echo cancellation on the audio would keep the voice from being detected (#35).
- Interrupting Claude cuts its voice, not its task; asking it to stop refuses its next tools, not the one already running.
- In a session started by the launcher, Claude never works by itself, even on a typed request; start Claude Code without the launcher for that.
- Only your words cut an acknowledgement or an announcement, once transcribed, so a short one is often over by then; a word of approval transcribed wrong, such as « oui » heard as « non », cuts the voice. The routes read only the words: about a third of real sentences got another kind than a person would pick in the measurements of [ADR-010](docs/decisions/ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md), and a sentence that quotes or denies a stop, such as « je n'ai pas dit stop », comes close to the stop route.
- The sound of your programs is only lowered under the voices: nothing pauses it at zero, nothing tells a track from a live stream, until the direct orders of #130. A program must be pointed at the bridge's output; the bridge moves no stream.
- Voice reaches the bridge over TCP only, the one transport pymumble-rev implements, so a lossy mobile link can delay it.
- Channels are a Claude Code research preview: the bridge serves them on the MCP handshake protocol, since Claude Code does not deliver channel messages on the 2026-07-28 protocol.
- A speech server that restarts during a session loses the sentences asked while it was down: the bridge warns once and refuses Claude's new replies until it answers, but it does not keep them to say later ([ADR-042](docs/decisions/ADR-042-the-launcher-waits-for-the-voice-before-starting-the-bridge.md)).
- Command sheets are drawn up but not used yet: the bridge does not run direct orders, and a sheet comes only from MCP, D-Bus, cobra or argcomplete; OpenAPI, click, clap, other completions, man pages and `--help` are not read.
- An accepted tool with only a `command` is allowed to Claude's agents, but nothing tells Claude it exists; one with only a `dbus` name is not reachable by Claude until #129. A new version is noticed only when its program's own file changes.
- Voxtral's licence, [CC BY-NC 4.0](https://huggingface.co/mistralai/Voxtral-4B-TTS-2603), forbids commercial use.

## License

[MIT](LICENSE)
