import csv
import io
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import psutil

MIB = 1024**2


@dataclass(frozen=True)
class GPU:
    uuid: str
    available_mib: int


@dataclass(frozen=True)
class Hardware:
    ram_mib: int
    gpus: tuple[GPU, ...] = ()


def available_ram(proc: Path = Path("/proc"), cgroups: Path = Path("/sys/fs/cgroup")) -> int:
    """Return MemAvailable capped by the remaining cgroup v2 memory, in MiB."""
    try:
        meminfo = (proc / "meminfo").read_text()
        available = (
            int(
                next(
                    line.split()[1]
                    for line in meminfo.splitlines()
                    if line.startswith("MemAvailable:")
                )
            )
            * 1024
        )
    except (OSError, ValueError, StopIteration, IndexError) as error:
        raise ValueError("RAM disponible indéterminable pour le mode automatique") from error

    try:
        membership = (proc / "self/cgroup").read_text().splitlines()
    except OSError:
        return available // MIB
    for line in membership:
        if not line.startswith("0::/"):
            continue
        relative = Path(line.removeprefix("0::/"))
        if ".." in relative.parts or relative.is_absolute():
            relative = Path()
        for directory in (relative, *relative.parents):
            folder = cgroups / directory
            try:
                used = int((folder / "memory.current").read_text())
            except (OSError, ValueError):
                continue
            for name in ("memory.max", "memory.high"):
                try:
                    ceiling = int((folder / name).read_text())
                except (OSError, ValueError):
                    continue
                available = min(available, ceiling - used)
    return max(0, available // MIB)


def available_gpus() -> tuple[GPU, ...]:
    """Only choose devices with a measurable CUDA budget and respect existing visibility."""
    visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    if visible in ("", "-1"):
        return ()
    try:
        probe = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,uuid,memory.free", "--format=csv,noheader,nounits"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    rows = list(csv.reader(io.StringIO(probe.stdout), skipinitialspace=True))
    allowed = visible.split(",") if visible is not None else []
    detected = []
    for row in rows:
        if len(row) != 3:
            continue
        index, uuid, free = row
        if not uuid.startswith("GPU-") or not free.isdecimal():
            continue
        if visible is not None and not any(
            (device.startswith("GPU-") and uuid.startswith(device))
            or (len(rows) == 1 and device == index == "0")
            for device in allowed
        ):
            continue
        detected.append(GPU(uuid, int(free)))
    return tuple(sorted(detected, key=lambda gpu: gpu.available_mib, reverse=True))


def detect_hardware() -> Hardware:
    if sys.platform == "linux":
        return Hardware(available_ram(), available_gpus())
    try:
        available = psutil.virtual_memory().available
    except (OSError, psutil.Error) as error:
        raise ValueError("RAM disponible indéterminable pour le mode automatique") from error
    return Hardware(available // MIB)
