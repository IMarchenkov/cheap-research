#!/usr/bin/env python3
"""
dr.py - Provider-agnostic search/scrape CLI for the deep-research skill.

Wraps Firecrawl and Exa REST APIs. Returns a stable JSON contract on stdout.
Stdlib only - no pip install required.

API keys: env vars (FIRECRAWL_API_KEY / EXA_API_KEY) or a .env file. Lookup
order (first match wins per key; shell env vars always override file values):
  1. --env-file PATH        (CLI flag)
  2. $DR_ENV_FILE           (env var)
  3. ./.env                 (cwd)
  4. <script_dir>/.env      (next to dr.py)
  5. <skill_dir>/.env       (one level up from scripts/)
  6. ~/.dr.env              (home)

Get keys at:
  Exa:        https://dashboard.exa.ai/api-keys
  Firecrawl:  https://www.firecrawl.dev/app/api-keys

Subcommands: status | search | scrape | find-similar
Contract: {ok, subcommand, provider_used, results, failover_notes, warnings, errors}
Exit codes: 0 ok, 1 transient/usage, 2 no_provider, 3 misuse

Either provider alone is fully valid - the skill works with just Exa OR just
Firecrawl. Having both enables automatic failover when one hits limits.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from datetime import date, timedelta
from urllib import error as urlerror
from urllib import request
from urllib.parse import urlparse


def _load_env_files(explicit_path=None):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if explicit_path:
        candidates.append(explicit_path)
    if os.environ.get("DR_ENV_FILE"):
        candidates.append(os.environ["DR_ENV_FILE"])
    candidates += [
        os.path.join(os.getcwd(), ".env"),
        os.path.join(script_dir, ".env"),
        os.path.join(os.path.dirname(script_dir), ".env"),
        os.path.expanduser("~/.dr.env"),
    ]
    loaded = []
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, _, v = line.partition("=")
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
            loaded.append(path)
        except Exception:
            continue
    return loaded


_LOADED_ENV_PATHS = _load_env_files()
FIRECRAWL_BASE = os.environ.get("FIRECRAWL_BASE", "https://api.firecrawl.dev")
EXA_BASE = os.environ.get("EXA_BASE", "https://api.exa.ai")

EXA_KEYS_URL = "https://dashboard.exa.ai/api-keys"
FIRECRAWL_KEYS_URL = "https://www.firecrawl.dev/app/api-keys"


def log(msg, quiet=False):
    if not quiet:
        print("[dr] " + msg, file=sys.stderr, flush=True)


def domain_of(url):
    try:
        host = urlparse(url).hostname or ""
        return host.removeprefix("www.")
    except Exception:
        return ""


def date_from_to_firecrawl_tbs(value):
    return {
        "1d": "qdr:d", "1w": "qdr:w", "1m": "qdr:m", "30d": "qdr:m",
        "6m": "qdr:m6", "1y": "qdr:y", "3y": "qdr:y3", "none": None,
    }.get(value, "qdr:y")


def date_from_to_exa_iso(value):
    days = {"1d": 1, "1w": 7, "1m": 30, "30d": 30, "6m": 180, "1y": 365, "3y": 1095}.get(value)
    if days is None:
        return None
    return (date.today() - timedelta(days=days)).isoformat()


def http_post_json(url, body, headers, timeout):
    data = json.dumps(body).encode("utf-8")
    hh = dict(headers)
    hh["Content-Type"] = "application/json"
    req = request.Request(url, data=data, headers=hh, method="POST")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            raw = resp.read().decode("utf-8", errors="replace")
    except urlerror.HTTPError as e:
        status = e.code
        try:
            raw = e.read().decode("utf-8", errors="replace")
        except Exception:
            raw = str(e)
    except Exception as e:
        return 0, None, "transport error: " + str(e)
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = None
    return status, parsed, raw


def is_rate_limit(status, raw):
    if status == 429:
        return True
    lowered = (raw or "").lower()
    tokens = ("rate limit", "rate_limited", "too many requests",
              "credits exhausted", "credit limit", "quota exceeded", "insufficient credits")
    return any(t in lowered for t in tokens)


class Firecrawl:
    name = "firecrawl"
    def __init__(self, api_key):
        self.h = {"Authorization": "Bearer " + api_key}

    def search(self, query, limit, date_from, timeout):
        body = {"query": query, "limit": limit}
        tbs = date_from_to_firecrawl_tbs(date_from)
        if tbs:
            body["tbs"] = tbs
        status, parsed, raw = http_post_json(FIRECRAWL_BASE + "/v1/search", body, self.h, timeout)
        if status != 200 or not parsed:
            return {"_fail": True, "_status": status, "_raw": raw[:500]}
        items = parsed.get("data") or parsed.get("results") or []
        results = []
        for it in items:
            url = it.get("url") or it.get("link") or ""
            if not url:
                continue
            results.append({
                "url": url,
                "title": it.get("title") or "",
                "snippet": it.get("description") or it.get("snippet") or "",
                "published_date": it.get("publishedDate") or it.get("date") or "",
                "domain": domain_of(url),
                "score": None,
            })
        return {"results": results}

    def scrape(self, urls, timeout):
        body = {"urls": urls, "formats": ["markdown"], "onlyMainContent": True}
        status, parsed, raw = http_post_json(FIRECRAWL_BASE + "/v1/batch/scrape", body, self.h, timeout)
        if status != 200 or not parsed:
            return {"_fail": True, "_status": status, "_raw": raw[:500]}
        items = parsed.get("data") or []
        results = []
        seen = set()
        for it in items:
            md = it.get("markdown") or ""
            meta = it.get("metadata") or {}
            url = meta.get("sourceURL") or it.get("url") or ""
            if not url:
                continue
            seen.add(url)
            char_count = len(md)
            results.append({
                "url": url,
                "title": meta.get("title") or "",
                "markdown": md,
                "published_date": meta.get("publishedTime") or "",
                "char_count": char_count,
                "status": "ok" if char_count >= 500 else "blocked",
                "provider": self.name,
            })
        for u in urls:
            if u not in seen:
                results.append({
                    "url": u, "title": "", "markdown": "", "published_date": "",
                    "char_count": 0, "status": "failed", "provider": self.name,
                })
        return {"results": results}


class Exa:
    name = "exa"
    def __init__(self, api_key):
        self.h = {"x-api-key": api_key}

    def search(self, query, limit, date_from, timeout):
        body = {"query": query, "numResults": limit, "type": "auto"}
        iso = date_from_to_exa_iso(date_from)
        if iso:
            body["startPublishedDate"] = iso
        status, parsed, raw = http_post_json(EXA_BASE + "/search", body, self.h, timeout)
        if status != 200 or not parsed:
            return {"_fail": True, "_status": status, "_raw": raw[:500]}
        results = []
        for it in parsed.get("results", []):
            url = it.get("url") or ""
            if not url:
                continue
            results.append({
                "url": url,
                "title": it.get("title") or "",
                "snippet": it.get("text") or "",
                "published_date": it.get("publishedDate") or "",
                "domain": domain_of(url),
                "score": it.get("score"),
            })
        return {"results": results}

    def scrape(self, urls, timeout):
        body = {"ids": urls, "text": True, "livecrawl": "auto"}
        status, parsed, raw = http_post_json(EXA_BASE + "/contents", body, self.h, timeout)
        if status != 200 or not parsed:
            return {"_fail": True, "_status": status, "_raw": raw[:500]}
        results = []
        for it in parsed.get("results", []):
            url = it.get("url") or ""
            if not url:
                continue
            md = it.get("text") or ""
            char_count = len(md)
            results.append({
                "url": url,
                "title": it.get("title") or "",
                "markdown": md,
                "published_date": it.get("publishedDate") or "",
                "char_count": char_count,
                "status": "ok" if char_count >= 500 else "blocked",
                "provider": self.name,
            })
        return {"results": results}

    def find_similar(self, url, limit, timeout):
        body = {"url": url, "numResults": limit, "excludeSourceDomain": True}
        status, parsed, raw = http_post_json(EXA_BASE + "/findSimilar", body, self.h, timeout)
        if status != 200 or not parsed:
            return {"_fail": True, "_status": status, "_raw": raw[:500]}
        results = []
        for it in parsed.get("results", []):
            url = it.get("url") or ""
            if not url:
                continue
            results.append({
                "url": url,
                "title": it.get("title") or "",
                "snippet": it.get("text") or "",
            })
        return {"results": results}


def configured_providers():
    return {
        "firecrawl": os.environ.get("FIRECRAWL_API_KEY"),
        "exa": os.environ.get("EXA_API_KEY"),
    }


def make_provider(name, cfg):
    if name == "firecrawl" and cfg["firecrawl"]:
        return Firecrawl(cfg["firecrawl"])
    if name == "exa" and cfg["exa"]:
        return Exa(cfg["exa"])
    return None


def choose_primary(preference, cfg):
    avail = [k for k, v in cfg.items() if v]
    if preference == "auto":
        if "firecrawl" in avail:
            return "firecrawl", [n for n in ["exa"] if n in avail]
        if "exa" in avail:
            return "exa", []
        return None, []
    if preference in avail:
        return preference, []
    return None, []


def _other_provider(name):
    return "exa" if name == "firecrawl" else "firecrawl"


def _suggest_failover(failed_provider, configured):
    other = _other_provider(failed_provider)
    if configured.get(other):
        return None
    flag = "--exa-key" if other == "exa" else "--firecrawl-key"
    url = EXA_KEYS_URL if other == "exa" else FIRECRAWL_KEYS_URL
    return (
        f"Only {failed_provider} is configured and it's hitting rate or credit limits. "
        f"Adding {other} as a free backup is one command: "
        f"`python scripts/setup_keys.py {flag} <key>`. "
        f"Get a key at {url}."
    )


def _ok(sub, provider, results, failover_notes, warnings=None):
    return {
        "ok": True, "subcommand": sub, "provider_used": provider,
        "results": results, "failover_notes": failover_notes,
        "warnings": warnings or [], "errors": [],
    }


def _err(sub, failover_notes, err, warnings=None):
    return {
        "ok": False, "subcommand": sub, "provider_used": "none",
        "results": [], "failover_notes": failover_notes,
        "warnings": warnings or [], "errors": [err],
    }


def _no_provider(sub):
    return {
        "ok": False, "subcommand": sub, "provider_used": "none",
        "results": [], "failover_notes": [],
        "warnings": [], "errors": [
            f"no_provider: set FIRECRAWL_API_KEY or EXA_API_KEY (env var or .env file). "
            f"Easiest setup: `python scripts/setup_keys.py`. "
            f"Get keys at {EXA_KEYS_URL} or {FIRECRAWL_KEYS_URL}."
        ],
    }


def cmd_status(args):
    cfg = configured_providers()
    warnings = []
    if not (cfg["firecrawl"] or cfg["exa"]):
        warnings.append(
            f"No provider configured. Run `python scripts/setup_keys.py` to set up. "
            f"Get keys at {EXA_KEYS_URL} or {FIRECRAWL_KEYS_URL}."
        )
    return {
        "ok": True, "subcommand": "status", "provider_used": "none",
        "results": [{
            "firecrawl_configured": bool(cfg["firecrawl"]),
            "exa_configured": bool(cfg["exa"]),
            "env_files_loaded": _LOADED_ENV_PATHS,
        }],
        "failover_notes": [], "warnings": warnings, "errors": [],
    }


def cmd_search(args):
    cfg = configured_providers()
    primary, chain = choose_primary(args.provider, cfg)
    if not primary:
        return _no_provider("search")
    notes = []
    order = [primary] + chain
    for i, name in enumerate(order):
        p = make_provider(name, cfg)
        if p is None:
            continue
        log("search -> " + name + ": " + repr(args.query), args.quiet)
        out = p.search(args.query, args.limit, args.date_from, args.timeout)
        if out.get("_fail"):
            notes.append(name + " failed (status=" + str(out.get("_status")) + ", body=" + repr(out.get("_raw", "")[:120]) + ")")
            if is_rate_limit(out.get("_status", 0), out.get("_raw", "")):
                time.sleep(30)
                out2 = p.search(args.query, args.limit, args.date_from, args.timeout)
                if not out2.get("_fail"):
                    return _ok("search", name, out2["results"], notes)
                notes.append(name + " retry also failed")
            if i + 1 < len(order):
                continue
            suggestion = _suggest_failover(name, cfg)
            warnings = [suggestion] if suggestion else []
            return _err("search", notes, "all providers failed; last=" + name, warnings=warnings)
        return _ok("search", name, out["results"], notes)
    return _no_provider("search")


def cmd_scrape(args):
    cfg = configured_providers()
    primary, chain = choose_primary(args.provider, cfg)
    if not primary:
        return _no_provider("scrape")
    urls = [u.strip() for u in args.urls.split(",") if u.strip()]
    if not urls:
        return _err("scrape", [], "no urls given")
    notes = []
    remaining = urls
    acc = []
    used = set()
    order = [primary] + chain
    for i, name in enumerate(order):
        if not remaining:
            break
        p = make_provider(name, cfg)
        if p is None:
            continue
        log("scrape -> " + name + ": " + str(len(remaining)) + " url(s)", args.quiet)
        out = p.scrape(remaining, args.timeout)
        if out.get("_fail"):
            notes.append(name + " batch failed (status=" + str(out.get("_status")) + ", body=" + repr(out.get("_raw", "")[:120]) + ")")
            if is_rate_limit(out.get("_status", 0), out.get("_raw", "")):
                time.sleep(30)
                out = p.scrape(remaining, args.timeout)
                if out.get("_fail"):
                    notes.append(name + " retry also failed")
                    if i + 1 < len(order):
                        continue
            elif i + 1 < len(order):
                notes.append("failing over for remaining " + str(len(remaining)) + " url(s)")
                continue
            if i + 1 >= len(order):
                for u in remaining:
                    acc.append({"url": u, "title": "", "markdown": "", "published_date": "",
                                "char_count": 0, "status": "failed", "provider": name})
                remaining = []
                break
        used.add(name)
        results = out.get("results", [])
        acc.extend(results)
        good = set(r["url"] for r in results if r["status"] == "ok")
        bad = [u for u in remaining if u not in good]
        if i + 1 < len(order) and bad:
            acc = [r for r in acc if r["url"] in good or r["provider"] != name]
            notes.append(name + ": " + str(len(bad)) + " URL(s) blocked/empty, retrying with next provider")
            remaining = bad
            continue
        remaining = []
        break
    label = "mixed" if len(used) > 1 else (next(iter(used)) if used else "none")
    warnings = []
    if used and len(used) == 1 and any("rate" in n.lower() or "credit" in n.lower() or "429" in n for n in notes):
        suggestion = _suggest_failover(next(iter(used)), cfg)
        if suggestion:
            warnings.append(suggestion)
    return _ok("scrape", label, acc, notes, warnings=warnings)


def cmd_find_similar(args):
    cfg = configured_providers()
    if not cfg["exa"]:
        return _err("find-similar", [],
                    f"find-similar requires EXA_API_KEY. Get a key at {EXA_KEYS_URL}.")
    p = Exa(cfg["exa"])
    log("find-similar -> exa: " + args.url, args.quiet)
    out = p.find_similar(args.url, args.limit, args.timeout)
    if out.get("_fail"):
        return _err("find-similar", [],
                    "exa failed (status=" + str(out.get("_status")) + ", body=" + repr(out.get("_raw", "")[:120]) + ")")
    return _ok("find-similar", "exa", out["results"], [])


def main(argv=None):
    p = argparse.ArgumentParser(prog="dr", description="Deep-research provider CLI (Firecrawl + Exa)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp, default_limit=10):
        sp.add_argument("--provider", choices=["auto", "firecrawl", "exa"], default="auto")
        sp.add_argument("--date-from", default="1y",
                        choices=["1d", "1w", "1m", "30d", "6m", "1y", "3y", "none"])
        sp.add_argument("--limit", type=int, default=default_limit)
        sp.add_argument("--timeout", type=int, default=60)
        sp.add_argument("--json-out", help="write contract to file instead of stdout")
        sp.add_argument("--env-file", help="path to a .env file (overrides default lookup)")
        sp.add_argument("--quiet", action="store_true")

    sp_status = sub.add_parser("status")
    sp_status.add_argument("--json-out")
    sp_status.add_argument("--env-file")
    sp_status.add_argument("--quiet", action="store_true")

    sp_search = sub.add_parser("search")
    sp_search.add_argument("--query", required=True)
    add_common(sp_search, default_limit=10)

    sp_scrape = sub.add_parser("scrape")
    sp_scrape.add_argument("--urls", required=True, help="comma-separated URLs")
    add_common(sp_scrape, default_limit=0)

    sp_sim = sub.add_parser("find-similar")
    sp_sim.add_argument("--url", required=True)
    add_common(sp_sim, default_limit=5)

    args = p.parse_args(argv)

    if getattr(args, "env_file", None):
        extra = _load_env_files(args.env_file)
        for path in extra:
            if path not in _LOADED_ENV_PATHS:
                _LOADED_ENV_PATHS.append(path)

    if args.cmd == "status":
        contract = cmd_status(args)
    elif args.cmd == "search":
        contract = cmd_search(args)
    elif args.cmd == "scrape":
        contract = cmd_scrape(args)
    elif args.cmd == "find-similar":
        contract = cmd_find_similar(args)
    else:
        return 3

    out_text = json.dumps(contract, ensure_ascii=False, indent=2)
    if getattr(args, "json_out", None):
        with open(args.json_out, "w", encoding="utf-8") as f:
            f.write(out_text)
        if not getattr(args, "quiet", False):
            log("wrote contract -> " + args.json_out, False)
    else:
        sys.stdout.write(out_text + "\n")

    if not contract["ok"]:
        if contract["errors"] and "no_provider" in contract["errors"][0]:
            return 2
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
