#!/usr/bin/env python3
"""
setup_keys.py - first-time setup for the cheap-research skill.

DESIGN: the user's API key never enters the chat. Setup happens locally — three
paths in order of friendliness:

  1. --init-env            Writes a placeholder file at scripts/.env (exactly
                           that filename - NOT .env.template, NOT .env.example).
                           Has comments + signup URLs inside. User opens it in
                           Notepad / TextEdit / gedit, pastes the key after the
                           = sign, saves. RECOMMENDED default for non-technical
                           users.

  2. interactive (GUI/TUI) Opens a tkinter window or terminal getpass prompt
                           where the user types the key locally. For users who
                           prefer a launcher (.bat / .command / .sh).

  3. --key / --exa-key /   Non-interactive. Only for trusted local automation
     --firecrawl-key       (NOT for chat-pasted keys).

The key is written to scripts/.env next to this script.

MODES

  python scripts/setup_keys.py --init-env
      Write placeholder scripts/.env (exact name) with comments + URLs.

  python scripts/setup_keys.py
      Auto-pick GUI or terminal; user enters the key locally.

  python scripts/setup_keys.py --gui     # force GUI
  python scripts/setup_keys.py --tui     # force terminal
  python scripts/setup_keys.py --check   # show what's configured

  python scripts/setup_keys.py --instructions --host-path "..."
      For Claude in the chat sandbox: prints user-facing launcher instructions.

  python scripts/setup_keys.py --key <value>
      Non-interactive save (auto-detects provider from prefix).

Either one provider alone is fully valid; having both enables auto-failover.
"""

import argparse
import getpass
import os
import re
import stat
import subprocess
import sys
import webbrowser
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_PATH = SCRIPT_DIR / ".env"
DR_PATH = SCRIPT_DIR / "dr.py"

EXA_SIGNUP_URL = "https://exa.ai"
EXA_KEYS_URL = "https://dashboard.exa.ai/api-keys"
FIRECRAWL_SIGNUP_URL = "https://www.firecrawl.dev"
FIRECRAWL_KEYS_URL = "https://www.firecrawl.dev/app/api-keys"

BORDER = "-" * 60

PLACEHOLDER_ENV = """# Paste your API key after the = sign, save this file,
# then say "done" in the chat. Either Exa OR Firecrawl is fine - you only need one.
#
# Get a free key:
#   Exa:        https://dashboard.exa.ai/api-keys      (1000 free/month)
#   Firecrawl:  https://www.firecrawl.dev/app/api-keys (500 free/month, key starts with fc-)

EXA_API_KEY=
FIRECRAWL_API_KEY=
"""


def detect_provider(key):
    return "firecrawl" if key.startswith("fc-") else "exa"


def valid_exa(k):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{16,}", k))


def valid_firecrawl(k):
    return k.startswith("fc-") and len(k) >= 20


def read_existing_env(path):
    if not Path(path).is_file():
        return {}
    out = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def write_placeholder(path):
    Path(path).write_text(PLACEHOLDER_ENV, encoding="utf-8")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        pass
    print(f"Wrote placeholder .env -> {path}")


def write_env(values, path):
    existing = read_existing_env(path)
    for k, v in values.items():
        existing[k] = v
    lines = [
        "# cheap-research API keys - written by setup_keys.py",
        "# Don't commit this file or share it.",
        "",
    ]
    order = ["EXA_API_KEY", "FIRECRAWL_API_KEY"]
    for k in order:
        if existing.get(k):
            lines.append(f"{k}={existing[k]}")
    for k, v in existing.items():
        if k not in order and v:
            lines.append(f"{k}={v}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except Exception:
        pass


def verify():
    print(BORDER)
    print(" Verifying...")
    print(BORDER)
    print()
    try:
        proc = subprocess.run(
            [sys.executable, str(DR_PATH), "status"],
            capture_output=True, text=True, timeout=20,
        )
    except Exception as e:
        print(f"  Couldn't run dr.py: {e}")
        return False
    out = proc.stdout
    if '"firecrawl_configured": true' in out or '"exa_configured": true' in out:
        print("  OK - at least one provider is configured. You're set.")
        return True
    print("  FAIL - status check says no provider is visible.")
    for line in out.splitlines():
        print(f"      {line}")
    return False


def show_check(path):
    existing = read_existing_env(path)
    print(f"Current state of {path}:")
    for k in ("EXA_API_KEY", "FIRECRAWL_API_KEY"):
        v = existing.get(k)
        if v:
            print(f"  {k}:  ...{v[-4:]}  (set, last 4 chars)")
        else:
            print(f"  {k}:  not set")
    print()
    print("Get keys here:")
    print(f"  Exa:        {EXA_KEYS_URL}")
    print(f"  Firecrawl:  {FIRECRAWL_KEYS_URL}")
    print()
    verify()


def print_instructions(env_path, host_path=None):
    script_path = host_path or str(SCRIPT_DIR / "setup_keys.py")
    print(f"""I won't ask for your API key in the chat - that's a security risk
(the key would end up in conversation history).

Run setup on YOUR computer instead. Open a terminal and run:

    python "{script_path}"

A small window (or terminal prompt) will appear locally where you can
enter the key safely. Your key never leaves your machine.

Get a free key first - either works, you only need ONE:

  - Exa (recommended, 1000 free/month):
      Sign up:  {EXA_SIGNUP_URL}
      Get key:  {EXA_KEYS_URL}

  - Firecrawl (500 free credits/month, key starts with fc-):
      Sign up:  {FIRECRAWL_SIGNUP_URL}
      Get key:  {FIRECRAWL_KEYS_URL}

When you've finished, type "done" in chat and I'll verify the setup.""")


def have_display():
    if sys.platform.startswith("win") or sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def gui_setup(env_path):
    try:
        import tkinter as tk
        from tkinter import ttk, messagebox
    except Exception as e:
        print(f"tkinter not available ({e}); falling back to terminal.")
        return tui_setup(env_path)

    result = {"saved": False, "value_pair": None}

    root = tk.Tk()
    root.title("cheap-research - setup")
    root.geometry("520x340")
    root.resizable(False, False)
    pad = {"padx": 14, "pady": 6}

    ttk.Label(root, text="API key setup", font=("", 14, "bold")).pack(anchor="w", **pad)
    ttk.Label(
        root,
        text=("Paste ONE key (Exa or Firecrawl). Your key stays on this computer.\n"
              "Firecrawl keys start with `fc-`; everything else is treated as Exa."),
        wraplength=490, justify="left",
    ).pack(anchor="w", padx=14)

    key_var = tk.StringVar()
    entry_frame = ttk.Frame(root)
    entry_frame.pack(fill="x", **pad)
    ttk.Label(entry_frame, text="Key:").pack(side="left")
    entry = ttk.Entry(entry_frame, textvariable=key_var, show="*", width=48)
    entry.pack(side="left", padx=8)
    entry.focus_set()

    show_var = tk.BooleanVar(value=False)
    def toggle_show():
        entry.config(show="" if show_var.get() else "*")
    ttk.Checkbutton(root, text="Show key", variable=show_var, command=toggle_show).pack(anchor="w", padx=14)

    links_frame = ttk.LabelFrame(root, text="Don't have a key yet?")
    links_frame.pack(fill="x", **pad)
    ttk.Label(links_frame, text="Get a free one:").pack(anchor="w", padx=8, pady=(6, 0))
    btns = ttk.Frame(links_frame)
    btns.pack(anchor="w", padx=8, pady=4)
    ttk.Button(btns, text="Open Exa (recommended)",
               command=lambda: webbrowser.open(EXA_KEYS_URL)).pack(side="left", padx=(0, 6))
    ttk.Button(btns, text="Open Firecrawl",
               command=lambda: webbrowser.open(FIRECRAWL_KEYS_URL)).pack(side="left")

    status_var = tk.StringVar(value="")
    ttk.Label(root, textvariable=status_var, foreground="#666").pack(anchor="w", padx=14)

    def on_save():
        key = key_var.get().strip()
        if not key:
            status_var.set("Empty key - paste it above.")
            return
        provider = detect_provider(key)
        env_var = "EXA_API_KEY" if provider == "exa" else "FIRECRAWL_API_KEY"
        validator = valid_exa if provider == "exa" else valid_firecrawl
        if not validator(key):
            if not messagebox.askyesno(
                "Unusual key format",
                f"That doesn't look like a typical {provider} key. Save anyway?",
            ):
                return
        try:
            write_env({env_var: key}, env_path)
        except Exception as e:
            messagebox.showerror("Save failed", f"Couldn't write {env_path}:\n{e}")
            return
        result["saved"] = True
        result["value_pair"] = (env_var, key)
        root.destroy()

    def on_cancel():
        root.destroy()

    btn_frame = ttk.Frame(root)
    btn_frame.pack(fill="x", **pad)
    ttk.Button(btn_frame, text="Save key", command=on_save).pack(side="right", padx=(6, 0))
    ttk.Button(btn_frame, text="Cancel", command=on_cancel).pack(side="right")

    root.bind("<Return>", lambda e: on_save())
    root.bind("<Escape>", lambda e: on_cancel())
    root.mainloop()

    if not result["saved"]:
        print("No key saved.")
        return 1
    env_var = result["value_pair"][0]
    print(f"Saved {env_var} -> {env_path}")
    ok = verify()
    return 0 if ok else 1


def ask_visible(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(1)


def tui_setup(env_path):
    print()
    print(BORDER)
    print(" cheap-research - first-time setup (terminal)")
    print(BORDER)
    print()
    existing = read_existing_env(env_path)
    if existing.get("EXA_API_KEY") or existing.get("FIRECRAWL_API_KEY"):
        print(f"Already configured ({env_path}):")
        for k in ("EXA_API_KEY", "FIRECRAWL_API_KEY"):
            v = existing.get(k)
            if v:
                print(f"  {k} = ...{v[-4:]}")
        ans = ask_visible("Replace? [y/N]: ").lower()
        if ans not in ("y", "yes"):
            print("Keeping existing. Verifying...\n")
            verify()
            return 0

    print("Get a free key first if you don't have one:")
    print(f"  Exa:        {EXA_KEYS_URL}")
    print(f"  Firecrawl:  {FIRECRAWL_KEYS_URL}")
    print()
    print("Firecrawl keys start with `fc-`; anything else is treated as Exa.")
    print("Input will be hidden as you type.")
    print()

    try:
        key = getpass.getpass("API key: ").strip()
    except Exception:
        key = ask_visible("API key: ").strip()

    if not key:
        print("No key entered. Re-run when you have one.")
        return 1

    provider = detect_provider(key)
    env_var = "EXA_API_KEY" if provider == "exa" else "FIRECRAWL_API_KEY"
    validator = valid_exa if provider == "exa" else valid_firecrawl
    if not validator(key):
        ans = ask_visible(f"That doesn't look like a typical {provider} key. Save anyway? [y/N]: ").lower()
        if ans not in ("y", "yes"):
            print("Aborted.")
            return 1

    write_env({env_var: key}, env_path)
    print(f"Saved {env_var} -> {env_path}")
    ok = verify()
    return 0 if ok else 1


def parse_args():
    p = argparse.ArgumentParser(
        prog="setup_keys",
        description="Local setup for cheap-research API keys.",
    )
    p.add_argument("--init-env", action="store_true",
                   help="write placeholder scripts/.env (NOT .env.template / .env.example) for the user to edit")
    p.add_argument("--gui", action="store_true", help="force the tkinter GUI window")
    p.add_argument("--tui", action="store_true", help="force the terminal interactive flow")
    p.add_argument("--instructions", action="store_true",
                   help="(for the chat sandbox) print user-facing launch instructions")
    p.add_argument("--host-path",
                   help="(with --instructions) host-side absolute path to this script")
    p.add_argument("--key", help="API key, auto-detect provider from prefix (non-interactive)")
    p.add_argument("--exa-key", help="Exa API key (explicit, non-interactive)")
    p.add_argument("--firecrawl-key", help="Firecrawl API key (explicit, non-interactive)")
    p.add_argument("--no-verify", action="store_true", help="skip dr.py status check")
    p.add_argument("--check", action="store_true", help="report current state, don't change")
    p.add_argument("--env-path", default=str(DEFAULT_ENV_PATH),
                   help=f"where to write the env file (default: {DEFAULT_ENV_PATH})")
    return p.parse_args()


def main():
    args = parse_args()
    env_path = args.env_path

    if args.instructions:
        print_instructions(env_path, host_path=args.host_path)
        return 0

    if args.check:
        show_check(env_path)
        return 0

    if args.init_env:
        write_placeholder(env_path)
        return 0

    values = {}
    if args.exa_key:
        values["EXA_API_KEY"] = args.exa_key
    if args.firecrawl_key:
        values["FIRECRAWL_API_KEY"] = args.firecrawl_key
    if args.key:
        provider = detect_provider(args.key)
        env_var = "EXA_API_KEY" if provider == "exa" else "FIRECRAWL_API_KEY"
        if env_var not in values:
            values[env_var] = args.key

    if values:
        write_env(values, env_path)
        provided = ", ".join(values.keys())
        print(f"Saved {provided} -> {env_path}")
        if args.no_verify:
            return 0
        ok = verify()
        return 0 if ok else 1

    if args.tui:
        return tui_setup(env_path)
    if args.gui:
        return gui_setup(env_path)
    if have_display():
        return gui_setup(env_path)
    return tui_setup(env_path)


if __name__ == "__main__":
    sys.exit(main())
