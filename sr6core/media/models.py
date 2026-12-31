"""Declarative Pydantic v2 schemas for `sr6core.media`."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import BaseModel, Field


class SongPackageSpec(BaseModel):
    title: str
    engine: str = "flowmusic"
    profile: str = "synthpop"
    bpm_key: str = ""
    style_prompt: str = ""
    exclude_styles: str = ""
    phonetic_notes: str = ""
    lyrics: str = ""
    source_path: Optional[str] = None


class ShotSegment(BaseModel):
    id: str
    clip_start: float
    clip_end: float
    song_start: float
    song_end: float
    duration: float
    verdict: str  # KEEP (HERO), KEEP, CUT (STROBE BURST), CUT (<1s), SALVAGE (SHORT)
    notes: str = ""
    lyric_hint: str = ""


class TakeTriageReport(BaseModel):
    take_file: str
    duration_s: float
    song_offset_s: float
    ncc_peak: float
    detected_cuts: List[float] = Field(default_factory=list)
    shots: List[ShotSegment] = Field(default_factory=list)
    contact_sheet: Optional[str] = None


class TimelineClip(BaseModel):
    t_start: float
    t_end: float
    src: str
    src_start: float
    src_end: float
    camera_group: str
    fx: str = ""
    label: str = ""
    vidstab: bool = False
    force_rife: bool = False
    speed_ramp: str = ""


class ScrollSpec(BaseModel):
    enabled: bool = False
    duration_s: float = 16.5
    scroll_end_s: float = 11.0
    audio_loop_a_end: float = 9.5
    audio_loop_b_end: float = 10.0
    audio_single_slice: bool = False
    inset_image: Optional[str] = None
    title: str = "Special Thanks"
    subtitle: str = ""
    lines: List[str] = Field(default_factory=list)
    sections: List[Dict[str, Any]] = Field(default_factory=list)
    gm_header: str = "Extra Special Thanks — Our GMs"
    gm_names: List[str] = Field(default_factory=list)
    signoff: str = ""


class TimedWord(BaseModel):
    text: str
    start_s: float
    end_s: float


class LyricCue(BaseModel):
    index: int
    text: str
    speaker: str = "AshE"
    section: str = ""
    start_s: float = 0.0
    end_s: float = 0.0
    words: List[TimedWord] = Field(default_factory=list)


class MVTimelineSpec(BaseModel):
    char_id: str
    title: str
    master_audio: str
    output_mp4: str
    captions_ass: Optional[str] = None
    fps: int = 24
    width: int = 1280
    height: int = 720
    crf: int = 24
    audio_bitrate: str = "128k"
    song_duration: float
    min_shot_dur: float = 3.5
    allow_reuse: bool = False
    work_dir: str = "work_cache"
    rife_exe: str = r"C:\Tools\rife\rife-ncnn-vulkan.exe"
    rife_model: str = r"C:\Tools\rife\rife-v4.6"
    clips: List[TimelineClip] = Field(default_factory=list)
    scroll: Optional[ScrollSpec] = None

    @classmethod
    def from_yaml(cls, path: Path) -> "MVTimelineSpec":
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls.model_validate(data)

    def to_yaml(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            yaml.safe_dump(self.model_dump(exclude_none=True), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )


class VisualAnchorEntry(BaseModel):
    alias: str
    image_path: str
    role_hint: str = ""
    anti_bleed_notes: str = ""


class VisualShotSpec(BaseModel):
    prompt: str
    refs: List[str] = Field(default_factory=list)
    video: bool = False
    first_frame: Optional[str] = None
    last_frame: Optional[str] = None
    aspect: str = "16:9"
    res: str = "2K"
    duration: int = 8
    out: str
