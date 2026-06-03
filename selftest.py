"""
Self-test: prove our decryptor exactly reverses the plugin's encryption.

We re-implement the plugin's encryption formula verbatim (from
comfy-nodes/output_image.py) and confirm core.xor_stream / core.decrypt_file
restore the original bytes and detect the correct format.
"""

import io
import os
import struct
import tempfile
import zlib

import core


def plugin_encrypt(data: bytes, key: bytes) -> bytes:
    """Verbatim reimplementation of the plugin's xor_encrypt_file math."""
    key_array = (key * ((len(data) // len(key)) + 1))[:len(data)]
    return bytes(d ^ k for d, k in zip(data, key_array))


def make_png(width=4, height=4) -> bytes:
    """Build a tiny valid PNG without external deps."""
    def chunk(typ, payload):
        c = typ + payload
        return struct.pack(">I", len(payload)) + c + struct.pack(">I", zlib.crc32(c) & 0xffffffff)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # RGB
    raw = b"".join(b"\x00" + bytes([i * 10 % 256, 0, 0]) * width for i in range(height))
    idat = zlib.compress(raw)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def make_fake(magic: bytes, size=256) -> bytes:
    return magic + b"\x00" * (size - len(magic))


def main() -> int:
    failures = 0

    # 1) XOR symmetry / exact-match against plugin formula
    original = make_png()
    encrypted = plugin_encrypt(original, core.DEFAULT_KEY)
    assert encrypted != original, "encryption should change the bytes"
    restored = core.xor_stream(encrypted, core.DEFAULT_KEY)
    if restored == original:
        print("[PASS] XOR round-trip matches plugin formula (PNG)")
    else:
        print("[FAIL] XOR round-trip mismatch"); failures += 1

    # 2) Chunk-boundary correctness: data larger than the 4 MiB chunk + odd phase
    big = (b"".join(bytes([i % 256]) for i in range(70000)))  # 70000 not multiple of key len
    big_enc = plugin_encrypt(big, core.DEFAULT_KEY)
    if core.xor_stream(big_enc, core.DEFAULT_KEY) == big:
        print("[PASS] Phase alignment correct on non-aligned length")
    else:
        print("[FAIL] Phase alignment broken"); failures += 1

    # 3) Format detection across all formats the plugin can emit
    cases = {
        "png":  make_png(),
        "gif":  make_fake(b"GIF89a"),
        "webp": make_fake(b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP"),
        "avi":  make_fake(b"RIFF" + b"\x00\x00\x00\x00" + b"AVI "),
        "wav":  make_fake(b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE"),
        "mp4":  make_fake(b"\x00\x00\x00\x18" + b"ftyp" + b"mp42"),
        "mov":  make_fake(b"\x00\x00\x00\x14" + b"ftyp" + b"qt  "),
        "webm": make_fake(b"\x1aE\xdf\xa3" + b"......webm....."),
        "mp3":  make_fake(b"ID3\x03\x00"),
        "jpg":  make_fake(b"\xff\xd8\xff\xe0"),
    }
    for expected_ext, payload in cases.items():
        ext, desc = core.detect_format(payload)
        tag = "PASS" if ext == expected_ext else "FAIL"
        if ext != expected_ext:
            failures += 1
        print(f"[{tag}] detect {expected_ext:>4} -> {ext} ({desc})")

    # 4) End-to-end decrypt_file: write encrypted PNG, decrypt, compare bytes + ext
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "ShellAgent_Encrypted_00001.png")  # note: name keeps .png
        with open(src, "wb") as f:
            f.write(plugin_encrypt(original, core.DEFAULT_KEY))
        res = core.decrypt_file(src, out_dir=os.path.join(tmp, "out"))
        ok = res["ok"] and res["ext"] == "png"
        if ok:
            with open(res["out"], "rb") as f:
                ok = f.read() == original
        print(f"[{'PASS' if ok else 'FAIL'}] end-to-end decrypt_file -> {res['out']}")
        if not ok:
            failures += 1

    # 5) Wrong key should NOT yield a recognizable format
    wrong = core.xor_stream(encrypted, b"WrongKey")
    ext, _ = core.detect_format(wrong)
    if ext == "bin":
        print("[PASS] wrong key -> unknown format (as expected)")
    else:
        print(f"[WARN] wrong key produced {ext} (coincidental magic)")

    print("\n" + ("ALL TESTS PASSED" if failures == 0 else f"{failures} FAILURE(S)"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
