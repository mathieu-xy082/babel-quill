from dataclasses import dataclass
from typing import Final

CONTEXT_TOKENS: Final = 3072
OUTPUT_TOKENS: Final = 1200
RUNTIME_BUILD: Final = "b12977"


@dataclass(frozen=True)
class ModelProfile:
    alias: str
    filename: str
    size_bytes: int
    sha256: str
    revision: str

    @property
    def download_url(self) -> str:
        repository = self.filename.removesuffix("-Q4_K_M.gguf")
        return (
            f"https://huggingface.co/tencent/{repository}-GGUF/resolve/"
            f"{self.revision}/{self.filename}"
        )


HY_MT3_7B = ModelProfile(
    alias="hy-mt3-7b-q4-k-m",
    filename="Hy-MT3-7B-Q4_K_M.gguf",
    size_bytes=5_145_531_232,
    sha256="e08a5098918c6615e1a84fbe714637237bfdc832e17761bdde4bb65878eb17c9",
    revision="4447cb3fa166b0a9b7219fe942a7fa979ac46423",
)

HY_MT3_1_8B = ModelProfile(
    alias="hy-mt3-1.8b-q4-k-m",
    filename="Hy-MT3-1.8B-Q4_K_M.gguf",
    size_bytes=1_348_432_160,
    sha256="bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942",
    revision="02969629feae5b30a9c084179517a5de188f8862",
)
