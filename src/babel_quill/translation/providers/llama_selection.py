from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field

from babel_quill.models.document import Model
from babel_quill.translation.providers.llama_hardware import GPU, Hardware
from babel_quill.translation.providers.llama_profiles import HY_MT3_1_8B, HY_MT3_7B, ModelProfile

Layers = int | Literal["all"]


class AutoSettings(Model):
    mode: Literal["auto"] = "auto"
    server_path: Path
    model_directory: Path = Path(".babel-quill-work/local-translation/models")
    vram_limit_mib: int = Field(default=2384, ge=0)
    vram_margin_mib: int = Field(default=256, ge=0)
    ram_margin_mib: int = Field(default=768, ge=0)
    threads: int = Field(default=8, gt=0)
    startup_timeout: float = Field(default=120, gt=0)
    request_timeout: float = Field(default=300, gt=0)


@dataclass(frozen=True)
class Placement:
    layers: Layers
    ram_mib: int
    vram_mib: int


# For one 3,072-token slot, a 128-token batch and the CUDA runtime in llama.cpp b12977.
# Budget the process high-water mark, including model, cache, compute and runtime overhead.
PLACEMENTS = (
    (
        HY_MT3_7B,
        (
            Placement(12, 5700, 2450),
            Placement(11, 5700, 2340),
            Placement(8, 5700, 1950),
            Placement(0, 6000, 0),
        ),
    ),
    (HY_MT3_1_8B, (Placement("all", 1900, 1750), Placement(0, 2150, 0))),
)


@dataclass(frozen=True)
class Candidate:
    model: ModelProfile
    path: Path
    placement: Placement
    gpu: GPU | None

    def describe(self) -> str:
        detail = f"{self.placement.layers} couche(s) GPU, reste sur CPU" if self.gpu else "CPU"
        if self.placement.layers == "all":
            detail = "toutes les couches sur GPU"
        return (
            f"{self.model.alias} · {detail} · {self.placement.ram_mib} Mio RAM / "
            f"{self.placement.vram_mib} Mio VRAM estimées"
        )


@dataclass(frozen=True)
class Selection:
    candidates: list[Candidate]
    reasons: list[str]


def select(settings: AutoSettings, hardware: Hardware) -> Selection:
    ram = max(0, hardware.ram_mib - settings.ram_margin_mib)
    vram = {
        gpu: min(settings.vram_limit_mib, max(0, gpu.available_mib - settings.vram_margin_mib))
        for gpu in hardware.gpus
    }
    gpu_message = (
        ", ".join(f"{gpu.uuid} {space}/{gpu.available_mib} Mio" for gpu, space in vram.items())
        or "aucun GPU mesurable"
    )
    reasons = [
        f"Budget après marges · RAM {ram}/{hardware.ram_mib} Mio · VRAM {gpu_message}",
    ]
    candidates = []
    for model, placements in PLACEMENTS:
        path = (settings.model_directory / model.filename).expanduser().resolve()
        try:
            size = path.stat().st_size if path.is_file() else None
        except OSError:
            size = None
        if size != model.size_bytes:
            issue = "poids absents ou illisibles" if size is None else "taille des poids inattendue"
            reasons.append(f"{model.alias} écarté · {issue} · {path} · {model.download_url}")
            continue
        eligible = []
        for placement in placements:
            if placement.ram_mib > ram:
                continue
            if placement.vram_mib == 0:
                eligible.append(Candidate(model, path, placement, None))
            else:
                eligible.extend(
                    Candidate(model, path, placement, gpu)
                    for gpu, space in vram.items()
                    if space >= placement.vram_mib
                )
        if not eligible:
            reasons.append(f"{model.alias} écarté · RAM ou VRAM insuffisante")
        else:
            reasons.append(f"{eligible[0].describe()} disponible")
            candidates.extend(eligible)
    return Selection(candidates, reasons)
