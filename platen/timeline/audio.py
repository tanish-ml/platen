"""Deterministic audio track synthesis, WAV loading, PCM mixing, and waveform export."""

from __future__ import annotations

import io
import math
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray

DEFAULT_SAMPLE_RATE: int = 44100


def _default_audio_clip_id() -> str:
    """Generate a fallback audio clip identifier."""
    return f"aclip_{uuid4().hex[:8]}"


def _db_to_linear(gain_db: float) -> float:
    """Convert decibel gain to a linear amplitude multiplier."""
    return float(10.0 ** (gain_db / 20.0))


@dataclass(slots=True)
class AudioClip:
    """Represent a mono float32 PCM audio clip placed on an ``AudioTrack``.

    Parameters
    ----------
    samples : NDArray[np.float32]
        1-D normalized mono PCM waveform in ``[-1.0, 1.0]``.
    sample_rate : int, default=44100
        Audio sample rate in Hz.
    start : float, default=0.0
        Clip start timestamp on the timeline in seconds.
    gain_db : float, default=0.0
        Volume gain offset in decibels.
    fade_in : float, default=0.0
        Linear fade-in envelope duration in seconds.
    fade_out : float, default=0.0
        Linear fade-out envelope duration in seconds.
    label : str, default=""
        Human-readable label describing the audio asset.
    id : str, optional
        Unique clip identifier.
    """

    samples: NDArray[np.float32]
    sample_rate: int = DEFAULT_SAMPLE_RATE
    start: float = 0.0
    gain_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    label: str = ""
    id: str = field(default_factory=_default_audio_clip_id)

    def __post_init__(self) -> None:
        """Validate sample rate, start time, and fade envelopes."""
        if self.sample_rate <= 0:
            raise ValueError(f"sample_rate must be > 0, got {self.sample_rate}.")
        if self.start < 0.0:
            raise ValueError(f"AudioClip start must be >= 0.0, got {self.start}.")
        if self.fade_in < 0.0 or self.fade_out < 0.0:
            raise ValueError("fade_in and fade_out must be >= 0.0.")

    @property
    def duration(self) -> float:
        """Return clip duration in seconds."""
        return float(self.samples.shape[0]) / float(self.sample_rate)

    @property
    def end(self) -> float:
        """Return clip end timestamp in seconds."""
        return self.start + self.duration

    @classmethod
    def tone(
        cls,
        freq_hz: float = 440.0,
        duration: float = 1.0,
        *,
        start: float = 0.0,
        gain_db: float = -6.0,
        fade_in: float = 0.05,
        fade_out: float = 0.05,
        waveform: str = "sine",
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        label: str = "tone",
        id: str | None = None,
    ) -> AudioClip:
        """Synthesize a deterministic procedural UI tone or ambient chord bed.

        Parameters
        ----------
        freq_hz : float, default=440.0
            Fundamental frequency in Hz.
        duration : float, default=1.0
            Duration in seconds (must be ``> 0.0``).
        start : float, default=0.0
            Start timestamp in seconds.
        gain_db : float, default=-6.0
            Volume gain in decibels.
        fade_in : float, default=0.05
            Fade-in duration in seconds.
        fade_out : float, default=0.05
            Fade-out duration in seconds.
        waveform : str, default="sine"
            Synthesis mode (``"sine"`` or ``"chord"`` for a warm major triad bed).
        sample_rate : int, default=44100
            Sample rate in Hz.
        label : str, default="tone"
            Descriptive label.
        id : str or None, default=None
            Optional deterministic clip ID.

        Returns
        -------
        AudioClip
            Synthesized mono float32 ``AudioClip``.
        """
        if duration <= 0.0:
            raise ValueError(f"duration must be > 0.0, got {duration}.")
        if waveform not in {"sine", "chord"}:
            raise ValueError(f"waveform must be 'sine' or 'chord', got {waveform!r}.")
        n_samples = max(1, round(duration * sample_rate))
        t = np.arange(n_samples, dtype=np.float32) / float(sample_rate)
        if waveform == "chord":
            sig = (
                0.5 * np.sin(2.0 * math.pi * freq_hz * t)
                + 0.3 * np.sin(2.0 * math.pi * (freq_hz * 1.25) * t)
                + 0.2 * np.sin(2.0 * math.pi * (freq_hz * 1.5) * t)
            )
        else:
            sig = np.sin(2.0 * math.pi * freq_hz * t)
        return cls(
            samples=sig.astype(np.float32),
            sample_rate=sample_rate,
            start=start,
            gain_db=gain_db,
            fade_in=fade_in,
            fade_out=fade_out,
            label=label,
            id=id if id is not None else _default_audio_clip_id(),
        )

    @classmethod
    def whoosh(
        cls,
        duration: float = 0.6,
        *,
        start: float = 0.0,
        gain_db: float = -8.0,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        seed: int = 42,
        label: str = "whoosh",
        id: str | None = None,
    ) -> AudioClip:
        """Synthesize a deterministic procedural transition whoosh in pure NumPy."""
        if duration <= 0.0:
            raise ValueError(f"duration must be > 0.0, got {duration}.")
        n_samples = max(1, round(duration * sample_rate))
        rng = np.random.default_rng(seed)
        noise = rng.uniform(-1.0, 1.0, size=n_samples).astype(np.float32)
        # Smooth moving-average low-pass + Hann envelope for a soft cinematic sweep.
        kernel = np.ones(15, dtype=np.float32) / 15.0
        filtered = np.convolve(noise, kernel, mode="same").astype(np.float32)
        env = np.hanning(n_samples).astype(np.float32)
        return cls(
            samples=(filtered * env).astype(np.float32),
            sample_rate=sample_rate,
            start=start,
            gain_db=gain_db,
            fade_in=0.02,
            fade_out=0.04,
            label=label,
            id=id if id is not None else _default_audio_clip_id(),
        )

    @classmethod
    def pulse(
        cls,
        bpm: float = 120.0,
        duration: float = 2.0,
        *,
        freq_hz: float = 110.0,
        start: float = 0.0,
        gain_db: float = -6.0,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        label: str = "pulse",
        id: str | None = None,
    ) -> AudioClip:
        """Synthesize a rhythmic beat-locked kick/pulse track at ``bpm`` beats per minute."""
        if bpm <= 0.0 or duration <= 0.0:
            raise ValueError("bpm and duration must be > 0.0.")
        n_samples = max(1, round(duration * sample_rate))
        sig = np.zeros(n_samples, dtype=np.float32)
        interval_s = 60.0 / bpm
        hit_len = max(1, round(0.12 * sample_rate))
        t_hit = np.arange(hit_len, dtype=np.float32) / float(sample_rate)
        hit_wave = (np.sin(2.0 * math.pi * freq_hz * t_hit) * np.exp(-22.0 * t_hit)).astype(
            np.float32
        )
        beat_t = 0.0
        while beat_t < duration:
            idx = round(beat_t * sample_rate)
            end = min(n_samples, idx + hit_len)
            if idx < end:
                sig[idx:end] += hit_wave[: end - idx]
            beat_t += interval_s
        return cls(
            samples=np.clip(sig, -1.0, 1.0).astype(np.float32),
            sample_rate=sample_rate,
            start=start,
            gain_db=gain_db,
            fade_in=0.0,
            fade_out=0.02,
            label=label,
            id=id if id is not None else _default_audio_clip_id(),
        )

    @classmethod
    def from_wav(
        cls,
        path: str | Path,
        *,
        start: float = 0.0,
        gain_db: float = 0.0,
        fade_in: float = 0.0,
        fade_out: float = 0.0,
        label: str | None = None,
        id: str | None = None,
    ) -> AudioClip:
        """Load a 16-bit PCM ``.wav`` file into a normalized mono ``AudioClip``."""
        wav_path = Path(path)
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
        if sampwidth == 2:
            data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sampwidth == 1:
            data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes.")
        if n_channels > 1:
            data = data.reshape(-1, n_channels).mean(axis=1)
        return cls(
            samples=data.astype(np.float32),
            sample_rate=sr,
            start=start,
            gain_db=gain_db,
            fade_in=fade_in,
            fade_out=fade_out,
            label=label if label is not None else wav_path.name,
            id=id if id is not None else _default_audio_clip_id(),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize audio clip timing and gain metadata (excluding raw PCM bytes)."""
        return {
            "id": self.id,
            "label": self.label,
            "start": self.start,
            "duration": round(self.duration, 4),
            "end": round(self.end, 4),
            "sample_rate": self.sample_rate,
            "gain_db": self.gain_db,
            "fade_in": self.fade_in,
            "fade_out": self.fade_out,
        }


@dataclass(slots=True)
class AudioTrack:
    """Mix multiple ``AudioClip`` assets deterministically into a mono PCM WAV buffer.

    Parameters
    ----------
    id : str, default="audio_main"
        Track identifier.
    sample_rate : int, default=44100
        Target mix sample rate in Hz.
    clips : list[AudioClip], optional
        Ordered list of audio clips mixed onto this track.
    """

    id: str = "audio_main"
    sample_rate: int = DEFAULT_SAMPLE_RATE
    clips: list[AudioClip] = field(default_factory=list)

    def add_clip(self, clip: AudioClip) -> AudioClip:
        """Append ``clip`` to this audio track and return it."""
        self.clips.append(clip)
        return clip

    def mix_samples(self, total_duration: float) -> NDArray[np.float32]:
        """Mix all audio clips into a clipped ``[-1.0, 1.0]`` float32 mono buffer."""
        dur = max(total_duration, max((c.end for c in self.clips), default=0.0))
        total_n = max(1, round(dur * self.sample_rate))
        mix = np.zeros(total_n, dtype=np.float32)

        for clip in self.clips:
            pcm = clip.samples.astype(np.float32, copy=True)
            if clip.sample_rate != self.sample_rate and pcm.shape[0] > 1:
                target_len = max(
                    1, round(pcm.shape[0] * self.sample_rate / float(clip.sample_rate))
                )
                old_x = np.linspace(0.0, 1.0, num=pcm.shape[0], dtype=np.float32)
                new_x = np.linspace(0.0, 1.0, num=target_len, dtype=np.float32)
                pcm = np.interp(new_x, old_x, pcm).astype(np.float32)

            n = pcm.shape[0]
            if clip.fade_in > 0.0:
                fi_n = min(n, max(1, round(clip.fade_in * self.sample_rate)))
                pcm[:fi_n] *= np.linspace(0.0, 1.0, num=fi_n, dtype=np.float32)
            if clip.fade_out > 0.0:
                fo_n = min(n, max(1, round(clip.fade_out * self.sample_rate)))
                pcm[n - fo_n :] *= np.linspace(1.0, 0.0, num=fo_n, dtype=np.float32)

            pcm *= _db_to_linear(clip.gain_db)
            start_idx = max(0, round(clip.start * self.sample_rate))
            end_idx = min(total_n, start_idx + n)
            if start_idx < end_idx:
                mix[start_idx:end_idx] += pcm[: end_idx - start_idx]

        return np.clip(mix, -1.0, 1.0)

    def render_wav_bytes(self, total_duration: float) -> bytes:
        """Render the mixed audio track into an in-memory 16-bit PCM WAV byte buffer."""
        mix = self.mix_samples(total_duration)
        int16_pcm = np.clip(np.round(mix * 32767.0), -32768, 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(int16_pcm.tobytes())
        return buf.getvalue()

    def to_dict(self) -> dict[str, Any]:
        """Serialize audio track metadata and clip list into a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "sample_rate": self.sample_rate,
            "clip_count": len(self.clips),
            "clips": [c.to_dict() for c in self.clips],
        }


def detect_beats(
    source: AudioClip | AudioTrack,
    *,
    threshold: float = 0.35,
    min_interval: float = 0.2,
    duration: float | None = None,
) -> list[float]:
    """Detect rhythmic energy onset timestamps (in seconds) from an ``AudioClip`` or track."""
    if isinstance(source, AudioClip):
        samples = np.asarray(source.samples, dtype=np.float32)
        sr = source.sample_rate
        offset = source.start
    else:
        track_dur = max((c.end for c in source.clips), default=0.1)
        dur = duration if duration is not None else max(0.1, track_dur)
        samples = source.mix_samples(dur)
        sr = source.sample_rate
        offset = 0.0

    if samples.size == 0:
        return []
    win = max(1, round(0.02 * sr))
    n_frames = samples.size // win
    if n_frames == 0:
        return []
    reshaped = samples[: n_frames * win].reshape(n_frames, win)
    rms = np.sqrt(np.mean(reshaped * reshaped, axis=1))
    peak = float(np.max(rms))
    if peak <= 1e-6:
        return []
    norm = rms / peak

    beats: list[float] = []
    last_t = -min_interval
    for i in range(n_frames):
        t_sec = offset + (i * win) / float(sr)
        is_onset = bool(norm[i] >= threshold and (i == 0 or norm[i] >= norm[i - 1]))
        if is_onset and (t_sec - last_t) >= min_interval:
            beats.append(round(t_sec, 4))
            last_t = t_sec
    return beats


def pulse_on_beats(
    timeline: Any,
    beats: list[float],
    *,
    base_zoom: float = 1.0,
    zoom_boost: float = 0.06,
    pulse_duration: float = 0.16,
) -> list[float]:
    """Snap ``Camera2D`` zoom-pulse keyframes onto each beat timestamp in ``beats``."""
    applied: list[float] = []
    for bt in beats:
        t0 = max(0.0, float(bt))
        t_peak = t0 + pulse_duration * 0.35
        t_end = t0 + pulse_duration
        timeline.camera.add_keyframe(t0, zoom=base_zoom, easing="ease_out")
        timeline.camera.add_keyframe(t_peak, zoom=base_zoom + zoom_boost, easing="ease_in_out")
        timeline.camera.add_keyframe(t_end, zoom=base_zoom, easing="ease_out")
        applied.append(t0)
    return applied


__all__ = [
    "DEFAULT_SAMPLE_RATE",
    "AudioClip",
    "AudioTrack",
    "detect_beats",
    "pulse_on_beats",
]
