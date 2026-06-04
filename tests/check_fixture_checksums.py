"""
Checksum-backed fixture tests for ShellAgent Decryptor.

The fixtures are tiny synthetic byte strings stored as encrypted hex so this
test can prove deterministic decrypt output without shipping private media.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "checksum-fixtures.json"

sys.path.insert(0, str(ROOT))

import core  # noqa: E402


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_fixtures() -> list[dict]:
    with FIXTURES.open("r", encoding="utf-8") as handle:
        return json.load(handle)["fixtures"]


def write_fixture(path: Path, encrypted_hex: str) -> None:
    path.write_bytes(bytes.fromhex(encrypted_hex))


def assert_fixture_output(name: str, decrypted: bytes, ext: str, desc: str, fixture: dict) -> None:
    assert ext == fixture["expected_ext"], f"{name}: expected ext {fixture['expected_ext']}, got {ext}"
    assert desc == fixture["expected_desc"], f"{name}: expected desc {fixture['expected_desc']}, got {desc}"
    assert len(decrypted) == fixture["expected_size"], f"{name}: decrypted size mismatch"
    assert sha256(decrypted) == fixture["expected_sha256"], f"{name}: decrypted sha256 mismatch"


def main() -> int:
    fixtures = {fixture["name"]: fixture for fixture in load_fixtures()}
    failures = 0

    tiny_png = fixtures["tiny_png"]
    encrypted_png = bytes.fromhex(tiny_png["encrypted_hex"])
    decrypted, ext, desc = core.decrypt_bytes(encrypted_png)
    try:
        assert_fixture_output("core.decrypt_bytes tiny_png", decrypted, ext, desc, tiny_png)
        print("[PASS] core.decrypt_bytes tiny_png checksum")
    except AssertionError as exc:
        print(f"[FAIL] {exc}")
        failures += 1

    wrong_key_decrypted, wrong_ext, wrong_desc = core.decrypt_bytes(encrypted_png, b"WrongKey")
    if wrong_ext == "bin" and sha256(wrong_key_decrypted) != tiny_png["expected_sha256"]:
        print(f"[PASS] wrong key rejected as {wrong_ext}: {wrong_desc}")
    else:
        print("[FAIL] wrong key unexpectedly matched the known PNG checksum or extension")
        failures += 1

    unsupported = fixtures["unsupported_payload"]
    unsupported_encrypted = bytes.fromhex(unsupported["encrypted_hex"])
    unsupported_decrypted, unsupported_ext, unsupported_desc = core.decrypt_bytes(unsupported_encrypted)
    try:
        assert_fixture_output(
            "core.decrypt_bytes unsupported_payload",
            unsupported_decrypted,
            unsupported_ext,
            unsupported_desc,
            unsupported,
        )
        print("[PASS] unsupported payload fails format detection deterministically")
    except AssertionError as exc:
        print(f"[FAIL] {exc}")
        failures += 1

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        encrypted_path = tmpdir / "tiny_png.shellagent"
        write_fixture(encrypted_path, tiny_png["encrypted_hex"])

        out_dir = tmpdir / "core-out"
        result = core.decrypt_file(str(encrypted_path), str(out_dir))
        try:
            output_bytes = Path(result["out"]).read_bytes()
            assert result["ok"], f"decrypt_file failed: {result['error']}"
            assert result["ext"] == "png", f"decrypt_file ext mismatch: {result['ext']}"
            assert sha256(output_bytes) == tiny_png["expected_sha256"], "decrypt_file output sha256 mismatch"
            print("[PASS] core.decrypt_file tiny_png checksum")
        except AssertionError as exc:
            print(f"[FAIL] {exc}")
            failures += 1

        cli_out = tmpdir / "cli-out"
        completed = subprocess.run(
            [sys.executable, str(ROOT / "cli.py"), str(encrypted_path), "--out", str(cli_out)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        cli_output = cli_out / "tiny_png_decrypted.png"
        cli_ok = (
            completed.returncode == 0
            and cli_output.exists()
            and sha256(cli_output.read_bytes()) == tiny_png["expected_sha256"]
        )
        if cli_ok:
            print("[PASS] cli.py tiny_png checksum")
        else:
            print("[FAIL] cli.py tiny_png checksum")
            print(completed.stdout)
            print(completed.stderr)
            failures += 1

    if failures:
        print(f"{failures} FAILURE(S)")
        return 1
    print("CHECKSUM FIXTURE TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
