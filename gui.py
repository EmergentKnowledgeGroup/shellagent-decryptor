"""
ShellAgent Decryptor - desktop GUI.

A friendly tool to decrypt images/videos produced by the
ComfyUI-ShellAgent-Plugin (symmetric XOR cipher). Add local files or a whole
folder, or paste a URL to download + decrypt. The original format (PNG, MP4,
WebP, ...) is auto-detected from the decrypted bytes, and images are previewed.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import urllib.request

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import core

try:
    from PIL import Image, ImageTk  # optional, for image preview
    _HAS_PIL = True
except Exception:  # noqa: BLE001
    _HAS_PIL = False

APP_TITLE = "ShellAgent Decryptor"
IMAGE_EXTS = {"png", "gif", "webp", "jpg", "jpeg", "bmp"}


class DecryptorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("920x620")
        root.minsize(820, 560)

        self.queue: "queue.Queue[tuple]" = queue.Queue()
        self.files: list[str] = []
        self._preview_img = None  # keep a reference so Tk doesn't GC it

        self._build_ui()
        self.root.after(100, self._drain_queue)

    # ----------------------------------------------------------------- UI ----
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}

        # --- Top: key + output dir ---
        top = ttk.LabelFrame(self.root, text="Settings")
        top.pack(fill="x", **pad)

        ttk.Label(top, text="Decryption key:").grid(row=0, column=0,
                                                     sticky="w", padx=6, pady=6)
        self.key_var = tk.StringVar(value=core.DEFAULT_KEY.decode())
        ttk.Entry(top, textvariable=self.key_var, width=42).grid(
            row=0, column=1, sticky="we", padx=6, pady=6)
        ttk.Button(top, text="Reset key", command=self._reset_key).grid(
            row=0, column=2, padx=6)

        ttk.Label(top, text="Output folder:").grid(row=1, column=0,
                                                    sticky="w", padx=6, pady=6)
        self.out_var = tk.StringVar(value="")
        ttk.Entry(top, textvariable=self.out_var).grid(
            row=1, column=1, sticky="we", padx=6, pady=6)
        ttk.Button(top, text="Browse...", command=self._pick_out).grid(
            row=1, column=2, padx=6)
        top.columnconfigure(1, weight=1)

        # --- URL row ---
        urlf = ttk.LabelFrame(self.root, text="Download from URL (optional)")
        urlf.pack(fill="x", **pad)
        self.url_var = tk.StringVar()
        ttk.Entry(urlf, textvariable=self.url_var).pack(
            side="left", fill="x", expand=True, padx=6, pady=6)
        ttk.Button(urlf, text="Download && Decrypt",
                   command=self._on_download).pack(side="left", padx=6)

        # --- Middle: file list + preview ---
        middle = ttk.Frame(self.root)
        middle.pack(fill="both", expand=True, **pad)

        listf = ttk.LabelFrame(middle, text="Files to decrypt")
        listf.pack(side="left", fill="both", expand=True)

        btns = ttk.Frame(listf)
        btns.pack(fill="x", padx=4, pady=4)
        ttk.Button(btns, text="Add files...",
                   command=self._add_files).pack(side="left", padx=2)
        ttk.Button(btns, text="Add folder...",
                   command=self._add_folder).pack(side="left", padx=2)
        ttk.Button(btns, text="Remove selected",
                   command=self._remove_selected).pack(side="left", padx=2)
        ttk.Button(btns, text="Clear",
                   command=self._clear_files).pack(side="left", padx=2)

        self.listbox = tk.Listbox(listf, selectmode="extended",
                                  activestyle="dotbox")
        self.listbox.pack(fill="both", expand=True, padx=4, pady=4)

        prevf = ttk.LabelFrame(middle, text="Preview")
        prevf.pack(side="left", fill="both", padx=(8, 0))
        prevf.configure(width=300)
        self.preview = tk.Label(prevf, text="(image preview\nappears here)",
                                width=36, height=16, anchor="center",
                                relief="sunken", background="#202020",
                                foreground="#cccccc")
        self.preview.pack(fill="both", expand=True, padx=6, pady=6)

        # --- Action row ---
        act = ttk.Frame(self.root)
        act.pack(fill="x", **pad)
        self.decrypt_btn = ttk.Button(act, text="Decrypt all",
                                      command=self._on_decrypt)
        self.decrypt_btn.pack(side="left", padx=4)
        ttk.Button(act, text="Open output folder",
                   command=self._open_out).pack(side="left", padx=4)
        self.progress = ttk.Progressbar(act, mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=8)

        # --- Log ---
        logf = ttk.LabelFrame(self.root, text="Log")
        logf.pack(fill="both", expand=False, **pad)
        self.log = tk.Text(logf, height=9, wrap="word",
                           background="#111111", foreground="#d0d0d0")
        self.log.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        sb = ttk.Scrollbar(logf, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set, state="disabled")

        if not _HAS_PIL:
            self._log("Note: Pillow not installed - image preview disabled.")

    # ----------------------------------------------------------- helpers ----
    def _log(self, msg: str):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _reset_key(self):
        self.key_var.set(core.DEFAULT_KEY.decode())

    def _pick_out(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self.out_var.set(d)

    def _refresh_list(self):
        self.listbox.delete(0, "end")
        for f in self.files:
            self.listbox.insert("end", os.path.basename(f))

    def _add_files(self):
        paths = filedialog.askopenfilenames(title="Select encrypted files")
        for p in paths:
            if p not in self.files:
                self.files.append(p)
        self._refresh_list()

    def _add_folder(self):
        d = filedialog.askdirectory(title="Select a folder of encrypted files")
        if not d:
            return
        for name in sorted(os.listdir(d)):
            full = os.path.join(d, name)
            if os.path.isfile(full) and full not in self.files:
                self.files.append(full)
        self._refresh_list()

    def _remove_selected(self):
        for i in reversed(self.listbox.curselection()):
            del self.files[i]
        self._refresh_list()

    def _clear_files(self):
        self.files.clear()
        self._refresh_list()

    def _out_dir(self) -> str | None:
        return self.out_var.get().strip() or None

    def _open_out(self):
        d = self._out_dir()
        if not d and self.files:
            d = os.path.join(os.path.dirname(os.path.abspath(self.files[0])),
                             "decrypted")
        if d and os.path.isdir(d):
            try:
                if sys.platform == "darwin":
                    subprocess.run(["open", d], check=False)
                elif sys.platform.startswith("win"):
                    os.startfile(d)  # type: ignore[attr-defined]  # Windows only
                else:
                    subprocess.run(["xdg-open", d], check=False)
            except Exception:  # noqa: BLE001
                self._log(f"Output folder: {d}")
        else:
            messagebox.showinfo(APP_TITLE, "No output folder yet. "
                                           "Decrypt something first.")

    def _set_busy(self, busy: bool):
        self.decrypt_btn.configure(state="disabled" if busy else "normal")

    # ------------------------------------------------------------- actions --
    def _on_decrypt(self):
        if not self.files:
            messagebox.showinfo(APP_TITLE, "Add some files first.")
            return
        try:
            key = core.parse_key(self.key_var.get())
            if not key:
                raise ValueError("empty key")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Invalid key: {exc}")
            return

        self._set_busy(True)
        self.progress.configure(maximum=len(self.files), value=0)
        files = list(self.files)
        out_dir = self._out_dir()
        threading.Thread(target=self._worker, args=(files, out_dir, key),
                         daemon=True).start()

    def _worker(self, files, out_dir, key):
        ok = 0
        for path in files:
            res = core.decrypt_file(path, out_dir, key)
            self.queue.put(("result", res))
            if res["ok"]:
                ok += 1
        self.queue.put(("done", (ok, len(files))))

    def _on_download(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showinfo(APP_TITLE, "Paste a URL first.")
            return
        try:
            key = core.parse_key(self.key_var.get())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_TITLE, f"Invalid key: {exc}")
            return
        self._set_busy(True)
        threading.Thread(target=self._download_worker,
                         args=(url, self._out_dir(), key),
                         daemon=True).start()

    def _download_worker(self, url, out_dir, key):
        try:
            self.queue.put(("log", f"Downloading {url} ..."))
            with urllib.request.urlopen(url, timeout=60) as resp:
                data = resp.read()
            decrypted, ext, desc = core.decrypt_bytes(data, key)
            name = os.path.splitext(os.path.basename(url.split("?")[0]))[0] \
                or "downloaded"
            target_dir = out_dir or os.path.join(os.getcwd(), "decrypted")
            os.makedirs(target_dir, exist_ok=True)
            out_path = os.path.join(target_dir, f"{name}_decrypted.{ext}")
            with open(out_path, "wb") as f:
                f.write(decrypted)
            self.queue.put(("result", {"ok": True, "src": url, "out": out_path,
                                       "ext": ext, "desc": desc,
                                       "size": len(decrypted), "error": None}))
        except Exception as exc:  # noqa: BLE001
            self.queue.put(("result", {"ok": False, "src": url, "out": None,
                                       "ext": None, "desc": None, "size": 0,
                                       "error": str(exc)}))
        self.queue.put(("done", None))

    # -------------------------------------------------------- event pump ----
    def _drain_queue(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "result":
                    self._handle_result(payload)
                elif kind == "done":
                    self._set_busy(False)
                    if isinstance(payload, tuple):
                        ok, total = payload
                        self._log(f"--- Done: {ok}/{total} succeeded ---")
        except queue.Empty:
            pass
        self.root.after(100, self._drain_queue)

    def _handle_result(self, res: dict):
        name = os.path.basename(res["src"])
        if res["ok"]:
            self.progress.step(1)
            self._log(f"[OK] {name} -> {res['desc']}")
            self._log(f"     {res['out']} ({res['size']:,} bytes)")
            if res["ext"] in IMAGE_EXTS:
                self._show_preview(res["out"])
        else:
            self._log(f"[FAIL] {name}: {res['error']}")

    def _show_preview(self, path: str):
        if not _HAS_PIL:
            return
        try:
            img = Image.open(path)
            img.thumbnail((280, 280))
            self._preview_img = ImageTk.PhotoImage(img)
            self.preview.configure(image=self._preview_img, text="")
        except Exception as exc:  # noqa: BLE001
            self._log(f"     (preview failed: {exc})")


def main():
    try:
        root = tk.Tk()
        try:
            ttk.Style().theme_use("clam")
        except Exception:  # noqa: BLE001
            pass
        DecryptorApp(root)
        root.mainloop()
    except Exception as exc:  # noqa: BLE001 - windowed exe has no console
        try:
            log_path = os.path.join(os.path.expanduser("~"),
                                    "shellagent_decryptor_error.log")
            with open(log_path, "w", encoding="utf-8") as f:
                import traceback
                traceback.print_exc(file=f)
            messagebox.showerror(APP_TITLE,
                                 f"Fatal error: {exc}\nSee {log_path}")
        except Exception:
            print(f"Fatal error: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
