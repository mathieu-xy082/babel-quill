from pathlib import Path

from pydantic import Field, model_validator

from babel_quill.models.document import Model
from babel_quill.translation.providers.llama_cpp import LlamaSettings


class ReviewSettings(Model):
    reviewer: LlamaSettings | None = None
    server_path: Path | None = None
    gpu_layers: int = Field(default=0, ge=0)
    vram_mib: int = Field(default=2384, gt=0, le=2384)
    threads: int = Field(default=8, gt=0)
    startup_timeout: float = Field(default=120, gt=0)
    glossary_limit: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def check_runtime(self) -> "ReviewSettings":
        if self.server_path is not None and self.reviewer is None:
            raise ValueError("Indiquer le modèle de relecture à charger")
        if self.gpu_layers and self.server_path is None:
            raise ValueError("Régler les couches GPU dans le serveur ou indiquer server_path")
        if self.glossary_limit and self.reviewer is None:
            raise ValueError("Indiquer le modèle local chargé de construire le glossaire")
        return self
