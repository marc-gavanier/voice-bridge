import logging
import math
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

import anyio

from voice_bridge.configuration.log_config import kept_days
from voice_bridge.configuration.settings import (
    FileSourceSettings,
    FolderSourceSettings,
    NoEchoFilterSettings,
    NoToolSoundSettings,
    PipeWireToolSoundSettings,
    RapidfuzzEchoFilterSettings,
    SilenceEndOfTurnSettings,
    SmartTurnEndOfTurnSettings,
    StreamSourceSettings,
    SubsonicSettings,
    SubsonicSourceSettings,
)
from voice_bridge.configuration.telemetry import run_attributes
from voice_bridge.entrypoints.recording import chosen_recording
from voice_bridge.entrypoints.telemetry import ChosenTelemetry, chosen_telemetry
from voice_bridge.features.control.abilities.take_orders.implementation.session_bus import take_orders
from voice_bridge.features.conversation.abilities.hold_conversation.domain.assistant import AgentMessageChunk
from voice_bridge.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from voice_bridge.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from voice_bridge.features.conversation.domain.turn_taking import (
    Asked,
    CutAsked,
    Event,
    NotificationAsked,
    Reconfigured,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    ToolsSounded,
    Transcribed,
    VoiceDetected,
)
from voice_bridge.features.conversation.domain.turn_trace import AudioStalled, Understood
from voice_bridge.features.hearing.abilities.listen.domain.heard import (
    Heard,
    Speaking,
    Turn,
    TurnChecked,
    Utterance,
    VoiceStarted,
)
from voice_bridge.features.hearing.abilities.listen.domain.voicing import Voicing
from voice_bridge.features.hearing.abilities.listen.implementation.listen import Ears, Tuning, listen
from voice_bridge.features.hearing.abilities.listen.implementation.silero import SileroDetector, load_silero
from voice_bridge.features.hearing.abilities.listen.implementation.smart_turn import completion, load_session
from voice_bridge.features.hearing.abilities.transcribe.domain.own_words import EchoRules
from voice_bridge.features.hearing.abilities.transcribe.implementation.rapidfuzz_likeness import RapidfuzzLikeness
from voice_bridge.features.hearing.abilities.transcribe.implementation.recent_sayings import RecentSayings
from voice_bridge.features.hearing.abilities.transcribe.implementation.transcribe import (
    Transcription,
    transcribe_utterances,
)
from voice_bridge.features.hearing.abilities.transcribe.implementation.unfiltered import Unfiltered
from voice_bridge.features.hearing.abilities.transcribe.implementation.whisper import load_whisper
from voice_bridge.features.hearing.domain.approval import approves
from voice_bridge.features.hearing.domain.noise import Hallucinations
from voice_bridge.features.hearing.domain.utterance import Dismissed, UtteranceRules
from voice_bridge.features.speaking.abilities.acknowledge.domain.candidates import fallback, pool_of
from voice_bridge.features.speaking.abilities.acknowledge.implementation.acknowledge import (
    Clips,
    record_acknowledgements,
)
from voice_bridge.features.speaking.abilities.acknowledge.implementation.clip_cache import CachedVoice
from voice_bridge.features.speaking.abilities.announce.domain.wording import Wording
from voice_bridge.features.speaking.abilities.announce.implementation.announce import (
    Announcements,
    record_announcements,
)
from voice_bridge.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
from voice_bridge.features.speaking.abilities.mix.domain.ducking import DuckingRules, unducked
from voice_bridge.features.speaking.abilities.mix.domain.mixing import Layer, Mix, empty_mix
from voice_bridge.features.speaking.abilities.mix.implementation.player import Channel, Player
from voice_bridge.features.speaking.abilities.play_clip.implementation.clip_file import ClipStream
from voice_bridge.features.speaking.abilities.relay_tools.implementation.pipewire import PipeWireCapture
from voice_bridge.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools
from voice_bridge.features.speaking.abilities.speak.implementation.ffmpeg_effects import METHOD as PACE_METHOD
from voice_bridge.features.speaking.abilities.speak.implementation.ffmpeg_effects import FfmpegEffects
from voice_bridge.features.speaking.abilities.speak.implementation.openai_speech import SpeechSetup, openai_speech
from voice_bridge.features.speaking.abilities.speak.implementation.speak import (
    sentences_of,
    voice_of,
    voice_streamed,
)
from voice_bridge.features.speaking.domain.subsonic import random_songs_query, transcoding_query
from voice_bridge.features.speaking.implementation.audio_file import AudioFile
from voice_bridge.features.speaking.implementation.audio_folder import AudioFolder
from voice_bridge.features.speaking.implementation.audio_stream import AudioStream
from voice_bridge.features.speaking.implementation.pyav_decoder import StreamDecoder, decode_audio
from voice_bridge.features.speaking.implementation.subsonic_library import SubsonicLibrary, subsonic_client
from voice_bridge.features.transport.abilities.carry.domain.received import Frame
from voice_bridge.features.transport.abilities.carry.implementation.carry import carry, with_pauses
from voice_bridge.features.understanding.abilities.understand.implementation.embeddings import load_encoder, router
from voice_bridge.features.understanding.abilities.understand.implementation.stop_file import StopFile
from voice_bridge.features.understanding.abilities.understand.implementation.understand import Understanding, follow
from voice_bridge.features.understanding.domain.meaning import Route
from voice_bridge.libraries.audio.pcm import SAMPLE_BYTES

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterable, Callable

    from anyio.abc import ObjectReceiveStream, ObjectSendStream
    from anyio.streams.memory import MemoryObjectSendStream

    from voice_bridge.configuration.language import LanguagePack
    from voice_bridge.configuration.settings import (
        AudioSourceSettings,
        LocalControlSettings,
        Settings,
        SmartTurnSettings,
        ToolSoundSettings,
    )
    from voice_bridge.features.control.abilities.take_orders.domain.orders import Notification
    from voice_bridge.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
    from voice_bridge.features.conversation.abilities.hold_conversation.domain.ports import (
        Assistant,
        Interpreter,
        Telemetry,
    )
    from voice_bridge.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from voice_bridge.features.speaking.domain.ports import AudioSource
    from voice_bridge.features.transport.abilities.carry.domain.ports import Transport
    from voice_bridge.features.understanding.abilities.understand.domain.ports import Flag

logger = logging.getLogger(__name__)


PATIENCE: Final = 0.05


def _timed(judge: Callable[[bytes], float]) -> Callable[[bytes], float]:
    def timed(pcm: bytes) -> float:
        started = time.perf_counter()
        probability = judge(pcm)
        logger.info("end of turn judged in %.0f ms", (time.perf_counter() - started) * 1000)
        return probability

    return timed


def _smart_turn(settings: Settings) -> SmartTurnSettings | None:
    match settings.end_of_turn:
        case SmartTurnEndOfTurnSettings(smart_turn=smart_turn):
            return smart_turn
        case SilenceEndOfTurnSettings():
            return None
        case _:
            assert_never(settings.end_of_turn)


def _turn(smart_turn: SmartTurnSettings | None, rate: int) -> Turn | None:
    if smart_turn is None:
        return None
    return Turn(
        judge=_timed(
            partial(completion, load_session(smart_turn.model, smart_turn.file, smart_turn.revision), rate=rate)
        ),
        threshold=smart_turn.turn_threshold,
    )


def _log_hearing(each: Dismissed | TurnChecked, silence: float) -> None:
    match each:
        case Dismissed(voice=voice, duration=lasted):
            logger.info("dismissed a sound of %.2f s holding %.2f s of voice", lasted, voice)
        case TurnChecked(probability=probability, pause=pause, finished=True):
            logger.info(
                "turn finished (p=%.2f) after %.2f s of silence, %.2f s sooner than the silence rule",
                probability,
                pause,
                silence - pause,
            )
        case TurnChecked(probability=probability, pause=pause):
            logger.info("turn not finished (p=%.2f) after %.2f s of silence", probability, pause)
        case _:
            assert_never(each)


def _voicing(settings: Settings) -> Voicing:
    voice_activity = settings.voice_activity
    return Voicing(
        volume_threshold=voice_activity.volume_threshold, probability=voice_activity.silero.voice_probability
    )


def _rules(settings: Settings) -> UtteranceRules:
    voice_activity = settings.voice_activity
    smart_turn = _smart_turn(settings)
    return UtteranceRules(
        silence=settings.end_of_turn.silence,
        longest=voice_activity.longest,
        shortest_voice=voice_activity.shortest_voice,
        preroll=voice_activity.preroll,
        barge_in=voice_activity.barge_in,
        barge_window=voice_activity.barge_window,
        short_pause=None if smart_turn is None else smart_turn.short_pause,
        unfinished_silence=None if smart_turn is None else smart_turn.unfinished_silence,
    )


def _ears(settings: Settings, rate: int) -> Ears:
    silero = settings.voice_activity.silero
    return Ears(
        detector=SileroDetector(session=load_silero(str(silero.url), silero.hash), rate=rate),
        voicing=_voicing(settings),
        rules=_rules(settings),
        rate=rate,
        turn=_turn(_smart_turn(settings), rate),
    )


def _tuning(settings: Settings) -> Tuning:
    smart_turn = _smart_turn(settings)
    return Tuning(
        voicing=_voicing(settings),
        rules=_rules(settings),
        turn_threshold=None if smart_turn is None else smart_turn.turn_threshold,
    )


def _echo_rules(settings: RapidfuzzEchoFilterSettings) -> EchoRules:
    return EchoRules(window=settings.window, fewest_words=settings.fewest_words, likeness=settings.likeness)


def _echo_filter(settings: Settings) -> RecentSayings | Unfiltered:
    match settings.echo_filter:
        case RapidfuzzEchoFilterSettings():
            return RecentSayings(
                likeness=RapidfuzzLikeness(), rules=_echo_rules(settings.echo_filter), clock=anyio.current_time
            )
        case NoEchoFilterSettings():
            return Unfiltered()
        case _:
            assert_never(settings.echo_filter)


def _retune_echo_filter(echo_filter: RecentSayings | Unfiltered, settings: Settings) -> None:
    match echo_filter, settings.echo_filter:
        case RecentSayings(), RapidfuzzEchoFilterSettings():
            echo_filter.rules = _echo_rules(settings.echo_filter)
        case _:
            pass


async def _transcription(
    settings: Settings, language: LanguagePack, rate: int, echo_filter: RecentSayings | Unfiltered
) -> Transcription:
    whisper = settings.speech_recognition.faster_whisper
    recognizer = await load_whisper(
        whisper.model, revision=whisper.revision, device=whisper.device, compute_type=whisper.compute_type
    )
    hallucinations = Hallucinations(texts=language.hallucinations, prefixes=language.hallucination_prefixes)
    return Transcription(
        recognizer=recognizer,
        rate=rate,
        language=language.code,
        hallucinations=hallucinations,
        own_words=echo_filter,
    )


async def _route(
    each: Heard,
    events: ObjectSendStream[Event],
    utterances: ObjectSendStream[bytes],
    silence: float,
    player: Player,
) -> None:
    match each:
        case VoiceStarted(at=at):
            player.hear(talking=True)
            await events.send(SpeechStarted(at=at))
        case Speaking(at=at):
            await events.send(VoiceDetected(at=at))
        case Utterance(pcm=pcm, ended=ended):
            player.hear(talking=False)
            await events.send(SpeechEnded(at=ended))
            await utterances.send(pcm)
        case Dismissed():
            player.hear(talking=False)
            _log_hearing(each, silence)
            await events.send(SoundDismissed())
        case TurnChecked():
            _log_hearing(each, silence)
        case _:
            assert_never(each)


def _subsonic_library(settings: SubsonicSettings, rate: int) -> SubsonicLibrary:
    return SubsonicLibrary(
        url=str(settings.url),
        user=settings.user,
        password=settings.password.get_secret_value(),
        filters=random_songs_query(
            size=settings.batch,
            genre=settings.genre,
            from_year=settings.from_year,
            to_year=settings.to_year,
            music_folder_id=settings.music_folder_id,
        ),
        transcoding=transcoding_query(stream_format=settings.stream_format, max_bit_rate=settings.max_bit_rate),
        http=subsonic_client(settings.timeout),
        decode=StreamDecoder(timeout=settings.timeout),
        rate=rate,
    )


def audio_source(settings: AudioSourceSettings, rate: int) -> AudioSource:
    match settings:
        case FileSourceSettings(file=file):
            return AudioFile(path=file.path, decode=decode_audio, rate=rate)
        case FolderSourceSettings(folder=folder):
            return AudioFolder(directories=folder.directories, decode=decode_audio, rate=rate)
        case StreamSourceSettings(stream=stream):
            return AudioStream(url=str(stream.url), decode=StreamDecoder(timeout=stream.timeout), rate=rate)
        case SubsonicSourceSettings(subsonic=subsonic):
            return _subsonic_library(subsonic, rate)
        case _:
            assert_never(settings)


def _location(settings: AudioSourceSettings) -> str:
    match settings:
        case FileSourceSettings(file=file):
            return file.path.name
        case FolderSourceSettings(folder=folder):
            return ", ".join(directory.name for directory in folder.directories)
        case StreamSourceSettings(stream=stream):
            return f"{stream.url.host}{stream.url.path or ''}"
        case SubsonicSourceSettings(subsonic=subsonic):
            return f"{subsonic.url.host}, as {subsonic.user}"
        case _:
            assert_never(settings)


def _hold_music(settings: Settings, rate: int, speaker: Channel) -> HoldMusic | None:
    hold_music = settings.hold_music
    if hold_music.source is None:
        return None
    logger.info("hold music ready: %s", _location(hold_music.source))
    return HoldMusic(
        source=audio_source(hold_music.source, rate),
        speaker=speaker,
        rate=rate,
        volume=hold_music.volume,
        fade_in=hold_music.fade_in,
        fade_out=hold_music.fade_out,
    )


def _samples(seconds: float, rate: int) -> int:
    return max(1, round(seconds * rate))


def _ducking(settings: ToolSoundSettings, rate: int) -> DuckingRules:
    return DuckingRules(
        lowered=settings.lowered,
        drop=_samples(settings.drop, rate),
        fade=_samples(settings.fade, rate),
        quiet=round(settings.quiet * rate),
        rise=_samples(settings.rise, rate),
    )


def _held(settings: ToolSoundSettings, rate: int) -> int:
    return _samples(settings.held, rate) * SAMPLE_BYTES


def _mix(settings: ToolSoundSettings, rate: int) -> Mix:
    return empty_mix(ducking=unducked(_ducking(settings, rate)), held=_held(settings, rate))


def _tool_capture(settings: ToolSoundSettings, rate: int) -> PipeWireCapture | None:
    match settings:
        case PipeWireToolSoundSettings(pipewire=pipewire):
            return PipeWireCapture(
                program=pipewire.program,
                rate=rate,
                sink=pipewire.sink,
                description=pipewire.description,
                target=pipewire.target,
                latency=pipewire.latency,
            )
        case NoToolSoundSettings():
            return None
        case _:
            assert_never(settings)


async def _relay_tools(
    settings: ToolSoundSettings, rate: int, speaker: Channel, events: MemoryObjectSendStream[Event]
) -> None:
    def sounded(at: float) -> None:
        events.send_nowait(ToolsSounded(at=at))

    capture = _tool_capture(settings, rate)
    if capture is not None:
        await relay_tools(capture, speaker, sounded, anyio.current_time)


@dataclass(frozen=True, slots=True, kw_only=True)
class _OrdersTaken:
    events: MemoryObjectSendStream[Event]

    def cut(self) -> None:
        self.events.send_nowait(CutAsked(at=anyio.current_time()))

    def notify(self, notification: Notification) -> None:
        self.events.send_nowait(
            NotificationAsked(
                sentence=notification.sentence, kind=notification.kind, expires_after=notification.expires_after
            )
        )


async def _take_orders(settings: LocalControlSettings, events: MemoryObjectSendStream[Event]) -> None:
    match settings.adapter:
        case "dbus":
            await take_orders(_OrdersTaken(events=events), settings.notifications, address=None)
        case "none":
            logger.info("local control is off: its adapter is none")
        case _:
            assert_never(settings.adapter)


def _routes(settings: Settings, language: LanguagePack) -> tuple[Route, ...]:
    return tuple(
        Route(
            name=route.name,
            threshold=settings.understanding.threshold if route.threshold is None else route.threshold,
            stops=route.stops,
            answers=route.answers,
        )
        for route in language.acknowledgements
    )


def _understanding(settings: Settings, language: LanguagePack) -> Understanding:
    routes = language.acknowledgements
    onnx = settings.understanding.onnx
    encoder = load_encoder(onnx.model, onnx.file, onnx.tokenizer, onnx.revision)
    understanding = Understanding(
        scores=router(encoder, [route.examples for route in routes]), routes=_routes(settings, language)
    )
    logger.info("%d routes understood from %d examples", len(routes), sum(len(route.examples) for route in routes))
    return understanding


def _interpreting(understanding: Understanding) -> Interpreter:
    def interpret(words: str) -> Understood:
        meaning = understanding(words)
        if meaning.route is None:
            return Understood(route=None, ranking=meaning.ranking, fallback=fallback(words))
        return Understood(route=understanding.routes[meaning.route].name, ranking=meaning.ranking, fallback=None)

    return interpret


def _wording(language: LanguagePack) -> Wording:
    announcements = language.announcements
    return Wording(
        at_work=announcements.at_work, many_at_work=announcements.many_at_work, voice_lost=language.voice_lost
    )


def _news(language: LanguagePack) -> NewsWording:
    wording = language.local_control
    return NewsWording(
        cut_while_talking=wording.cut_while_talking,
        cut_while_silent=wording.cut_while_silent,
        notification_said=wording.notification_said,
        notification_missed=wording.notification_missed,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _FollowingStops:
    assistant: Assistant
    understanding: Understanding
    flag: Flag

    async def prompt(self, prompt: Prompt) -> None:
        follow(self.flag, self.understanding(prompt.text))
        await self.assistant.prompt(prompt)

    async def tell(self, text: str) -> None:
        await self.assistant.tell(text)

    async def close(self) -> None:
        await self.assistant.close()


def _speech_setup(settings: Settings, language: LanguagePack, rate: int) -> SpeechSetup:
    synthesis = settings.speech_synthesis
    openai = synthesis.openai
    return SpeechSetup(
        url=str(openai.url),
        timeout=openai.timeout,
        connect_timeout=openai.connect_timeout,
        first_audio_timeout=openai.first_audio_timeout,
        health=openai.health,
        model=openai.model,
        voice=openai.voice or language.voice,
        gain=synthesis.gain,
        rate=rate,
    )


def _stalls_told(telemetry: Telemetry) -> Callable[[float], None]:
    def stalled(waited: float) -> None:
        telemetry(AudioStalled(waited=waited))

    return stalled


@asynccontextmanager
async def _closed_at_the_end(chosen: ChosenTelemetry) -> AsyncGenerator[None]:
    try:
        yield
    finally:
        chosen.close()


@dataclass(slots=True, kw_only=True)
class _Running:
    settings: Settings


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tunable:
    language: LanguagePack
    rate: int
    running: _Running
    player: Player
    echo_filter: RecentSayings | Unfiltered
    understanding: Understanding
    tunings: ObjectSendStream[Tuning]
    events: ObjectSendStream[Event]


async def _retune(tunable: _Tunable, settings: Settings) -> None:
    tunable.running.settings = settings
    tunable.player.retune(
        ducking=_ducking(settings.tool_sound, tunable.rate), held=_held(settings.tool_sound, tunable.rate)
    )
    _retune_echo_filter(tunable.echo_filter, settings)
    tunable.understanding.reroute(_routes(settings, tunable.language))
    await tunable.tunings.send(_tuning(settings))
    await tunable.events.send(
        Reconfigured(
            settle=settings.end_of_turn.settle,
            hold_music_delay=settings.hold_music.delay,
            unanswered_after=settings.assistant.claude_code.unanswered_after,
        )
    )
    logger.info("reloaded settings handed to listening, transcription, the mix and turn taking")


async def _retuning(tunable: _Tunable, reloads: AsyncIterable[Settings]) -> None:
    async for settings in reloads:
        await _retune(tunable, settings)


@dataclass(frozen=True, slots=True, kw_only=True)
class AssistantSide:
    assistant: Assistant
    updates: ObjectReceiveStream[SessionUpdate]
    board: WorkBoard


async def _relay_updates(side: AssistantSide, events: ObjectSendStream[Event]) -> None:
    async for update in side.updates:
        match update:
            case AgentMessageChunk(text=text, recording=recording, closing=closing):
                recordings = () if recording is None else (recording,)
                await events.send(Asked(sentences=(*sentences_of(text), *recordings), ending=closing))
            case _:
                for event in side.board.events_of(update, anyio.current_time()):
                    await events.send(event)


async def converse(
    settings: Settings,
    language: LanguagePack,
    side: AssistantSide,
    transport: Transport,
    reloads: AsyncIterable[Settings],
) -> None:
    events_in, events_out = anyio.create_memory_object_stream[Event](math.inf)
    frames_in, frames_out = anyio.create_memory_object_stream[Frame](math.inf)
    utterances_in, utterances_out = anyio.create_memory_object_stream[bytes](math.inf)
    recording = chosen_recording(settings.recording, transport.rate, anyio.current_time, time.time)
    tunings_in, tunings_out = anyio.create_memory_object_stream[Tuning](math.inf)
    rebuilds_in, rebuilds_out = anyio.create_memory_object_stream[Mouth](math.inf)
    echo_filter = _echo_filter(settings)
    transcription = await _transcription(settings, language, transport.rate, echo_filter)
    player = Player(clock=anyio.current_time, reference=recording.played, mix=_mix(settings.tool_sound, transport.rate))
    hold_music = _hold_music(settings, transport.rate, player.channel(Layer.MUSIC))
    understanding = await anyio.to_thread.run_sync(_understanding, settings, language)
    openai = settings.speech_synthesis.openai
    chosen = chosen_telemetry(
        anyio.current_time,
        settings.telemetry.opentelemetry.directory,
        kept_days(settings.telemetry.opentelemetry.retention),
        run_attributes(settings, voice=openai.voice or language.voice, pace=PACE_METHOD),
    )
    telemetry = chosen.telemetry

    running = _Running(settings=settings)

    async def heard(each: Heard) -> None:
        await _route(each, events_in, utterances_in, running.settings.end_of_turn.silence, player)

    async def transcribed(text: str, *, noise: bool) -> None:
        meaning = None if noise else understanding(text)
        stops = meaning is not None and meaning.stops
        answered = meaning is not None and meaning.answers
        approving = not noise and approves(text, language.approvals)
        await events_in.send(
            Transcribed(
                text=text, at=anyio.current_time(), noise=noise, stops=stops, answered=answered, approving=approving
            )
        )

    async with (
        events_in,
        events_out,
        frames_in,
        frames_out,
        utterances_in,
        utterances_out,
        recording,
        tunings_in,
        tunings_out,
        rebuilds_in,
        rebuilds_out,
        _closed_at_the_end(chosen),
        openai_speech(
            _speech_setup(settings, language, transport.rate), FfmpegEffects(speed=settings.post_processing.speed)
        ) as engine,
        anyio.create_task_group() as tasks,
    ):
        greeting = secrets.choice(language.greetings)
        clips = Clips(
            draw=secrets.choice,
            kind=lambda words: pool_of(understanding(words).route, words, routes=len(language.acknowledgements)),
            last=greeting,
        )
        announcements = Announcements(wording=_wording(language))
        mouth = Mouth(
            voice=partial(voice_streamed, engine),
            recordings=ClipStream(
                source=audio_source(settings.clips.source, transport.rate),
                volume=settings.clips.volume,
                rate=transport.rate,
            ),
            speaker=player.channel(Layer.VOICE),
            assistant=_FollowingStops(
                assistant=side.assistant,
                understanding=understanding,
                flag=StopFile(settings.assistant.claude_code.stop_flag),
            ),
            rate=transport.rate,
            clock=anyio.current_time,
            acknowledgement=clips,
            understood=_interpreting(understanding),
            announcement=announcements,
            voice_lost=announcements.voice_lost,
            settle=settings.end_of_turn.settle,
            hold_music=hold_music,
            hold_music_delay=settings.hold_music.delay,
            unanswered=sentences_of(language.unanswered),
            unanswered_after=settings.assistant.claude_code.unanswered_after,
            telemetry=telemetry,
            said_aloud=echo_filter.said,
            refuse_tools=StopFile(settings.assistant.claude_code.stop_flag).hoist,
            news=_news(language),
            notification_voice=partial(voice_of, engine),
        )

        def cached(directory: str) -> CachedVoice:
            return CachedVoice(
                voice=partial(voice_of, engine),
                directory=settings.cache_directory / directory,
                key=engine.fingerprint,
            )

        async def greet() -> None:
            await engine.wait_until_ready()
            await events_in.send(Asked(sentences=sentences_of(greeting), ending=False))
            acknowledging = cached("acknowledgements")
            await record_acknowledgements(
                clips,
                acknowledging,
                [
                    *(route.sentences for route in language.acknowledgements),
                    language.neutral_acknowledgements,
                    language.neutral_question_acknowledgements,
                ],
            )
            await acknowledging.prune()
            announcing = cached("announcements")
            await record_announcements(announcements, announcing)
            await announcing.prune()

        _ = tasks.start_soon(carry, transport, player, recording.heard(frames_in.send), _stalls_told(telemetry))
        _ = tasks.start_soon(recording.keep)
        _ = tasks.start_soon(_relay_tools, settings.tool_sound, transport.rate, player.channel(Layer.TOOLS), events_in)
        _ = tasks.start_soon(
            listen,
            _ears(settings, transport.rate),
            with_pauses(frames_out, PATIENCE),
            heard,
            anyio.current_time,
            tunings_out,
        )
        _ = tasks.start_soon(transcribe_utterances, transcription, utterances_out, transcribed)
        _ = tasks.start_soon(hold_conversation, mouth, events_out, events_in.clone(), rebuilds_out)
        _ = tasks.start_soon(_relay_updates, side, events_in)
        _ = tasks.start_soon(_take_orders, settings.local_control, events_in)
        _ = tasks.start_soon(greet)
        _ = tasks.start_soon(
            _retuning,
            _Tunable(
                language=language,
                rate=transport.rate,
                running=running,
                player=player,
                echo_filter=echo_filter,
                understanding=understanding,
                tunings=tunings_in,
                events=events_in,
            ),
            reloads,
        )
