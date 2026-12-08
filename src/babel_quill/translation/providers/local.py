from babel_quill.models.document import ProviderMetadata
from babel_quill.translation.jobs import PROMPT_VERSION, Batch, Result, Results


class SyntheticProvider:
    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        return Results(
            results=[
                Result(id=item.id, text=f"[Test synthétique] {item.russian.strip()}")
                for item in batch.items
            ]
        ), ProviderMetadata(
            provider="synthetic",
            model="fixture-v1",
            synthetic=True,
            prompt_version=PROMPT_VERSION,
            input_hash=batch.fingerprint(),
        )
