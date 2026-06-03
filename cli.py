"""
ShellAgent Decryptor - command line interface.

Examples:
    python cli.py encrypted_00001.mp4
    python cli.py *.png --out ./restored
    python cli.py ShellAgent_Encrypted_00001.webp --key "ShellAgentSecretKey2024!"
    python cli.py --url "http://127.0.0.1:8188/view?filename=x.png&type=output"
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
import urllib.request

import core


def _expand(paths: list[str]) -> list[str]:
    """Expand globs and directories into a flat list of files."""
    files: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            for name in sorted(os.listdir(p)):
                full = os.path.join(p, name)
                if os.path.isfile(full):
                    files.append(full)
        elif any(ch in p for ch in "*?[]"):
            files.extend(sorted(glob.glob(p)))
        else:
            files.append(p)
    return files


def _decrypt_url(url: str, out_dir: str | None, key: bytes, suffix: str) -> int:
    try:
        print(f"Downloading {url} ...")
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = resp.read()
        decrypted, ext, desc = core.decrypt_bytes(data, key)
        name = os.path.basename(url.split("?")[0]) or "downloaded"
        name = os.path.splitext(name)[0] or "downloaded"
        target_dir = out_dir or os.path.join(os.getcwd(), "decrypted")
        os.makedirs(target_dir, exist_ok=True)
        out_path = os.path.join(target_dir, f"{name}{suffix}.{ext}")
        with open(out_path, "wb") as f:
            f.write(decrypted)
        print(f"  -> {desc}: {out_path} ({len(decrypted):,} bytes)")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"  !! Failed: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="shellagent-decryptor",
        description="Decrypt files produced by ComfyUI-ShellAgent-Plugin "
                    "(symmetric XOR cipher).",
    )
    parser.add_argument("files", nargs="*",
                        help="Encrypted files, globs, or folders.")
    parser.add_argument("--url", help="Download an encrypted file from a URL "
                                       "and decrypt it.")
    parser.add_argument("-o", "--out", default=None,
                        help="Output directory (default: ./decrypted next to "
                             "each source file).")
    parser.add_argument("-k", "--key", default=core.DEFAULT_KEY,
                        help="Decryption key. Plain text, 'hex:..', or '0x..'. "
                             f"Default: {core.DEFAULT_KEY.decode()}")
    parser.add_argument("--suffix", default="_decrypted",
                        help="Suffix added to output filenames "
                             "(default: _decrypted).")
    args = parser.parse_args(argv)

    key = core.parse_key(args.key)

    if not args.files and not args.url:
        parser.error("Provide at least one file/folder or --url.")

    rc = 0
    if args.url:
        rc |= _decrypt_url(args.url, args.out, key, args.suffix)

    files = _expand(args.files)
    if files:
        print(f"Decrypting {len(files)} file(s) with key "
              f"{key!r} ({len(key)} bytes)\n")
    ok = 0
    for path in files:
        res = core.decrypt_file(path, args.out, key, args.suffix)
        if res["ok"]:
            ok += 1
            print(f"[OK]   {os.path.basename(path)}  ->  {res['desc']}")
            print(f"         {res['out']} ({res['size']:,} bytes)")
        else:
            rc = 1
            print(f"[FAIL] {os.path.basename(path)}: {res['error']}",
                  file=sys.stderr)

    if files:
        print(f"\nDone: {ok}/{len(files)} succeeded.")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
