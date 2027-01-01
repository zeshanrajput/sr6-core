"""
Subcommand: `sr6 media repaint`

Surgical local audio inpainting powered by an isolated sibling installation of
ACE-Step 1.5 (`C:\\GitHub\\ACE-Step-1.5` by default).

Guarantees:
- Serializes VRAM access via `GPUResourceLock` (`~/.sr6/gpu.lock`).
- Runs with `offload_to_cpu=True` and `use_tiled_decode=True`, skipping the
  5Hz LLM (`repaint` is in ACE-Step's `DIRECT_CONDITIONING_TASKS`).
- Splices each repainted region back into the lossless-decoded 48 kHz source
  PCM with RMS loudness matching and a raised-cosine crossfade so 100% of
  samples outside the edit windows stay bit-identical to the original master.
- Supports `--phonetic-sub ORIG=PHONETIC` applied strictly to ACE-Step
  conditioning lyrics, while cloning canonical MP4 atoms (`©lyr`, `covr`, etc.)
  from the source `.m4a` onto the final `.m4a` output.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from sr6core.media.gpu_lock import GPUResourceLock

DEFAULT_ACESTEP_ROOT = Path("C:/GitHub/ACE-Step-1.5")
DEFAULT_SAMPLE_RATE = 48000
CANONICAL_MP4_ATOMS = (
    "\xa9nam",
    "\xa9ART",
    "aART",
    "\xa9alb",
    "\xa9day",
    "\xa9gen",
    "\xa9lyr",
    "covr",
)


@dataclass(frozen=True)
class RepaintSpan:
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


def parse_repaint_span(spec: str) -> Tuple[float, float]:
    """Parse a `'START:END'` timestamp span in seconds and validate bounds."""
    raw = (spec or "").strip()
    if ":" not in raw:
        raise ValueError(f"Invalid repaint span {spec!r}; expected 'START:END' in seconds.")
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid repaint span {spec!r}; expected exactly one ':'.")
    try:
        start_s = float(parts[0].strip())
        end_s = float(parts[1].strip())
    except ValueError as exc:
        raise ValueError(f"Invalid numeric values in repaint span {spec!r}.") from exc
    if start_s < 0.0:
        raise ValueError(f"Repaint span start must be >= 0.0 (got {start_s}).")
    if end_s <= start_s:
        raise ValueError(f"Repaint span end ({end_s}) must be greater than start ({start_s}).")
    return start_s, end_s


def parse_seeds(spec: str) -> List[int]:
    """Parse a comma-separated list of integer seeds (e.g. `'42,101,403,2081'`)."""
    seeds: List[int] = []
    for token in (spec or "").split(","):
        t = token.strip()
        if not t:
            continue
        seeds.append(int(t))
    if not seeds:
        raise ValueError("Provide at least one integer seed via --seeds.")
    return seeds


def _match_case(template: str, replacement: str) -> str:
    if template.isupper():
        return replacement.upper()
    if template[:1].isupper() and template[1:].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def apply_phonetic_subs(lyrics: str, subs: Sequence[str]) -> str:
    """Apply `'ORIG=PHONETIC'` word-boundary substitutions to conditioning lyrics only."""
    updated = lyrics
    for item in subs:
        if "=" not in item:
            raise ValueError(f"Invalid --phonetic-sub {item!r}; expected 'ORIG=PHONETIC'.")
        orig, phonetic = item.split("=", 1)
        orig = orig.strip()
        phonetic = phonetic.strip()
        if not orig or not phonetic:
            raise ValueError(f"Invalid --phonetic-sub {item!r}; both sides must be non-empty.")
        pattern = re.compile(rf"\b{re.escape(orig)}\b", re.IGNORECASE)
        updated = pattern.sub(lambda m, rep=phonetic: _match_case(m.group(0), rep), updated)
    return updated


def splice_repainted_segment(
    orig_pcm: np.ndarray,
    gen_pcm: np.ndarray,
    sample_rate: int,
    start_s: float,
    end_s: float,
    crossfade_s: float = 0.030,
    match_rms: bool = True,
    max_gain_db: float = 6.0,
) -> np.ndarray:
    """Splice `gen_pcm[start_s:end_s]` into `orig_pcm` with RMS match & raised-cosine crossfade.

    Samples outside `[start_idx - cf_samples, end_idx + cf_samples]` are copied
    verbatim from `orig_pcm` with zero floating-point modification.
    """
    if sample_rate <= 0:
        raise ValueError(f"sample_rate must be positive (got {sample_rate}).")
    if end_s <= start_s or start_s < 0.0:
        raise ValueError(f"Invalid splice range [{start_s}, {end_s}].")

    orig = np.asarray(orig_pcm, dtype=np.float32)
    gen = np.asarray(gen_pcm, dtype=np.float32)
    if orig.ndim == 1:
        orig = orig[:, None]
    if gen.ndim == 1:
        gen = gen[:, None]
    if orig.shape[1] != gen.shape[1]:
        raise ValueError(
            f"Channel mismatch: orig has {orig.shape[1]} channel(s), gen has {gen.shape[1]}."
        )

    n_samples, n_channels = orig.shape
    if gen.shape[0] < n_samples:
        pad = np.zeros((n_samples - gen.shape[0], n_channels), dtype=np.float32)
        gen = np.concatenate([gen, pad], axis=0)
    elif gen.shape[0] > n_samples:
        gen = gen[:n_samples]

    start_idx = max(0, min(int(round(start_s * sample_rate)), n_samples))
    end_idx = max(start_idx, min(int(round(end_s * sample_rate)), n_samples))
    if end_idx == start_idx:
        return orig.copy()

    cf_samples = max(0, int(round(max(0.0, crossfade_s) * sample_rate)))
    fade_start = max(0, start_idx - cf_samples)
    fade_end = min(n_samples, end_idx + cf_samples)

    gen_seg = gen[fade_start:fade_end].copy()
    local_start = start_idx - fade_start
    local_end = end_idx - fade_start

    if match_rms:
        orig_core = orig[start_idx:end_idx]
        gen_core = gen_seg[local_start:local_end]
        rms_orig = float(np.sqrt(np.mean(np.square(orig_core))))
        rms_gen = float(np.sqrt(np.mean(np.square(gen_core))))
        if rms_orig > 1e-4 and rms_gen > 1e-4:
            min_gain = 10.0 ** (-abs(max_gain_db) / 20.0)
            max_gain = 10.0 ** (abs(max_gain_db) / 20.0)
            gain = float(np.clip(rms_orig / rms_gen, min_gain, max_gain))
            gen_seg *= gain

    seg_peak = float(np.max(np.abs(gen_seg))) if gen_seg.size else 0.0
    if seg_peak > 0.98:
        gen_seg *= 0.98 / seg_peak

    win_len = fade_end - fade_start
    mask = np.zeros(win_len, dtype=np.float32)
    mask[local_start:local_end] = 1.0

    ramp_in_len = local_start
    if ramp_in_len > 0:
        t_in = np.linspace(0.0, 1.0, ramp_in_len + 2, dtype=np.float32)[1:-1]
        mask[:local_start] = 0.5 - 0.5 * np.cos(np.pi * t_in)

    ramp_out_len = win_len - local_end
    if ramp_out_len > 0:
        t_out = np.linspace(0.0, 1.0, ramp_out_len + 2, dtype=np.float32)[1:-1]
        mask[local_end:] = 0.5 + 0.5 * np.cos(np.pi * t_out)

    out = orig.copy()
    m = mask[:, None]
    out[fade_start:fade_end] = orig[fade_start:fade_end] * (1.0 - m) + gen_seg * m
    return out


def _align_length(arr: np.ndarray, n_samples: int, n_channels: int) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float32)
    if a.ndim == 1:
        a = a[:, None]
    if a.shape[1] != n_channels:
        raise ValueError(f"Channel mismatch: expected {n_channels}, got {a.shape[1]}.")
    if a.shape[0] < n_samples:
        pad = np.zeros((n_samples - a.shape[0], n_channels), dtype=np.float32)
        return np.concatenate([a, pad], axis=0)
    return a[:n_samples].copy()


def _bandpass_fft(sig: np.ndarray, sample_rate: int, lo_hz: float = 300.0, hi_hz: float = 9000.0) -> np.ndarray:
    n = sig.shape[0]
    if n == 0:
        return sig
    freqs = np.fft.rfftfreq(n, 1.0 / sample_rate)
    spec = np.fft.rfft(sig)
    mask = np.zeros_like(freqs, dtype=np.float32)
    in_band = (freqs >= lo_hz) & (freqs <= hi_hz)
    mask[in_band] = 1.0
    # Smooth 40 Hz / 1 kHz roll-offs to avoid ringing
    lo_t = (freqs >= lo_hz * 0.7) & (freqs < lo_hz)
    if np.any(lo_t):
        mask[lo_t] = 0.5 - 0.5 * np.cos(np.pi * (freqs[lo_t] - lo_hz * 0.7) / (lo_hz * 0.3))
    hi_t = (freqs > hi_hz) & (freqs <= hi_hz * 1.2)
    if np.any(hi_t):
        mask[hi_t] = 0.5 + 0.5 * np.cos(np.pi * (freqs[hi_t] - hi_hz) / (hi_hz * 0.2))
    return np.fft.irfft(spec * mask, n=n).astype(np.float32)


def _match_vocal_eq(
    gen_vox: np.ndarray,
    orig_vox: np.ndarray,
    sample_rate: int,
    start_idx: int,
    end_idx: int,
    max_eq_db: float = 4.5,
) -> np.ndarray:
    """Apply smooth zero-phase ~1/3-octave EQ match from `orig_vox` onto `gen_vox`."""
    n = gen_vox.shape[0]
    if end_idx <= start_idx or n == 0:
        return gen_vox
    o_mid = 0.5 * (orig_vox[start_idx:end_idx, 0] + orig_vox[start_idx:end_idx, 1])
    g_mid = 0.5 * (gen_vox[start_idx:end_idx, 0] + gen_vox[start_idx:end_idx, 1])
    seg_len = max(end_idx - start_idx, 2048)
    freqs_seg = np.fft.rfftfreq(seg_len, 1.0 / sample_rate)
    mag_o = np.abs(np.fft.rfft(o_mid, n=seg_len)) + 1e-6
    mag_g = np.abs(np.fft.rfft(g_mid, n=seg_len)) + 1e-6

    # ~1/3-octave log-frequency smoothing across 120 Hz .. 14 kHz
    gain_seg = np.ones_like(freqs_seg, dtype=np.float32)
    min_g = 10.0 ** (-abs(max_eq_db) / 20.0)
    max_g = 10.0 ** (abs(max_eq_db) / 20.0)
    log_centers = np.geomspace(120.0, 14000.0, 28)
    ratio_centers = np.ones_like(log_centers, dtype=np.float32)
    for i, fc in enumerate(log_centers):
        lo = fc / (2.0 ** (1.0 / 6.0))
        hi = fc * (2.0 ** (1.0 / 6.0))
        m = (freqs_seg >= lo) & (freqs_seg <= hi)
        if np.any(m):
            eo = float(np.sqrt(np.mean(mag_o[m] ** 2)))
            eg = float(np.sqrt(np.mean(mag_g[m] ** 2)))
            if eo > 1e-5 and eg > 1e-5:
                ratio_centers[i] = float(np.clip(eo / eg, min_g, max_g))
    active = (freqs_seg >= 100.0) & (freqs_seg <= 15000.0)
    if np.any(active):
        gain_seg[active] = np.interp(
            np.log(freqs_seg[active]),
            np.log(log_centers),
            ratio_centers,
        ).astype(np.float32)

    freqs_full = np.fft.rfftfreq(n, 1.0 / sample_rate)
    gain_full = np.interp(freqs_full, freqs_seg, gain_seg, left=1.0, right=1.0).astype(np.float32)
    out = np.empty_like(gen_vox, dtype=np.float32)
    for ch in range(gen_vox.shape[1]):
        out[:, ch] = np.fft.irfft(np.fft.rfft(gen_vox[:, ch]) * gain_full, n=n).astype(np.float32)
    return out


def _match_vocal_mid_side_and_tail(
    gen_vox: np.ndarray,
    orig_vox: np.ndarray,
    sample_rate: int,
    start_idx: int,
    end_idx: int,
    max_gain_db: float = 6.0,
) -> np.ndarray:
    """Match vocal Mid/Side RMS to `orig_vox` and add subtle stereo width + hall tail when narrow."""
    if gen_vox.shape[1] != 2 or end_idx <= start_idx:
        return gen_vox
    o_m = 0.5 * (orig_vox[:, 0] + orig_vox[:, 1])
    o_s = 0.5 * (orig_vox[:, 0] - orig_vox[:, 1])
    g_m = 0.5 * (gen_vox[:, 0] + gen_vox[:, 1])
    g_s = 0.5 * (gen_vox[:, 0] - gen_vox[:, 1])

    rms_om = float(np.sqrt(np.mean(np.square(o_m[start_idx:end_idx]))))
    rms_gm = float(np.sqrt(np.mean(np.square(g_m[start_idx:end_idx]))))
    if rms_om > 1e-4 and rms_gm > 1e-4:
        min_g = 10.0 ** (-abs(max_gain_db) / 20.0)
        max_g = 10.0 ** (abs(max_gain_db) / 20.0)
        g_m = g_m * float(np.clip(rms_om / rms_gm, min_g, max_g))

    rms_os = float(np.sqrt(np.mean(np.square(o_s[start_idx:end_idx]))))
    rms_gs = float(np.sqrt(np.mean(np.square(g_s[start_idx:end_idx]))))
    if rms_os > 1e-4:
        if rms_gs < rms_os * 0.90:
            # Decorrelated stereo micro-doubler (9ms / 14ms Haas) + short 0.38s stereo hall tail
            bp = _bandpass_fft(g_m, sample_rate, 300.0, 9000.0)
            d1 = max(1, int(round(0.009 * sample_rate)))
            d2 = max(1, int(round(0.014 * sample_rate)))
            haas = np.zeros_like(bp)
            if bp.shape[0] > d2:
                haas[d1:] += bp[:-d1]
                haas[d2:] -= bp[:-d2]
            haas_rms = float(np.sqrt(np.mean(np.square(haas[start_idx:end_idx])))) + 1e-9

            # Short deterministic stereo hall tail
            tail_len = max(16, int(round(0.38 * sample_rate)))
            rng = np.random.default_rng(0)
            t_arr = np.arange(tail_len, dtype=np.float32) / float(sample_rate)
            ir = rng.standard_normal(tail_len).astype(np.float32) * np.exp(-t_arr * 8.5)
            ir = _bandpass_fft(ir, sample_rate, 400.0, 8000.0)
            ir /= float(np.sqrt(np.mean(np.square(ir)))) + 1e-9
            n_fft = 1 << (bp.shape[0] + tail_len - 1).bit_length()
            tail = np.fft.irfft(np.fft.rfft(bp, n=n_fft) * np.fft.rfft(ir, n=n_fft), n=n_fft)[: bp.shape[0]].astype(np.float32)
            tail_rms = float(np.sqrt(np.mean(np.square(tail[start_idx:end_idx])))) + 1e-9

            synth_side = 0.65 * (haas / haas_rms) + 0.35 * (tail / tail_rms)
            synth_rms = float(np.sqrt(np.mean(np.square(synth_side[start_idx:end_idx])))) + 1e-9
            synth_side = synth_side * (float(np.sqrt(max(0.0, rms_os ** 2 - rms_gs ** 2))) / synth_rms)
            g_s = g_s + synth_side
        elif rms_gs > 1e-4:
            g_s = g_s * float(np.clip(rms_os / rms_gs, 10.0 ** (-8.0 / 20.0), 10.0 ** (8.0 / 20.0)))

    return np.stack([g_m + g_s, g_m - g_s], axis=1).astype(np.float32)


def compose_vocal_stem_mix(
    orig_backing: np.ndarray,
    orig_vocals: np.ndarray,
    gen_vocals: np.ndarray,
    sample_rate: int,
    rel_start_s: float,
    rel_end_s: float,
    crossfade_s: float = 0.030,
    match_rms: bool = True,
    max_gain_db: float = 6.0,
    match_eq: bool = True,
    match_stereo: bool = True,
) -> np.ndarray:
    """Replace only the vocal stem inside `[rel_start_s, rel_end_s]` over untouched backing."""
    backing = np.asarray(orig_backing, dtype=np.float32)
    if backing.ndim == 1:
        backing = backing[:, None]
    n_samples, n_channels = backing.shape
    v_orig = _align_length(orig_vocals, n_samples, n_channels)
    v_gen = _align_length(gen_vocals, n_samples, n_channels)

    start_idx = max(0, min(int(round(rel_start_s * sample_rate)), n_samples))
    end_idx = max(start_idx, min(int(round(rel_end_s * sample_rate)), n_samples))
    if end_idx == start_idx:
        return backing + v_orig

    if match_eq:
        v_gen = _match_vocal_eq(v_gen, v_orig, sample_rate, start_idx, end_idx)

    if match_stereo and n_channels == 2:
        v_gen = _match_vocal_mid_side_and_tail(v_gen, v_orig, sample_rate, start_idx, end_idx, max_gain_db=max_gain_db)
    elif match_rms:
        rms_orig = float(np.sqrt(np.mean(np.square(v_orig[start_idx:end_idx]))))
        rms_gen = float(np.sqrt(np.mean(np.square(v_gen[start_idx:end_idx]))))
        if rms_orig > 1e-4 and rms_gen > 1e-4:
            min_gain = 10.0 ** (-abs(max_gain_db) / 20.0)
            max_gain = 10.0 ** (abs(max_gain_db) / 20.0)
            gain = float(np.clip(rms_orig / rms_gen, min_gain, max_gain))
            v_gen = v_gen * gain

    vocal_mix = splice_repainted_segment(
        orig_pcm=v_orig,
        gen_pcm=v_gen,
        sample_rate=sample_rate,
        start_s=rel_start_s,
        end_s=rel_end_s,
        crossfade_s=crossfade_s,
        match_rms=False,
    )
    return backing + vocal_mix


def separate_vocals_demucs(
    wav_path: Path,
    out_dir: Path,
    model: str = "htdemucs_ft",
) -> Tuple[Path, Path]:
    """Run Demucs two-stem vocal separation on `wav_path` under `GPUResourceLock`."""
    if importlib.util.find_spec("demucs") is None:
        raise RuntimeError(
            "demucs is not installed in this environment. "
            "Run with: uv run --extra media sr6 media repaint --vocal-only ..."
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    with GPUResourceLock():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "demucs",
                "-n",
                model,
                "--two-stems=vocals",
                "--float32",
                "-o",
                str(out_dir),
                str(wav_path),
            ],
            check=True,
        )
    stem_dir = out_dir / model / wav_path.stem
    vocals_wav = stem_dir / "vocals.wav"
    no_vocals_wav = stem_dir / "no_vocals.wav"
    if not vocals_wav.is_file() or not no_vocals_wav.is_file():
        raise FileNotFoundError(f"Expected Demucs stems missing under {stem_dir}")
    return vocals_wav, no_vocals_wav


def combine_vocal_stem_patch(
    orig_pcm: np.ndarray,
    gen_pcm: np.ndarray,
    sample_rate: int,
    start_s: float,
    end_s: float,
    work_dir: Path,
    pad_s: float = 10.0,
    crossfade_s: float = 0.030,
    match_rms: bool = True,
    max_gain_db: float = 6.0,
    demucs_model: str = "htdemucs_ft",
) -> np.ndarray:
    """Splice only ACE-Step's vocal stem over FlowMusic's original backing inside `[start_s, end_s]`."""
    orig = np.asarray(orig_pcm, dtype=np.float32)
    if orig.ndim == 1:
        orig = orig[:, None]
    n_samples, n_channels = orig.shape
    gen = _align_length(gen_pcm, n_samples, n_channels)

    dur_s = n_samples / float(sample_rate)
    ctx_start_s = max(0.0, start_s - max(0.0, pad_s))
    ctx_end_s = min(dur_s, end_s + max(0.0, pad_s))
    ctx_start_i = int(round(ctx_start_s * sample_rate))
    ctx_end_i = int(round(ctx_end_s * sample_rate))
    ctx_len = ctx_end_i - ctx_start_i

    work_dir.mkdir(parents=True, exist_ok=True)
    orig_ctx_wav = work_dir / "orig_ctx.wav"
    gen_ctx_wav = work_dir / "gen_ctx.wav"
    write_wav_f32(orig_ctx_wav, orig[ctx_start_i:ctx_end_i], sample_rate=sample_rate)
    write_wav_f32(gen_ctx_wav, gen[ctx_start_i:ctx_end_i], sample_rate=sample_rate)

    stems_out = work_dir / "stems"
    orig_vocals_wav, orig_backing_wav = separate_vocals_demucs(orig_ctx_wav, stems_out, model=demucs_model)
    gen_vocals_wav, _ = separate_vocals_demucs(gen_ctx_wav, stems_out, model=demucs_model)

    orig_vocals = _align_length(decode_audio_f32(orig_vocals_wav, sample_rate, n_channels), ctx_len, n_channels)
    orig_backing = _align_length(decode_audio_f32(orig_backing_wav, sample_rate, n_channels), ctx_len, n_channels)
    gen_vocals = _align_length(decode_audio_f32(gen_vocals_wav, sample_rate, n_channels), ctx_len, n_channels)

    patch_ctx = compose_vocal_stem_mix(
        orig_backing=orig_backing,
        orig_vocals=orig_vocals,
        gen_vocals=gen_vocals,
        sample_rate=sample_rate,
        rel_start_s=start_s - ctx_start_s,
        rel_end_s=end_s - ctx_start_s,
        crossfade_s=crossfade_s,
        match_rms=match_rms,
        max_gain_db=max_gain_db,
    )
    patch_full = orig.copy()
    patch_full[ctx_start_i:ctx_end_i] = patch_ctx

    return splice_repainted_segment(
        orig_pcm=orig,
        gen_pcm=patch_full,
        sample_rate=sample_rate,
        start_s=start_s,
        end_s=end_s,
        crossfade_s=crossfade_s,
        match_rms=False,
    )


def decode_audio_f32(audio_path: Path, sample_rate: int = DEFAULT_SAMPLE_RATE, channels: int = 2) -> np.ndarray:
    """Decode any FFmpeg-readable audio file to float32 PCM `[samples, channels]`."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-f",
            "f32le",
            "-acodec",
            "pcm_f32le",
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "pipe:1",
        ],
        check=True,
        capture_output=True,
    )
    arr = np.frombuffer(proc.stdout, dtype=np.float32)
    if arr.size == 0:
        raise RuntimeError(f"FFmpeg decoded zero samples from {audio_path}")
    return arr.reshape((-1, channels)).copy()


def write_wav_f32(wav_path: Path, pcm: np.ndarray, sample_rate: int = DEFAULT_SAMPLE_RATE) -> None:
    """Write a float32 stereo PCM array `[samples, channels]` to an IEEE-float WAV via FFmpeg."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(pcm, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr[:, None]
    channels = arr.shape[1]
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-i",
            "pipe:0",
            "-c:a",
            "pcm_f32le",
            str(wav_path),
        ],
        input=arr.tobytes(),
        check=True,
        capture_output=True,
    )


def clone_mp4_atoms(
    src_m4a: Path,
    dst_m4a: Path,
    lyrics_override: Optional[str] = None,
) -> None:
    """Copy canonical Sixth World MP4 metadata atoms from `src_m4a` to `dst_m4a`."""
    from mutagen.mp4 import MP4

    src = MP4(str(src_m4a))
    dst = MP4(str(dst_m4a))
    dst.delete()
    src_tags = src.tags or {}
    for atom in CANONICAL_MP4_ATOMS:
        if atom in src_tags:
            dst[atom] = list(src_tags[atom])
    if "\xa9day" not in (dst.tags or {}):
        dst["\xa9day"] = ["2081"]
    if lyrics_override is not None:
        dst["\xa9lyr"] = [lyrics_override]
    dst.save()


def encode_and_tag_output(
    wav_path: Path,
    out_path: Path,
    src_audio: Optional[Path] = None,
    lyrics_override: Optional[str] = None,
    bitrate: str = "192k",
) -> Path:
    """Write final `.wav` or `.m4a` output, cloning MP4 atoms when source & dest are `.m4a`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() == ".m4a":
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(wav_path),
                "-vn",
                "-ar",
                str(DEFAULT_SAMPLE_RATE),
                "-c:a",
                "aac",
                "-b:a",
                bitrate,
                "-movflags",
                "+faststart",
                str(out_path),
            ],
            check=True,
        )
        if src_audio is not None and src_audio.suffix.lower() == ".m4a" and src_audio.is_file():
            clone_mp4_atoms(src_audio, out_path, lyrics_override=lyrics_override)
    else:
        if wav_path.resolve() != out_path.resolve():
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(wav_path),
                    "-c:a",
                    "pcm_f32le",
                    str(out_path),
                ],
                check=True,
            )
    return out_path


def resolve_acestep_root(acestep_dir: Optional[Path] = None) -> Path:
    """Locate the standalone ACE-Step 1.5 checkout."""
    if acestep_dir is not None:
        root = Path(acestep_dir)
    else:
        env = os.environ.get("ACESTEP_ROOT")
        root = Path(env) if env else DEFAULT_ACESTEP_ROOT
    if not root.is_dir():
        raise FileNotFoundError(
            f"ACE-Step 1.5 directory not found: {root}. "
            "Pass --acestep-dir or set ACESTEP_ROOT."
        )
    return root


def resolve_acestep_python(acestep_root: Path) -> Path:
    """Locate Python inside ACE-Step 1.5's isolated uv virtual environment."""
    candidates = (
        acestep_root / ".venv" / "Scripts" / "python.exe",
        acestep_root / ".venv" / "bin" / "python",
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        f"ACE-Step 1.5 virtualenv Python not found under {acestep_root / '.venv'}. "
        "Run `uv sync --python 3.11` inside ACE-Step 1.5."
    )


_WORKER_SOURCE = r'''
import json
import sys
from pathlib import Path

import soundfile as sf
import torch

from acestep.handler import AceStepHandler


def save_audio_tensor(out_path: Path, tensor: torch.Tensor, sr: int) -> None:
    arr = tensor.detach().cpu().float().numpy()
    if arr.ndim == 2 and arr.shape[0] <= 8 and arr.shape[0] < arr.shape[1]:
        arr = arr.T
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_path), arr, sr, subtype="FLOAT")


def main() -> int:
    manifest_path = Path(sys.argv[1])
    cfg = json.loads(manifest_path.read_text(encoding="utf-8"))

    acestep_root = cfg["acestep_root"]
    checkpoint = cfg["checkpoint"]
    src_wav = cfg["src_wav"]
    ref_wav = cfg.get("ref_wav")
    caption = cfg["caption"]
    lyrics = cfg["lyrics"]
    bpm = cfg.get("bpm")
    key_scale = cfg.get("key_scale") or ""
    vocal_language = cfg.get("vocal_language") or "en"
    steps = int(cfg["steps"])
    guidance_scale = float(cfg["cfg"])
    shift = float(cfg.get("shift", 3.0))
    repaint_mode = cfg.get("repaint_mode", "balanced")
    repaint_strength = float(cfg.get("repaint_strength", 0.6))
    raw_out_dir = Path(cfg["raw_out_dir"])
    raw_out_dir.mkdir(parents=True, exist_ok=True)
    jobs = cfg["jobs"]

    handler = AceStepHandler()
    status_msg, ok = handler.initialize_service(
        project_root=acestep_root,
        config_path=checkpoint,
        device="cuda",
        offload_to_cpu=True,
        compile_model=False,
    )
    print(f"[ACE-STEP INIT] ok={ok} status={status_msg}", flush=True)
    if not ok:
        return 2

    records = []
    for job in jobs:
        job_id = job["id"]
        start_s = float(job["start_s"])
        end_s = float(job["end_s"])
        seed = int(job["seed"])
        job_src = job.get("src_wav", src_wav)
        job_lyrics = job.get("lyrics", lyrics)
        job_caption = job.get("caption", caption)
        job_strength = float(job.get("repaint_strength", repaint_strength))
        job_mode = job.get("repaint_mode", repaint_mode)
        job_steps = int(job.get("steps", steps))
        job_cfg = float(job.get("cfg", guidance_scale))

        print(
            f"[REPAINT] job={job_id} span={start_s:.3f}:{end_s:.3f} seed={seed} "
            f"mode={job_mode} strength={job_strength} steps={job_steps} cfg={job_cfg}",
            flush=True,
        )
        res = handler.generate_music(
            captions=job_caption,
            lyrics=job_lyrics,
            bpm=bpm,
            key_scale=key_scale,
            vocal_language=vocal_language,
            inference_steps=job_steps,
            guidance_scale=job_cfg,
            use_random_seed=False,
            seed=seed,
            reference_audio=ref_wav,
            batch_size=1,
            src_audio=job_src,
            repainting_start=start_s,
            repainting_end=end_s,
            task_type="repaint",
            shift=shift,
            use_tiled_decode=True,
            repaint_mode=job_mode,
            repaint_strength=job_strength,
        )
        if not res.get("success") or not res.get("audios"):
            print(f"[REPAINT ERROR] job={job_id} err={res.get('error')} msg={res.get('status_message')}", flush=True)
            records.append({"id": job_id, "success": False, "error": res.get("error") or res.get("status_message")})
            continue

        audio_entry = res["audios"][0]
        raw_path = raw_out_dir / f"{job_id}.wav"
        save_audio_tensor(raw_path, audio_entry["tensor"], int(audio_entry.get("sample_rate", 48000)))
        records.append({
            "id": job_id,
            "success": True,
            "raw_wav": str(raw_path),
            "start_s": start_s,
            "end_s": end_s,
            "seed": seed,
            "sample_rate": int(audio_entry.get("sample_rate", 48000)),
        })
        print(f"[REPAINT OK] job={job_id} -> {raw_path}", flush=True)

    results_path = Path(cfg["results_path"])
    results_path.write_text(json.dumps({"records": records}, indent=2), encoding="utf-8")
    return 0 if all(r.get("success") for r in records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _extract_ref_slice(src_wav: Path, ref_window: Tuple[float, float], out_wav: Path) -> Path:
    start_s, end_s = ref_window
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src_wav),
            "-ss",
            f"{start_s:.3f}",
            "-to",
            f"{end_s:.3f}",
            "-ar",
            str(DEFAULT_SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_f32le",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def run_repaint_jobs(
    src_wav: Path,
    jobs: Sequence[Dict[str, Any]],
    caption: str,
    lyrics: str,
    work_dir: Path,
    bpm: Optional[int] = None,
    key_scale: str = "",
    vocal_language: str = "en",
    ref_wav: Optional[Path] = None,
    checkpoint: str = "acestep-v15-sft",
    steps: int = 40,
    cfg: float = 7.0,
    shift: float = 3.0,
    repaint_mode: str = "balanced",
    repaint_strength: float = 0.6,
    acestep_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Run one or more ACE-Step 1.5 repaint jobs in a single model load under `GPUResourceLock`."""
    acestep_root = resolve_acestep_root(acestep_dir)
    acestep_python = resolve_acestep_python(acestep_root)

    work_dir.mkdir(parents=True, exist_ok=True)
    raw_out_dir = work_dir / "raw"
    worker_path = work_dir / "_acestep_repaint_worker.py"
    manifest_path = work_dir / "manifest.json"
    results_path = work_dir / "results.json"

    worker_path.write_text(_WORKER_SOURCE, encoding="utf-8")
    manifest = {
        "acestep_root": str(acestep_root),
        "checkpoint": checkpoint,
        "src_wav": str(src_wav.resolve()),
        "ref_wav": str(ref_wav.resolve()) if ref_wav is not None else None,
        "caption": caption,
        "lyrics": lyrics,
        "bpm": bpm,
        "key_scale": key_scale,
        "vocal_language": vocal_language,
        "steps": steps,
        "cfg": cfg,
        "shift": shift,
        "repaint_mode": repaint_mode,
        "repaint_strength": repaint_strength,
        "raw_out_dir": str(raw_out_dir.resolve()),
        "results_path": str(results_path.resolve()),
        "jobs": list(jobs),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    with GPUResourceLock():
        proc = subprocess.run(
            [str(acestep_python), str(worker_path.resolve()), str(manifest_path.resolve())],
            cwd=str(acestep_root),
            check=False,
        )

    if not results_path.is_file():
        raise RuntimeError(f"ACE-Step worker exited with code {proc.returncode} without writing {results_path}.")
    data = json.loads(results_path.read_text(encoding="utf-8"))
    return list(data.get("records", []))


def run_repaint(
    audio_path: Path,
    spans: Sequence[str],
    caption: str,
    out_path: Path,
    lyrics_path: Optional[Path] = None,
    phonetic_subs: Sequence[str] = (),
    bpm: Optional[int] = None,
    key_scale: str = "",
    vocal_language: str = "en",
    ref_window: Optional[str] = None,
    checkpoint: str = "acestep-v15-sft",
    steps: int = 40,
    cfg: float = 7.0,
    shift: float = 3.0,
    repaint_mode: str = "balanced",
    repaint_strength: float = 0.6,
    crossfade_ms: float = 30.0,
    match_rms: bool = True,
    seeds: str = "42",
    vocal_only: bool = False,
    acestep_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Repaint one or more time spans in `audio_path` while keeping all other samples bit-identical."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Source audio not found: {audio_path}")
    parsed_spans = [RepaintSpan(*parse_repaint_span(s)) for s in spans]
    if not parsed_spans:
        raise ValueError("Provide at least one --span START:END.")
    seed_list = parse_seeds(seeds)
    crossfade_s = max(0.0, float(crossfade_ms) / 1000.0)

    canonical_lyrics = ""
    if lyrics_path is not None:
        if not lyrics_path.is_file():
            raise FileNotFoundError(f"Lyrics file not found: {lyrics_path}")
        canonical_lyrics = lyrics_path.read_text(encoding="utf-8")
    conditioning_lyrics = apply_phonetic_subs(canonical_lyrics, phonetic_subs) if phonetic_subs else canonical_lyrics

    work_dir = Path("scratch") / f"repaint_{audio_path.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    orig_pcm = decode_audio_f32(audio_path, sample_rate=DEFAULT_SAMPLE_RATE, channels=2)
    src_wav = work_dir / "source_48k.wav"
    write_wav_f32(src_wav, orig_pcm, sample_rate=DEFAULT_SAMPLE_RATE)

    ref_wav: Optional[Path] = None
    if ref_window:
        rs, re_ = parse_repaint_span(ref_window)
        ref_wav = _extract_ref_slice(src_wav, (rs, re_), work_dir / "ref_slice.wav")

    jobs: List[Dict[str, Any]] = []
    for s_idx, sp in enumerate(parsed_spans, start=1):
        for seed in seed_list:
            jobs.append({
                "id": f"span{s_idx}_seed{seed}",
                "span_idx": s_idx,
                "start_s": sp.start_s,
                "end_s": sp.end_s,
                "seed": seed,
            })

    records = run_repaint_jobs(
        src_wav=src_wav,
        jobs=jobs,
        caption=caption,
        lyrics=conditioning_lyrics,
        work_dir=work_dir,
        bpm=bpm,
        key_scale=key_scale,
        vocal_language=vocal_language,
        ref_wav=ref_wav,
        checkpoint=checkpoint,
        steps=steps,
        cfg=cfg,
        shift=shift,
        repaint_mode=repaint_mode,
        repaint_strength=repaint_strength,
        acestep_dir=acestep_dir,
    )

    if len(seed_list) > 1:
        # Multi-seed audition mode: splice every candidate independently against orig_pcm.
        cand_dir = out_path if out_path.suffix == "" else out_path.parent / out_path.stem
        cand_dir.mkdir(parents=True, exist_ok=True)
        candidates: List[str] = []
        for rec in records:
            if not rec.get("success"):
                continue
            gen_pcm = decode_audio_f32(Path(rec["raw_wav"]), sample_rate=DEFAULT_SAMPLE_RATE, channels=2)
            if vocal_only:
                spliced = combine_vocal_stem_patch(
                    orig_pcm=orig_pcm,
                    gen_pcm=gen_pcm,
                    sample_rate=DEFAULT_SAMPLE_RATE,
                    start_s=float(rec["start_s"]),
                    end_s=float(rec["end_s"]),
                    work_dir=work_dir / f"demucs_{rec['id']}",
                    crossfade_s=crossfade_s,
                    match_rms=match_rms,
                )
            else:
                spliced = splice_repainted_segment(
                    orig_pcm=orig_pcm,
                    gen_pcm=gen_pcm,
                    sample_rate=DEFAULT_SAMPLE_RATE,
                    start_s=float(rec["start_s"]),
                    end_s=float(rec["end_s"]),
                    crossfade_s=crossfade_s,
                    match_rms=match_rms,
                )
            cand_path = cand_dir / f"{rec['id']}.wav"
            write_wav_f32(cand_path, spliced, sample_rate=DEFAULT_SAMPLE_RATE)
            candidates.append(str(cand_path))
        return {
            "mode": "audition",
            "candidates_dir": str(cand_dir),
            "candidates": candidates,
            "records": records,
        }

    # Single-seed production mode: splice all spans onto orig_pcm and write final output.
    failed = [r for r in records if not r.get("success")]
    if failed:
        raise RuntimeError(f"One or more repaint jobs failed: {failed}")

    working = orig_pcm.copy()
    for rec in records:
        gen_pcm = decode_audio_f32(Path(rec["raw_wav"]), sample_rate=DEFAULT_SAMPLE_RATE, channels=2)
        if vocal_only:
            working = combine_vocal_stem_patch(
                orig_pcm=working,
                gen_pcm=gen_pcm,
                sample_rate=DEFAULT_SAMPLE_RATE,
                start_s=float(rec["start_s"]),
                end_s=float(rec["end_s"]),
                work_dir=work_dir / f"demucs_{rec['id']}",
                crossfade_s=crossfade_s,
                match_rms=match_rms,
            )
        else:
            working = splice_repainted_segment(
                orig_pcm=working,
                gen_pcm=gen_pcm,
                sample_rate=DEFAULT_SAMPLE_RATE,
                start_s=float(rec["start_s"]),
                end_s=float(rec["end_s"]),
                crossfade_s=crossfade_s,
                match_rms=match_rms,
            )

    final_wav = work_dir / "final_spliced.wav"
    write_wav_f32(final_wav, working, sample_rate=DEFAULT_SAMPLE_RATE)
    encode_and_tag_output(
        wav_path=final_wav,
        out_path=out_path,
        src_audio=audio_path,
        lyrics_override=canonical_lyrics or None,
    )
    return {
        "mode": "master",
        "output": str(out_path),
        "spans": [f"{sp.start_s:.3f}:{sp.end_s:.3f}" for sp in parsed_spans],
        "seed": seed_list[0],
        "records": records,
    }
