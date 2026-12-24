from babel_quill.models.document import ProviderMetadata
from babel_quill.translation.jobs import Batch, Result, Results


class SyntheticProvider:
    def translate(self, batch: Batch) -> tuple[Results, ProviderMetadata]:
        return Results(
            results=[
                Result(id=item.id, text=f"[Test synthétique] {item.source_text.strip()}")
                for item in batch.items
            ]
        ), ProviderMetadata(
            provider="synthetic",
            model="fixture-v1",
            synthetic=True,
            prompt_version=batch.prompt_version,
            input_hash=batch.fingerprint(),
        )
