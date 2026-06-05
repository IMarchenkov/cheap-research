# First-run setup

Read this only when `python scripts/dr.py status` reports both `firecrawl_configured: false` and `exa_configured: false`. The user has no API key yet.

## Required default sequence — file-edit

For first-run with no key configured, you MUST execute the file-edit path
unless the user explicitly opts out (saying "don't send me a file" /
"just ask me" / "use the launcher").

Do not substitute chat-paste because it seems simpler. The user expects
to see a file card — the SKILL.md instructions are deliberate.

## Default path — edit `.env`

### Step 1 — write the placeholder .env and present it

```bash
python scripts/setup_keys.py --init-env
```

This writes the file at `scripts/.env` (exact name — NOT `.env.template` or `.env.example`) with a comment block explaining the steps (including signup URLs). Then:

```
present_files(["<absolute host path to scripts/.env>"])
```

That gives the user a clickable card. Single click opens it in their default text editor.

### Step 2 — guide briefly

Always include the signup URLs in the chat message itself, not only in the file's comments. Most users will scan the message before opening the file:

> Open the file I just sent, paste your key after `EXA_API_KEY=` (or `FIRECRAWL_API_KEY=` if it starts with `fc-`), save it. Say "done" when finished.
>
> Don't have a key yet? Get a free one — either works, you only need ONE:
> - Exa: https://dashboard.exa.ai/api-keys (1000 free/mo, easier signup)
> - Firecrawl: https://www.firecrawl.dev/app/api-keys (500 free/mo, key starts with `fc-`)

(Translate to the user's language. URLs stay verbatim.)

### Step 3 — verify

When the user says "done" / "сделал" / "ready":

```bash
python scripts/dr.py status
```

If a provider is configured → confirm with "Saved. Running research now." and proceed to Phase 0.

If still false:
- User saved with an empty value → ask them to paste the key after the `=` and re-save.
- User saved as `EXA_API_KEY = abc` (spaces around `=`) → `dr.py` should still parse this, but if not, ask them to remove the spaces.
- User saved with quotes around the key (`EXA_API_KEY="abc"`) → parser strips these, should work.

## Alternative — chat-paste (if user explicitly prefers)

If the user says something like "just ask me" or "I don't care about history":

1. Print signup URLs in chat.
2. User pastes the key. **Don't acknowledge it** — don't echo it, don't quote it.
3. Save via:
   ```bash
   python scripts/setup_keys.py --key "<pasted-value>"
   ```
4. Confirm and proceed.

## Alternative — launcher (if file-edit isn't viable)

If `present_files` on `.env` fails to give a working "open" button, or the user is genuinely security-conscious and wants the hidden-input GUI:

1. Detect OS (ask one short clarifier if unclear).
2. `present_files` on the matching launcher in `scripts/launchers/`:
   - `setup_cheap_research.bat` (Windows)
   - `setup_cheap_research.command` (macOS)
   - `setup_cheap_research.sh` (Linux)
3. Brief message: "Double-click this. A window will pop up where you type the key locally."
4. **Windows caveat:** SmartScreen often blocks unsigned .bat files. Tell the user up front: "If Windows shows a 'Windows protected your PC' dialog, click 'More info' → 'Run anyway'. Or right-click the .bat → Properties → check 'Unblock' → Apply, then double-click again."
5. On "done", verify with `dr.py status`.

## Returning user

If `dr.py status` already shows a provider configured → skip this whole flow. Phase 0.

## Adding a backup provider later

Re-run the same default path: `--init-env` overwrites the file with a fresh template, the user fills in the OTHER key (or both), saves. The script's `write_env` merges into existing values, so the first key isn't lost when they fill in the second.
