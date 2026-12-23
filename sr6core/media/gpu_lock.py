"""Cross-process GPU VRAM mutex to serialize heavy CUDA/Vulkan jobs."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from filelock import FileLock

DEFAULT_GPU_LOCK_PATH = Path.home() / ".sr6" / "gpu.lock"


class GPUResourceLock:
    """Context manager serializing VRAM-heavy tasks (RIFE, Whisper, Kokoro, Demucs)."""

    def __init__(self, lock_path: Optional[Path] = None, timeout: float = 1800.0):
        self.lock_path = lock_path or DEFAULT_GPU_LOCK_PATH
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(str(self.lock_path), timeout=timeout)

    def __enter__(self) -> "GPUResourceLock":
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._lock.release()
