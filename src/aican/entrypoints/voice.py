import logging
import math
import os
import secrets
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

import anyio

from aican.configuration.log_config import kept_days
from aican.configuration.reload import hold_music_changed, kept_voice, voice_changed
from aican.configuration.settings import (
    CompressorSettings,
    FileSourceSettings,
    FolderSourceSettings,
    NoEchoFilterSettings,
    NoToolSoundSettings,
    PipeWireToolSoundSettings,
    PostProcessingSettings,
    RapidfuzzEchoFilterSettings,
    SilenceEndOfTurnSettings,
    SmartTurnEndOfTurnSettings,
    StreamSourceSettings,
    SubsonicSettings,
    SubsonicSourceSettings,
)
from aican.configuration.telemetry import exports_telemetry, run_attributes
from aican.entrypoints.acknowledgement import (
    Acknowledging,
    PhrasingWiring,
    SwitchedAcknowledgement,
    switch_acknowledgement,
)
from aican.entrypoints.input_processing import Processed, Unprocessed, chosen_input
from aican.entrypoints.recording import chosen_recording
from aican.entrypoints.telemetry import ChosenTelemetry, chosen_telemetry
from aican.entrypoints.tools import accepted_commands, declared_tools
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    NotAnOrder,
    Order,
    Recognition,
    ToolCommands,
    Unnamed,
    Unrunnable,
    names_of,
    standard_domains,
)
from aican.features.control.abilities.recognize_orders.implementation.hassil_grammar import hassil_grammar
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.abilities.take_orders.implementation.session_bus import take_orders
from aican.features.control.abilities.watch_tools.domain.watch import watched_of
from aican.features.control.abilities.watch_tools.implementation.session_watch import ToolWatch, watch_tools
from aican.features.control.domain.ports import Done, Failed
from aican.features.control.implementation.session_bus import SessionBus
from aican.features.conversation.abilities.hold_conversation.domain.assistant import AgentMessageChunk
from aican.features.conversation.abilities.hold_conversation.domain.news import NewsWording
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import (
    Mouth,
    hold_conversation,
)
from aican.features.conversation.domain.turn_taking import (
    Asked,
    CutAsked,
    Event,
    NotificationAsked,
    Ordering,
    PlaybackPaused,
    PlaybackResumed,
    Rebuilt,
    Reconfigured,
    SoundDismissed,
    SpeechEnded,
    SpeechStarted,
    Transcribed,
    VoiceDetected,
    VoiceLoading,
    VoiceReady,
)
from aican.features.conversation.domain.turn_trace import AudioStalled, Understood
from aican.features.hearing.abilities.listen.domain.heard import (
    Heard,
    Speaking,
    Turn,
    TurnChecked,
    Utterance,
    VoiceStarted,
)
from aican.features.hearing.abilities.listen.domain.voicing import Voicing
from aican.features.hearing.abilities.listen.implementation.listen import Ears, Tuning, listen
from aican.features.hearing.abilities.listen.implementation.silero import SileroDetector, load_silero
from aican.features.hearing.abilities.listen.implementation.smart_turn import completion, load_session
from aican.features.hearing.abilities.transcribe.domain.own_words import EchoRules
from aican.features.hearing.abilities.transcribe.implementation.rapidfuzz_likeness import RapidfuzzLikeness
from aican.features.hearing.abilities.transcribe.implementation.recent_sayings import RecentSayings
from aican.features.hearing.abilities.transcribe.implementation.transcribe import (
    Transcription,
    transcribe_utterances,
)
from aican.features.hearing.abilities.transcribe.implementation.unfiltered import Unfiltered
from aican.features.hearing.abilities.transcribe.implementation.whisper import load_whisper
from aican.features.hearing.domain.approval import approves
from aican.features.hearing.domain.noise import Hallucinations
from aican.features.hearing.domain.utterance import Dismissed, UtteranceRules
from aican.features.speaking.abilities.acknowledge.domain.candidates import fallback, pool_of
from aican.features.speaking.abilities.acknowledge.implementation.acknowledge import (
    Clips,
    record_acknowledgements,
)
from aican.features.speaking.abilities.acknowledge.implementation.claude_code import environment_of
from aican.features.speaking.abilities.acknowledge.implementation.clip_cache import CachedVoice
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import (
    Announcements,
    record_announcements,
)
from aican.features.speaking.abilities.hold_music.implementation.hold_music import HoldMusic
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.mixing import Layer, Mix, empty_mix
from aican.features.speaking.abilities.mix.implementation.player import Channel, Player
from aican.features.speaking.abilities.play_clip.implementation.clip_file import ClipStream
from aican.features.speaking.abilities.relay_tools.implementation.pipewire import PipeWireCapture
from aican.features.speaking.abilities.relay_tools.implementation.relay_tools import relay_tools
from aican.features.speaking.abilities.speak.domain.ports import SynthesisFailed
from aican.features.speaking.abilities.speak.implementation.ffmpeg_effects import METHOD as PACE_METHOD
from aican.features.speaking.abilities.speak.implementation.ffmpeg_effects import Compression, FfmpegEffects
from aican.features.speaking.abilities.speak.implementation.openai_speech import (
    OpenAICompatibleSpeech,
    SpeechSetup,
    openai_speech,
)
from aican.features.speaking.abilities.speak.implementation.speak import (
    sentences_of,
    voice_of,
    voice_streamed,
)
from aican.features.speaking.domain.subsonic import random_songs_query, transcoding_query
from aican.features.speaking.implementation.audio_file import AudioFile
from aican.features.speaking.implementation.audio_folder import AudioFolder
from aican.features.speaking.implementation.audio_stream import AudioStream
from aican.features.speaking.implementation.pyav_decoder import StreamDecoder, decode_audio
from aican.features.speaking.implementation.subsonic_library import SubsonicLibrary, subsonic_client
from aican.features.transport.abilities.carry.domain.received import Frame
from aican.features.transport.abilities.carry.implementation.carry import carry, with_pauses
from aican.features.understanding.abilities.understand.implementation.embeddings import load_encoder, router
from aican.features.understanding.abilities.understand.implementation.stop_file import StopFile
from aican.features.understanding.abilities.understand.implementation.understand import Understanding, follow
from aican.features.understanding.domain.meaning import Route
from aican.libraries.audio.pcm import SAMPLE_BYTES

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable
    from pathlib import Path

    from anyio.abc import ObjectReceiveStream, ObjectSendStream, TaskGroup, TaskStatus
    from anyio.streams.memory import MemoryObjectSendStream

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import (
        AudioSourceSettings,
        DuckingSettings,
        LocalControlSettings,
        Settings,
        SmartTurnSettings,
        ToolSoundSettings,
    )
    from aican.features.control.abilities.take_orders.domain.orders import Notification
    from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
    from aican.features.conversation.abilities.hold_conversation.domain.ports import (
        Assistant,
        Interpreter,
        Telemetry,
    )
    from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
    from aican.features.conversation.domain.turn_trace import Report
    from aican.features.hearing.abilities.transcribe.domain.ports import OwnWords
    from aican.features.speaking.abilities.mix.domain.played import Pause
    from aican.features.speaking.abilities.mix.domain.ports import Pauses
    from aican.features.speaking.domain.ports import AudioSource
    from aican.features.transport.abilities.carry.domain.ports import Transport
    from aican.features.understanding.abilities.understand.domain.ports import Flag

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


async def _transcription(settings: Settings, language: LanguagePack, rate: int, echo_filter: OwnWords) -> Transcription:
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
    return _music_of(settings, settings.hold_music.source, rate, speaker, "hold music")


def _startup_music(settings: Settings, rate: int, speaker: Channel) -> HoldMusic | None:
    return _music_of(settings, settings.hold_music.startup_source, rate, speaker, "startup music")


def _music_of(
    settings: Settings, source: AudioSourceSettings | None, rate: int, speaker: Channel, name: str
) -> HoldMusic | None:
    hold_music = settings.hold_music
    if source is None:
        return None
    logger.info("%s ready: %s", name, _location(source))
    return HoldMusic(
        source=audio_source(source, rate),
        speaker=speaker,
        rate=rate,
        volume=hold_music.volume,
        fade_in=hold_music.fade_in,
        fade_out=hold_music.fade_out,
    )


def _samples(seconds: float, rate: int) -> int:
    return max(1, round(seconds * rate))


def _ducking(settings: DuckingSettings, rate: int) -> DuckingRules:
    return DuckingRules(
        lowered=settings.lowered,
        drop=_samples(settings.drop, rate),
        fade=_samples(settings.fade, rate),
        quiet=round(settings.quiet * rate),
        rise=_samples(settings.rise, rate),
    )


def _held(settings: ToolSoundSettings, rate: int) -> int:
    return _samples(settings.held, rate) * SAMPLE_BYTES


def _mix(settings: Settings, rate: int) -> Mix:
    return empty_mix(ducking=_ducking(settings.ducking, rate), held=_held(settings.tool_sound, rate))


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


async def _relay_tools(settings: ToolSoundSettings, rate: int, speaker: Channel) -> None:
    capture = _tool_capture(settings, rate)
    if capture is not None:
        await relay_tools(capture, speaker)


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
        at_work=announcements.at_work,
        many_at_work=announcements.many_at_work,
        voice_lost=language.voice_lost,
        voice_starting=language.voice_starting,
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


def _compression(compressor: CompressorSettings) -> Compression | None:
    if not compressor.enabled:
        return None
    return Compression(
        threshold=compressor.threshold,
        ratio=compressor.ratio,
        attack=compressor.attack,
        release=compressor.release,
        makeup=compressor.makeup,
    )


def _post_processing(settings: PostProcessingSettings) -> FfmpegEffects:
    return FfmpegEffects(speed=settings.speed, compression=_compression(settings.compressor))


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


@dataclass(slots=True, kw_only=True)
class _SwitchedEcho:
    current: RecentSayings | Unfiltered

    def said(self, sentence: str, at: float, /) -> None:
        self.current.said(sentence, at)

    def __call__(self, text: str, /) -> bool:
        return self.current(text)


@dataclass(slots=True, kw_only=True)
class _SwitchedTelemetry:
    current: ChosenTelemetry

    def __call__(self, report: Report, /) -> None:
        self.current.telemetry(report)

    def close(self) -> None:
        self.current.close()


def _telemetry_of(settings: Settings, language: LanguagePack) -> ChosenTelemetry:
    opentelemetry = settings.telemetry.opentelemetry
    return chosen_telemetry(
        anyio.current_time,
        opentelemetry.directory,
        kept_days(opentelemetry.retention),
        run_attributes(settings, voice=settings.speech_synthesis.openai.voice or language.voice, pace=PACE_METHOD),
    )


def _telemetry_inputs(settings: Settings, language: LanguagePack) -> tuple[object, ...]:
    opentelemetry = settings.telemetry.opentelemetry
    return (
        opentelemetry.directory,
        opentelemetry.retention,
        run_attributes(settings, voice=settings.speech_synthesis.openai.voice or language.voice, pace=PACE_METHOD),
    )


@asynccontextmanager
async def _closed_at_the_end(telemetry: _SwitchedTelemetry) -> AsyncGenerator[None]:
    try:
        yield
    finally:
        telemetry.close()


@dataclass(slots=True, kw_only=True)
class _Parts:
    engine: OpenAICompatibleSpeech
    clips: Clips
    announcements: Announcements
    recordings: ClipStream
    hold_music: HoldMusic | None
    target: OpenAICompatibleSpeech
    cache_directory: Path
    revoicing: anyio.CancelScope
    acknowledging: Acknowledging


def _mouth_of(base: Mouth, parts: _Parts) -> Mouth:
    return replace(
        base,
        voice=partial(voice_streamed, parts.engine),
        recordings=parts.recordings,
        acknowledgement=SwitchedAcknowledgement(acknowledging=parts.acknowledging, clips=parts.clips),
        announcement=parts.announcements,
        voice_lost=parts.announcements.voice_lost,
        voice_starting=parts.announcements.voice_starting,
        hold_music=parts.hold_music,
        notification_voice=partial(voice_of, parts.engine),
    )


def _clips(understanding: Understanding, language: LanguagePack, last: str | None) -> Clips:
    return Clips(
        draw=secrets.choice,
        kind=lambda words: pool_of(understanding(words).route, words, routes=len(language.acknowledgements)),
        last=last,
    )


def _cached(engine: OpenAICompatibleSpeech, directory: Path) -> CachedVoice:
    return CachedVoice(voice=partial(voice_of, engine), directory=directory, key=engine.fingerprint)


async def _never_voiced(_sentence: str) -> bytes | None:
    return None


async def _recorded_before(announcements: Announcements, engine: OpenAICompatibleSpeech, cache_directory: Path) -> None:
    await record_announcements(
        announcements,
        CachedVoice(voice=_never_voiced, directory=cache_directory / "announcements", key=engine.fingerprint),
    )


async def _record(
    clips: Clips,
    announcements: Announcements,
    engine: OpenAICompatibleSpeech,
    cache_directory: Path,
    language: LanguagePack,
) -> None:
    acknowledging = _cached(engine, cache_directory / "acknowledgements")
    await record_acknowledgements(
        clips,
        acknowledging,
        [
            *(route.sentences for route in language.acknowledgements),
            language.neutral_acknowledgements,
            language.neutral_question_acknowledgements,
        ],
    )
    announcing = _cached(engine, cache_directory / "announcements")
    await record_announcements(announcements, announcing)
    await acknowledging.prune()
    await announcing.prune()


@dataclass(slots=True, kw_only=True)
class _Running:
    settings: Settings
    voice_ready: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _Kit:
    language: LanguagePack
    rate: int
    player: Player
    input_processing: Processed | Unprocessed
    echo_filter: _SwitchedEcho
    telemetry: _SwitchedTelemetry
    understanding: Understanding
    orders: DirectOrders
    parts: _Parts


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tunable:
    kit: _Kit
    running: _Running
    tunings: ObjectSendStream[Tuning]
    events: ObjectSendStream[Event]
    base: Mouth
    rebuilds: ObjectSendStream[Mouth]
    tasks: TaskGroup


async def _send_rebuilt(tunable: _Tunable) -> None:
    await tunable.rebuilds.send(_mouth_of(tunable.base, tunable.kit.parts))
    await tunable.events.send(Rebuilt())


def _rebuild_echo_filter(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.echo_filter.adapter == settings.echo_filter.adapter:
        _retune_echo_filter(tunable.kit.echo_filter.current, settings)
        return
    tunable.kit.echo_filter.current = _echo_filter(settings)
    logger.info("echo filter rebuilt: %s", settings.echo_filter.adapter)


async def _rebuild_telemetry(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if exports_telemetry(os.environ) or _telemetry_inputs(running, tunable.kit.language) == _telemetry_inputs(
        settings, tunable.kit.language
    ):
        return
    retired = tunable.kit.telemetry.current
    tunable.kit.telemetry.current = _telemetry_of(settings, tunable.kit.language)
    await anyio.to_thread.run_sync(retired.close)


def _retuned_music(playing: HoldMusic, settings: Settings) -> HoldMusic:
    hold_music = settings.hold_music
    music = HoldMusic(
        source=playing.source,
        speaker=playing.speaker,
        rate=playing.rate,
        volume=hold_music.volume,
        fade_in=hold_music.fade_in,
        fade_out=hold_music.fade_out,
    )
    music.playing = playing.playing
    return music


def _rebuild_hold_music(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if not hold_music_changed(running, settings):
        return
    playing = tunable.kit.parts.hold_music
    if playing is not None and running.hold_music.source == settings.hold_music.source:
        tunable.kit.parts.hold_music = _retuned_music(playing, settings)
        return
    tunable.kit.parts.hold_music = _hold_music(settings, tunable.kit.rate, tunable.kit.player.channel(Layer.MUSIC))


def _rebuild_recordings(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.clips == settings.clips:
        return
    tunable.kit.parts.recordings = replace(tunable.kit.parts.recordings, volume=settings.clips.volume)


def _engine_of(engine: OpenAICompatibleSpeech, settings: Settings, language: LanguagePack) -> OpenAICompatibleSpeech:
    synthesis = settings.speech_synthesis
    return replace(
        engine,
        model=synthesis.openai.model,
        voice=synthesis.openai.voice or language.voice,
        gain=synthesis.gain,
        post_processing=_post_processing(settings.post_processing),
        health=synthesis.openai.health,
        first_audio_timeout=synthesis.openai.first_audio_timeout,
    )


async def _unheard(_pcm: bytes) -> None:
    return None


async def _revoice(tunable: _Tunable) -> None:
    parts = tunable.kit.parts
    language = tunable.kit.language
    engine = parts.target
    with anyio.CancelScope() as scope:
        parts.revoicing.cancel()
        parts.revoicing = scope
        logger.info("voicing the clips for %s; the clips already voiced play until then", engine.fingerprint)
        clips = _clips(tunable.kit.understanding, language, parts.clips.last)
        announcements = Announcements(wording=_wording(language))
        await _record(clips, announcements, engine, parts.cache_directory, language)
        parts.engine = parts.target
        parts.clips = clips
        parts.announcements = announcements
        await _send_rebuilt(tunable)


async def _rebuild_voice(tunable: _Tunable, running: Settings, settings: Settings) -> tuple[Settings, bool]:
    if not voice_changed(running, settings):
        return settings, False
    parts = tunable.kit.parts
    engine = _engine_of(parts.target, settings, tunable.kit.language)
    if engine.fingerprint == parts.target.fingerprint and settings.cache_directory == parts.cache_directory:
        parts.target = engine
        if parts.engine.fingerprint != engine.fingerprint:
            return settings, False
        parts.engine = engine
        return settings, True
    match await engine.stream(tunable.kit.language.voice_lost, _unheard):
        case SynthesisFailed(reason=reason):
            logger.warning("the voice is kept, the speech server refused %s: %s", engine.fingerprint, reason)
            return kept_voice(settings, running=running), False
        case None:
            parts.target = engine
            parts.cache_directory = settings.cache_directory
            _ = tunable.tasks.start_soon(_revoice, tunable)
            return settings, False


def _route_of(understanding: Understanding) -> Callable[[str], str | None]:
    def route_of(words: str) -> str | None:
        route = understanding(words).route
        return None if route is None else understanding.routes[route].name

    return route_of


def _phrasing_wiring(tunable: _Tunable) -> PhrasingWiring:
    parts = tunable.kit.parts

    async def voice(sentence: str) -> bytes | None:
        return await voice_of(parts.engine, sentence)

    return PhrasingWiring(
        voice=voice,
        route_of=_route_of(tunable.kit.understanding),
        telemetry=tunable.kit.telemetry,
        wording=tunable.kit.language.phrasing,
        environment=environment_of(os.environ),
    )


async def _rebuild_acknowledgement(tunable: _Tunable, running: Settings, settings: Settings) -> None:
    if running.acknowledgement == settings.acknowledgement:
        return
    await switch_acknowledgement(
        tunable.kit.parts.acknowledging, settings.acknowledgement, _phrasing_wiring(tunable), tunable.tasks
    )


async def _rebuild(tunable: _Tunable, running: Settings, settings: Settings) -> Settings:
    _rebuild_echo_filter(tunable, running, settings)
    _rebuild_hold_music(tunable, running, settings)
    _rebuild_recordings(tunable, running, settings)
    taken, swapped = await _rebuild_voice(tunable, running, settings)
    await _rebuild_telemetry(tunable, running, taken)
    await _rebuild_acknowledgement(tunable, running, taken)
    if swapped or hold_music_changed(running, taken) or running.clips != taken.clips:
        await _send_rebuilt(tunable)
    return taken


async def _retune(tunable: _Tunable, settings: Settings) -> Settings:
    taken = await _rebuild(tunable, tunable.running.settings, settings)
    tunable.running.settings = taken
    tunable.kit.player.retune(
        ducking=_ducking(taken.ducking, tunable.kit.rate), held=_held(taken.tool_sound, tunable.kit.rate)
    )
    tunable.kit.understanding.reroute(_routes(taken, tunable.kit.language))
    tunable.kit.input_processing.retune(taken.input_processing)
    await tunable.tunings.send(_tuning(taken))
    await tunable.events.send(
        Reconfigured(
            settle=taken.end_of_turn.settle,
            hold_music_delay=taken.hold_music.delay,
            unanswered_after=taken.assistant.claude_code.unanswered_after,
        )
    )
    logger.info(
        "reloaded settings handed to the input processing, listening, transcription, the mix, the voice and turn taking"
    )
    return taken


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


async def _greet(tunable: _Tunable, greeting: str) -> None:
    engine = tunable.kit.parts.engine
    if not await engine.ready():
        logger.info("the speech server is loading: what is heard is dropped until it is ready")
        await tunable.events.send(VoiceLoading())
    await engine.wait_until_ready()
    tunable.running.voice_ready = True
    logger.info("the speech server is ready: what is heard is taken from now on")
    await tunable.events.send(VoiceReady(sentences=sentences_of(tunable.kit.language.voice_ready)))
    await tunable.events.send(Asked(sentences=sentences_of(greeting), ending=False))
    await _revoice(tunable)


type Retune = Callable[[Settings], Awaitable[Settings]]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Hearing:
    events: ObjectSendStream[Event]
    utterances: ObjectSendStream[bytes]
    running: _Running
    player: Player
    understanding: Understanding
    language: LanguagePack
    orders: DirectOrders
    acknowledging: Acknowledging

    async def heard(self, each: Heard) -> None:
        await _route(each, self.events, self.utterances, self.running.settings.end_of_turn.silence, self.player)

    async def transcribed(self, text: str, *, noise: bool) -> None:
        ordered = None if noise else _ordering(self.orders.recognize(text))
        meaning = None if noise else self.understanding(text)
        stops = meaning is not None and meaning.stops
        answered = meaning is not None and meaning.answers
        approving = not noise and approves(text, self.language.approvals)
        if not noise and ordered is None and self.running.voice_ready:
            self.acknowledging.anticipate(text)
        await self.events.send(
            Transcribed(
                ordered=ordered,
                text=text,
                at=anyio.current_time(),
                noise=noise,
                stops=stops,
                answered=answered,
                approving=approving,
            )
        )


def _ordering(recognition: Recognition) -> Ordering | None:
    match recognition:
        case Order() | Unrunnable():
            return Ordering.NAMED
        case Unnamed():
            return Ordering.UNNAMED
        case NotAnOrder():
            return None


def _tool_commands(settings: Settings) -> tuple[ToolCommands, ...]:
    return tuple(
        ToolCommands(
            alias=tool.alias,
            commands=tuple(
                Command(name=each.tool.name, title=each.tool.title or each.tool.name, action=each.action)
                for each in accepted_commands(settings.command_sheets, tool)
            ),
        )
        for tool in declared_tools(settings)
    )


def _tool_watch(tools: tuple[ToolCommands, ...]) -> ToolWatch:
    watched = (watched_of(tool.alias, tuple(each.action for each in tool.commands)) for tool in tools)
    return ToolWatch(tools=tuple(each for each in watched if each is not None))


def _direct_orders(
    settings: Settings, language: LanguagePack, tools: tuple[ToolCommands, ...], watch: ToolWatch
) -> DirectOrders:
    grammar = hassil_grammar(language.code, language.orders, standard_domains(), names_of(tools))
    logger.info("direct orders: %d tools with %d accepted commands", len(tools), sum(len(t.commands) for t in tools))
    return DirectOrders(
        grammar=grammar,
        tools=tools,
        bus=SessionBus(timeout=settings.command_sheets.dbus.timeout),
        players=watch.running,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _RunningOrders:
    direct: DirectOrders

    async def run(self, words: str, /) -> str | None:
        match self.direct.recognize(words):
            case Order() as order:
                return await self._outcome(order)
            case Unrunnable(reason=reason):
                return reason
            case Unnamed() as unnamed:
                return await self.direct.run_unnamed(unnamed)
            case NotAnOrder():
                return "the words are no longer an order the bridge recognises"

    async def _outcome(self, order: Order) -> str | None:
        match await self.direct.run(order):
            case Done():
                return None
            case Failed(reason=reason):
                return reason


def _base_mouth(settings: Settings, side: AssistantSide, kit: _Kit) -> Mouth:
    parts = kit.parts
    understanding = kit.understanding
    return Mouth(
        voice=partial(voice_streamed, parts.engine),
        recordings=parts.recordings,
        speaker=kit.player.channel(Layer.VOICE),
        clip_speaker=kit.player.channel(Layer.CLIP),
        assistant=_FollowingStops(
            assistant=side.assistant,
            understanding=understanding,
            flag=StopFile(settings.assistant.claude_code.stop_flag),
        ),
        rate=kit.rate,
        clock=anyio.current_time,
        acknowledgement=SwitchedAcknowledgement(acknowledging=parts.acknowledging, clips=parts.clips),
        understood=_interpreting(understanding),
        announcement=parts.announcements,
        voice_lost=parts.announcements.voice_lost,
        settle=settings.end_of_turn.settle,
        hold_music=parts.hold_music,
        hold_music_delay=settings.hold_music.delay,
        unanswered=sentences_of(kit.language.unanswered),
        unanswered_after=settings.assistant.claude_code.unanswered_after,
        telemetry=kit.telemetry,
        said_aloud=kit.echo_filter.said,
        refuse_tools=StopFile(settings.assistant.claude_code.stop_flag).hoist,
        news=_news(kit.language),
        notification_voice=partial(voice_of, parts.engine),
        orders=_RunningOrders(direct=kit.orders),
        voice_ready=False,
        voice_starting=parts.announcements.voice_starting,
        startup_music=_startup_music(settings, kit.rate, kit.player.channel(Layer.MUSIC)),
    )


def _told_pauses(events: MemoryObjectSendStream[Event]) -> Pauses:
    def tell(pause: Pause, /) -> None:
        events.send_nowait(PlaybackPaused(at=pause.at) if pause.paused else PlaybackResumed(at=pause.at))

    return tell


async def converse(
    settings: Settings,
    language: LanguagePack,
    side: AssistantSide,
    transport: Transport,
    *,
    task_status: TaskStatus[Retune] = anyio.TASK_STATUS_IGNORED,
) -> None:
    events_in, events_out = anyio.create_memory_object_stream[Event](math.inf)
    frames_in, frames_out = anyio.create_memory_object_stream[Frame](math.inf)
    utterances_in, utterances_out = anyio.create_memory_object_stream[bytes](math.inf)
    recording = chosen_recording(settings.recording, transport.rate, anyio.current_time, time.time)
    input_processing = chosen_input(settings.input_processing, transport.rate)
    tunings_in, tunings_out = anyio.create_memory_object_stream[Tuning](math.inf)
    rebuilds_in, rebuilds_out = anyio.create_memory_object_stream[Mouth](math.inf)
    echo_filter = _SwitchedEcho(current=_echo_filter(settings))
    transcription = await _transcription(settings, language, transport.rate, echo_filter)
    player = Player(
        clock=anyio.current_time,
        reference=input_processing.played(recording.played),
        pauses=_told_pauses(events_in),
        mix=_mix(settings, transport.rate),
    )
    hold_music = _hold_music(settings, transport.rate, player.channel(Layer.MUSIC))
    understanding = await anyio.to_thread.run_sync(_understanding, settings, language)
    tools = _tool_commands(settings)
    watch = _tool_watch(tools)
    orders = _direct_orders(settings, language, tools, watch)
    telemetry = _SwitchedTelemetry(current=_telemetry_of(settings, language))
    running = _Running(settings=settings)
    acknowledging = Acknowledging()
    hearing = _Hearing(
        events=events_in,
        utterances=utterances_in,
        running=running,
        player=player,
        understanding=understanding,
        language=language,
        orders=orders,
        acknowledging=acknowledging,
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
        _closed_at_the_end(telemetry),
        openai_speech(
            _speech_setup(settings, language, transport.rate),
            _post_processing(settings.post_processing),
        ) as engine,
        anyio.create_task_group() as tasks,
    ):
        greeting = secrets.choice(language.greetings)
        parts = _Parts(
            engine=engine,
            clips=_clips(understanding, language, greeting),
            announcements=Announcements(wording=_wording(language)),
            recordings=ClipStream(
                source=audio_source(settings.clips.source, transport.rate),
                volume=settings.clips.volume,
                rate=transport.rate,
            ),
            hold_music=hold_music,
            target=engine,
            cache_directory=settings.cache_directory,
            revoicing=anyio.CancelScope(),
            acknowledging=acknowledging,
        )
        await _recorded_before(parts.announcements, engine, settings.cache_directory)
        kit = _Kit(
            language=language,
            rate=transport.rate,
            player=player,
            input_processing=input_processing,
            echo_filter=echo_filter,
            telemetry=telemetry,
            understanding=understanding,
            orders=orders,
            parts=parts,
        )
        tunable = _Tunable(
            kit=kit,
            running=running,
            tunings=tunings_in,
            events=events_in,
            base=_base_mouth(settings, side, kit),
            rebuilds=rebuilds_in,
            tasks=tasks,
        )

        _ = tasks.start_soon(
            carry,
            transport,
            player,
            recording.heard(input_processing.heard(frames_in.send)),
            _stalls_told(telemetry),
        )
        _ = tasks.start_soon(recording.keep)
        _ = tasks.start_soon(input_processing.follow)
        _ = tasks.start_soon(_relay_tools, settings.tool_sound, transport.rate, player.channel(Layer.TOOLS))
        _ = tasks.start_soon(
            listen,
            _ears(settings, transport.rate),
            with_pauses(frames_out, PATIENCE),
            hearing.heard,
            anyio.current_time,
            tunings_out,
        )
        _ = tasks.start_soon(transcribe_utterances, transcription, utterances_out, hearing.transcribed)
        _ = tasks.start_soon(hold_conversation, tunable.base, events_out, events_in.clone(), rebuilds_out)
        _ = tasks.start_soon(_relay_updates, side, events_in)
        _ = tasks.start_soon(_take_orders, settings.local_control, events_in)
        _ = tasks.start_soon(partial(watch_tools, watch, address=None))
        _ = tasks.start_soon(_greet, tunable, greeting)
        await switch_acknowledgement(acknowledging, settings.acknowledgement, _phrasing_wiring(tunable), tasks)
        task_status.started(partial(_retune, tunable))
