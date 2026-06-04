# ShellAgent Decryptor

Decrypts the images/videos produced by
[ComfyUI-ShellAgent-Plugin](https://github.com/myshell-ai/ComfyUI-ShellAgent-Plugin)
and restores them to their **original viewable format** (PNG, MP4, WebP, GIF,
MOV, WebM, AVI, …).

## How the plugin's "encryption" works

It is a symmetric **XOR stream cipher** with a fixed key hard-coded in the
plugin (`comfy-nodes/output_image.py`, `output_video_encrypt.py`):

```
KEY = b"ShellAgentSecretKey2024!"          # 24 ASCII bytes
encrypted[i] = original[i] XOR KEY[i % 24]
```

Because XOR is symmetric, **decrypting is the same operation as encrypting** —
apply the same key again and the original bytes return. This tool does exactly
that, then sniffs the magic bytes to give the file its correct extension.

## Use it

### GUI (no coding)
- **Add files / Add folder**, or paste a **URL** (e.g. a ComfyUI
  `/view?filename=...&type=output` link) to download + decrypt.
- The key field is pre-filled with the plugin's key; change it only if needed
  (plain text, `hex:AABB...`, or `0x...`).
- Output goes to a `decrypted/` folder (or pick your own). Images preview in the
  panel.

### CLI
```bash
python cli.py ShellAgent_Encrypted_00001.mp4
python cli.py ./output_folder --out ./restored
python cli.py --url "http://127.0.0.1:8188/view?filename=x.png&type=output"
python cli.py file.bin --key "ShellAgentSecretKey2024!"
```

### Run from source
```bash
pip install -r requirements.txt   # Pillow (preview) — Tkinter ships with Python
python gui.py
```

## Build installers

### Windows `.exe`
```bat
build_windows.bat
:: -> dist\ShellAgentDecryptor.exe   (single file, no Python needed)
```

### macOS `.dmg`  (must be built on a Mac)
A `.dmg` can only be produced on macOS. Two ways:

1. **On any Mac** — copy this folder over and run:
   ```bash
   chmod +x build_macos.sh
   ./build_macos.sh
   # -> dist/ShellAgentDecryptor.dmg  (drag the app to Applications)
   ```
2. **In the cloud (no Mac required)** — push this folder to a GitHub repo. The
   included workflow `.github/workflows/build.yml` builds the `.dmg` on a macOS
   runner and a `.exe` on a Windows runner; download them from the run's
   *Artifacts*. Or trigger it manually via the **Actions → Build installers →
   Run workflow** button.

**Gatekeeper note:** the app is unsigned/not notarized. On first launch,
right-click the app → **Open** (or run `xattr -cr "/Applications/ShellAgent Decryptor.app"`).

## Files
| File | Purpose |
|------|---------|
| `core.py` | XOR cipher + magic-byte format detection (zero dependencies) |
| `gui.py` | Tkinter desktop app (the packaged installer's entry point) |
| `cli.py` | Command-line interface |
| `selftest.py` | Verifies the round-trip exactly reverses the plugin's cipher |
| `tests/check_fixture_checksums.py` | Verifies synthetic encrypted fixtures with SHA-256 checksums |
| `build_macos.sh` / `build_windows.bat` | Local installer builders |
| `.github/workflows/build.yml` | Cloud build of both installers |

## Fixture checksum tests

```bash
python tests/check_fixture_checksums.py
```

The checksum test uses tiny synthetic encrypted fixtures, not private media. It
verifies deterministic core decryption, file output, CLI output, wrong-key
rejection, and unsupported-format handling.
