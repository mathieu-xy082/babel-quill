"""Write a deterministic, untrained Hunyuan Dense GGUF for the host JNI smoke test."""

import struct
import sys
from pathlib import Path


def string(value: str) -> bytes:
    data = value.encode("utf-8")
    return struct.pack("<Q", len(data)) + data


def write_fixture(target: Path) -> None:
    vocab = [
        "<unk>",
        "<｜hy_begin▁of▁sentence｜>",
        "<｜hy_place▁holder▁no▁2｜>",
        "<｜hy_User｜>",
        "<｜hy_Assistant｜>",
        "▁",
        *[chr(i) for i in range(32, 127)],
    ]
    meta: dict[str, tuple[int, bytes]] = {}
    for key, value in {
        "general.architecture": "hunyuan-dense",
        "general.name": "Synthetic smoke fixture",
        "tokenizer.ggml.model": "llama",
    }.items():
        meta[key] = (8, string(value))
    for key, value in {
        "hunyuan-dense.context_length": 2048,
        "hunyuan-dense.embedding_length": 32,
        "hunyuan-dense.block_count": 1,
        "hunyuan-dense.feed_forward_length": 32,
        "hunyuan-dense.attention.head_count": 1,
        "hunyuan-dense.attention.head_count_kv": 1,
        "hunyuan-dense.rope.dimension_count": 32,
        "tokenizer.ggml.bos_token_id": 1,
        "tokenizer.ggml.eos_token_id": 2,
        "tokenizer.ggml.unknown_token_id": 0,
    }.items():
        meta[key] = (4, struct.pack("<I", value))
    meta["hunyuan-dense.attention.layer_norm_rms_epsilon"] = (6, struct.pack("<f", 1e-5))
    meta["tokenizer.ggml.tokens"] = (
        9,
        struct.pack("<IQ", 8, len(vocab)) + b"".join(map(string, vocab)),
    )
    meta["tokenizer.ggml.scores"] = (9, struct.pack("<IQ", 6, len(vocab)) + bytes(4 * len(vocab)))
    types = [2, 3, 3, 3, 3] + [1] * (len(vocab) - 5)
    meta["tokenizer.ggml.token_type"] = (
        9,
        struct.pack("<IQ", 5, len(vocab)) + struct.pack(f"<{len(vocab)}i", *types),
    )

    shapes = {
        "token_embd.weight": (32, len(vocab)),
        "output_norm.weight": (32,),
        **{
            f"blk.0.{key}.weight": (32,)
            for key in ("attn_norm", "attn_k_norm", "attn_q_norm", "ffn_norm")
        },
        **{
            f"blk.0.{key}.weight": (32, 32)
            for key in (
                "attn_q",
                "attn_k",
                "attn_v",
                "attn_output",
                "ffn_gate",
                "ffn_down",
                "ffn_up",
            )
        },
    }
    header = bytearray(struct.pack("<4sIQQ", b"GGUF", 3, len(shapes), len(meta)))
    for key, (kind, data) in meta.items():
        header.extend(string(key) + struct.pack("<I", kind) + data)
    offset = 0
    for name, dims in shapes.items():
        header.extend(
            string(name) + struct.pack("<I", len(dims)) + struct.pack(f"<{len(dims)}Q", *dims)
        )
        header.extend(struct.pack("<IQ", 0, offset))  # F32; all synthetic tensor values are zero.
        offset += 4 * (dims[0] * dims[1] if len(dims) == 2 else dims[0])
    header.extend(bytes(-len(header) % 32))
    target.write_bytes(header + bytes(offset))


if __name__ == "__main__":
    write_fixture(Path(sys.argv[1]))
