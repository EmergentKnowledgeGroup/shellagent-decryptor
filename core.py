"""
ShellAgent Decryptor - core logic.

The ComfyUI-ShellAgent-Plugin "encrypts" its saved images/videos with a simple
symmetric XOR stream cipher using a fixed key. Because XOR is symmetric,
decryption is identical to encryption: XOR the bytes with the same repeating key.

Reference (comfy-nodes/output_image.py & output_video_encrypt.py):

    ENCRYPTION_KEY = b"ShellAgentSecretKey2024!"
    key_array = (key * (len(data)//len(key) + 1))[:len(data)]
    encrypted = data XOR key_array

This module has NO third-party dependencies so it bundles cleanly into a
single-file executable.
"""

from __future__ import annotations

import os

# The fixed key hard-coded in the plugin. 24 ASCII bytes.
DEFAULT_KEY = b"ShellAgentSecretKey2024!"

# Process the file in blocks so we never hold more than a few MiB of big-int
# temporaries in memory, regardless of how large the video is.
_CHUNK = 4 * 1024 * 1024  # 4 MiB


def parse_key(key) -> bytes:
    """
    Accept a key as raw bytes, a plain string, or a hex string.

    - bytes               -> used as-is
    - "hex:AABBCC" / "0xAABBCC" -> decoded from hexadecimal
    - anything else       -> encoded as UTF-8 text
    """
    if isinstance(key, (bytes, bytearray)):
        return bytes(key)
    s = str(key)
    low = s.strip().lower()
    if low.startswith("hex:"):
        return bytes.fromhex(s.strip()[4:])
    if low.startswith("0x"):
        return bytes.fromhex(s.strip()[2:])
    return s.encode("utf-8")


def xor_stream(data: bytes, key: bytes = DEFAULT_KEY) -> bytes:
    """
    XOR `data` with a repeating `key`. Symmetric: same call encrypts or decrypts.

    Uses big-integer XOR per chunk (C-speed) while keeping the key phase aligned
    across chunk boundaries, so it is both fast and memory-bounded.
    """
    if not key:
        raise ValueError("Encryption key must not be empty.")
    klen = len(key)
    mv = memoryview(data)
    out = bytearray(len(data))
    for start in range(0, len(data), _CHUNK):
        end = min(start + _CHUNK, len(data))
        n = end - start
        phase = start % klen
        reps = (n + phase) // klen + 1
        keystream = (key * reps)[phase:phase + n]
        chunk_int = int.from_bytes(mv[start:end], "big")
        key_int = int.from_bytes(keystream, "big")
        out[start:end] = (chunk_int ^ key_int).to_bytes(n, "big")
    return bytes(out)


# (extension, human description) keyed by magic-byte signature.
def detect_format(data: bytes) -> tuple[str, str]:
    """
    Identify the real file type from leading magic bytes (after decryption).
    Returns (extension_without_dot, description).
    """
    if len(data) < 12:
        return ("bin", "Unknown (file too short)")

    # --- Images ---
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("png", "PNG image")
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ("gif", "GIF image / animation")
    if data[:3] == b"\xff\xd8\xff":
        return ("jpg", "JPEG image")
    if data[:2] == b"BM":
        return ("bmp", "BMP image")

    # --- RIFF family: WebP / AVI / WAV ---
    if data[:4] == b"RIFF":
        fourcc = data[8:12]
        if fourcc == b"WEBP":
            return ("webp", "WebP image / animation")
        if fourcc == b"AVI ":
            return ("avi", "AVI video")
        if fourcc == b"WAVE":
            return ("wav", "WAV audio")
        return ("riff", "RIFF container")

    # --- ISO Base Media: MP4 / MOV ---
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand[:2] == b"qt":
            return ("mov", "QuickTime MOV video")
        if brand[:4] in (b"M4A ", b"M4A\x00"):
            return ("m4a", "M4A audio")
        return ("mp4", "MP4 video")

    # --- Matroska / WebM ---
    if data[:4] == b"\x1aE\xdf\xa3":
        if b"webm" in data[:64]:
            return ("webm", "WebM video")
        return ("mkv", "Matroska video")

    # --- Audio ---
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ("mp3", "MP3 audio")
    if data[:4] == b"OggS":
        return ("ogg", "OGG / Opus audio")
    if data[:4] == b"fLaC":
        return ("flac", "FLAC audio")

    return ("bin", "Unknown format (wrong key, or file was not encrypted)")


def decrypt_bytes(data: bytes, key: bytes = DEFAULT_KEY) -> tuple[bytes, str, str]:
    """Decrypt raw bytes. Returns (decrypted_bytes, extension, description)."""
    decrypted = xor_stream(data, key)
    ext, desc = detect_format(decrypted)
    return decrypted, ext, desc


def _output_path(src_path: str, out_dir: str | None, ext: str,
                 suffix: str = "_decrypted") -> str:
    """Build the destination path, swapping in the detected extension."""
    base = os.path.splitext(os.path.basename(src_path))[0]
    target_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(src_path)),
                                          "decrypted")
    os.makedirs(target_dir, exist_ok=True)
    return os.path.join(target_dir, f"{base}{suffix}.{ext}")


def decrypt_file(src_path: str, out_dir: str | None = None,
                 key: bytes = DEFAULT_KEY, suffix: str = "_decrypted") -> dict:
    """
    Decrypt a single file on disk.

    Returns a result dict:
        {ok, src, out, ext, desc, size, error}
    """
    result = {"ok": False, "src": src_path, "out": None,
              "ext": None, "desc": None, "size": 0, "error": None}
    try:
        with open(src_path, "rb") as f:
            data = f.read()
        decrypted, ext, desc = decrypt_bytes(data, key)
        out_path = _output_path(src_path, out_dir, ext, suffix)
        with open(out_path, "wb") as f:
            f.write(decrypted)
        result.update(ok=True, out=out_path, ext=ext, desc=desc,
                      size=len(decrypted))
    except Exception as exc:  # noqa: BLE001 - surface any failure to the caller
        result["error"] = str(exc)
    return result
