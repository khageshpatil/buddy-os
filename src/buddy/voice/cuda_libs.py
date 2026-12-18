"""Let faster-whisper find NVIDIA's cuBLAS on Windows.

faster-whisper (CTranslate2) ships cuDNN 9 but loads cuBLAS 12 at the first GPU
transcription. The `nvidia-cublas-cu12` package provides it, but in a folder Windows
doesn't search. Call `add_cuda_dlls()` before the first GPU transcription.
"""

from __future__ import annotations

import importlib.util
import os
import sys


def add_cuda_dlls() -> list[str]:
    if sys.platform != "win32":
        return []
    added = []
    for pkg in ("nvidia.cublas", "nvidia.cuda_runtime", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(pkg)
        except ModuleNotFoundError:
            continue
        for location in (spec.submodule_search_locations or []) if spec else []:
            bin_dir = os.path.join(location, "bin")
            if os.path.isdir(bin_dir) and bin_dir not in added:
                os.add_dll_directory(bin_dir)
                # CTranslate2 loads cuBLAS with a plain LoadLibrary, which searches PATH.
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
                added.append(bin_dir)
    return added
