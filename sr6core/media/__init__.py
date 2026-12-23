"""
Deterministic multimedia production pipeline for SR6 Core (`uv run sr6 media`).

Combines official `google-genai` APIs with offline GPU/FFmpeg/RIFE/Whisper tooling
under a cross-process GPU VRAM mutex (`~/.sr6/gpu.lock`).
"""
