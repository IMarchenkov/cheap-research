#!/usr/bin/env python3
"""
render_html.py — convert a deep-research Markdown report into a clean,
Obsidian-style HTML reader using the bundled template.

Usage:
    python render_html.py \
        --md outputs/<slug>/report.md \
        --sources outputs/<slug>/sources.json \
        --out outputs/<slug>/report.html \
        --title "Optional override title" \
        --lang en

Inputs:
    --md: path to the synthesised Markdown report (Phase 6 output)
    --sources: optional sources.json with metadata for the source cards.
               If omitted, falls back to parsing the trailing "## Sources" /
               footnote definitions in the Markdown.
    --out: path to write the HTML to
    --title: override the H1 title; if omitted, taken from the Markdown's first H1
    --lang: ISO-639-1 code for the <html lang=""> attribute. Default "en".

The script needs the `markdown` package. If missing, it tries to install it
with --break-system-packages. If that also fails, it falls back to a tiny
built-in renderer (good enough for plain prose; less good for tables/code).
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

# ──────────────────────────────────────────────────────────────────────────
# Markdown rendering — try `markdown` package, fallback to built-in
# ──────────────────────────────────────────────────────────────────────────

def _ensure_markdown():
    try:
        import markdown  # noqa: F401
        return True
    except ImportError:
        pass
    # Try to install
    for args in (
        [sys.executable, "-m", "pip", "install", "--quiet", "markdown"],
        [sys.executable, "-m", "pip", "install", "--quiet", "--break-system-packages", "markdown"],
    ):
        try:
            subprocess.run(args, check=True, capture_output=True)
            import markdown  # noqa: F401
            return True
        except Exception:
            continue
    return False


def render_markdown(md_text: str) -> str:
    """Render Markdown to HTML. Uses python-markdown if available, else a tiny fallback."""
    if _ensure_markdown():
        import markdown
        return markdown.markdown(
            md_text,
            extensions=["extra", "footnotes", "tables", "sane_lists", "toc"],
            extension_configs={
                "footnotes": {"PLACE_MARKER": "///FOOTNOTES///"},
            },
        )
    # Minimal fallback — paragraphs + headings + bold/italic/code + links
    return _fallback_render(md_text)


def _fallback_render(md: str) -> str:
    """Tiny renderer for when python-markdown isn't installable. Best-effort."""
    out_lines = []
    in_code = False
    para = []

    def flush_para():
        if not para:
            return
        text = " ".join(para).strip()
        if text:
            out_lines.append(f"<p>{_inline(text)}</p>")
        para.clear()

    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            flush_para()
            if in_code:
                out_lines.append("</code></pre>")
                in_code = False
            else:
                out_lines.append("<pre><code>")
                in_code = True
            continue
        if in_code:
            out_lines.append(_escape(raw))
            continue
        if not line.strip():
            flush_para()
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            flush_para()
            level = len(m.group(1))
            text = _inline(m.group(2))
            slug = _slug(m.group(2))
            out_lines.append(f'<h{level} id="{slug}">{text}</h{level}>')
            continue
        if line.startswith("> "):
            flush_para()
            out_lines.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
            continue
        if re.match(r"^[-*]\s", line):
            flush_para()
            out_lines.append(f"<ul><li>{_inline(line[2:])}</li></ul>")
            continue
        para.append(line)
    flush_para()
    return "\n".join(out_lines)


def _inline(text: str) -> str:
    # bold **x**, italic *x*, code `x`, links [t](u), footnotes [^n]
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\[\^(\d+)\]", r'<sup class="footnote-ref"><a href="#fn\1">\1</a></sup>', text)
    return text


def _escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _slug(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower())
    s = re.sub(r"[\s_-]+", "-", s).strip("-")
    return s or "section"


# ──────────────────────────────────────────────────────────────────────────
# Post-processing: TOC, citations, tags, source cards
# ──────────────────────────────────────────────────────────────────────────

HEADING_RE = re.compile(r'<h([23])(\s[^>]*)?>(.*?)</h\1>', re.IGNORECASE | re.DOTALL)

def extract_toc(html: str) -> str:
    """Return TOC <li> entries built from H2/H3 headings."""
    items = []
    for match in HEADING_RE.finditer(html):
        level = match.group(1)
        attrs = match.group(2) or ""
        inner = match.group(3)
        # Try to get id from the attrs
        id_match = re.search(r'id="([^"]+)"', attrs)
        if id_match:
            slug = id_match.group(1)
        else:
            slug = _slug(_strip_tags(inner))
        text = _strip_tags(inner)
        cls = "h3" if level == "3" else "h2"
        items.append(f'<li class="{cls}"><a href="#{slug}">{text}</a></li>')
    return "\n      ".join(items)


def ensure_heading_ids(html: str) -> str:
    """Guarantee every H2/H3 has an id attribute (markdown's toc ext usually adds this)."""
    def replacer(m):
        level = m.group(1)
        attrs = m.group(2) or ""
        inner = m.group(3)
        if 'id="' in attrs:
            return m.group(0)
        slug = _slug(_strip_tags(inner))
        return f'<h{level} id="{slug}"{attrs}>{inner}</h{level}>'
    return HEADING_RE.sub(replacer, html)


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).strip()


def style_tags(html: str) -> str:
    """Wrap [single-source], [contested], [blocked], etc. in styled spans."""
    def repl(m):
        tag = m.group(1).lower().strip()
        cls = "tag"
        if tag in ("contested", "blocked", "unverified", "scrape-failed", "single-source"):
            cls += " warn" if tag in ("contested", "blocked", "unverified", "scrape-failed") else ""
        return f'<span class="{cls}">{tag}</span>'
    # Only inside paragraphs — pattern is `[single-source]`, `[contested]`, etc.
    pattern = r'\[(single-source|contested|blocked|unverified|scrape-failed)\]'
    return re.sub(pattern, repl, html, flags=re.IGNORECASE)


# ──────────────────────────────────────────────────────────────────────────
# Source cards
# ──────────────────────────────────────────────────────────────────────────

def build_sources_section(sources: list[dict]) -> str:
    """Build a styled <ol class='sources-list'> from a list of source dicts.

    The li id is `fn:N` to match python-markdown's footnote anchor format
    (`<sup id="fnref:N"><a href="#fn:N">N</a></sup>`), so citation clicks
    actually jump to the right card.
    """
    if not sources:
        return ""
    items = []
    for src in sources:
        # Use the source's own index if provided (footnote number from MD),
        # else position. This keeps numbering aligned with [^N] in the body.
        i = src.get("index") or len(items) + 1
        title = src.get("title") or "(untitled)"
        url = src.get("url") or "#"
        domain = src.get("domain") or _domain_of(url)
        date = src.get("published_date") or "n.d."
        why = (src.get("why_it_matters") or "").strip()
        items.append(f'''
        <li id="fn:{i}">
          <span class="src-num">[{i}]</span>
          <span class="src-title">{_escape(title)}</span>
          <span class="src-meta">{_escape(domain)} · {_escape(date)}</span>
          {f'<span class="src-why">{_escape(why)}</span>' if why else ''}
          <a class="src-link" href="{_escape(url)}" target="_blank" rel="noopener">Open ↗</a>
        </li>'''.strip())
    return '<ol class="sources-list">\n  ' + "\n  ".join(items) + '\n</ol>'


def _domain_of(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
        return host.removeprefix("www.")
    except Exception:
        return ""


def parse_footnote_sources_from_md(md_text: str) -> list[dict]:
    """Fallback: if no sources.json, parse the trailing footnote definitions.

    Expected line shape (matches `references/output-format.md`):
        [^1]: **Title** — domain (date). Why-it-matters sentence. [Open](https://...)

    We extract title, domain (text before the first parens), the parens date,
    the why-sentence (between the date and the trailing [Open](...) link),
    and the URL itself.
    """
    sources = []
    line_re = re.compile(r"^\[\^(\d+)\]:\s*(.+)$", re.MULTILINE)

    for m in line_re.finditer(md_text):
        idx = int(m.group(1))
        rest = m.group(2).strip()

        # 1. Title is the **bold** chunk at the start, if present
        title = None
        tm = re.match(r"\*\*([^*]+)\*\*", rest)
        if tm:
            title = tm.group(1).strip()
            rest = rest[tm.end():].lstrip(" —–-")

        # 2. URL — last "[Open](URL)" or any bare URL in the line
        url = ""
        open_link = re.search(r"\[(?:Open|Link|Source)\]\((https?://[^)]+)\)", rest)
        if open_link:
            url = open_link.group(1)
            rest = rest.replace(open_link.group(0), "").strip()
        else:
            bare = re.search(r"https?://[^\s)\]]+", rest)
            if bare:
                url = bare.group(0)
                rest = rest.replace(url, "").strip()
        domain = _domain_of(url) if url else ""

        # 3. Date in parens — usually right after the domain
        date = "n.d."
        dm = re.search(r"\(([^)]+)\)", rest)
        if dm:
            date = dm.group(1).strip()
            rest = rest.replace(dm.group(0), "", 1).strip()

        # 4. Domain text in the rest, before any "."
        # The remainder looks like "domain.tld. Why-it-matters." now.
        # Strip the leading domain (if it matches) before the why.
        if domain:
            # The domain may appear at the very start of `rest`, possibly with www.
            rest = re.sub(r"^\s*(www\.)?" + re.escape(domain) + r"\s*[.\s]+", "", rest, count=1)

        # 5. What's left is the why-sentence; clean up stray punctuation
        why = re.sub(r"\s+", " ", rest).strip(" .—–-")

        sources.append({
            "index": idx,
            "title": title or (why.split(".")[0] if why else f"Source {idx}"),
            "url": url,
            "domain": domain,
            "published_date": date,
            "why_it_matters": why if title else "",
        })
    sources.sort(key=lambda s: s["index"])
    return sources


def replace_sources_section(html: str, sources_html: str) -> str:
    """Replace the rendered <h2>Sources</h2> ... block with the styled source cards.

    Looks for `<h2 id="sources">Sources</h2>` (or the markdown footnotes section
    placeholder) and replaces everything after it with sources_html.
    """
    if not sources_html:
        return html
    # python-markdown emits <div class="footnote"><hr><ol>...</ol></div>
    # and may also include our manual ## Sources heading.
    # Strategy: cut the document at the first occurrence of either:
    #   (a) <h2 ...>Sources</h2>
    #   (b) <div class="footnote">
    cut_a = re.search(r'<h2[^>]*>\s*Sources\s*</h2>', html, re.IGNORECASE)
    cut_b = re.search(r'<div class="footnote"', html, re.IGNORECASE)
    cuts = [c.start() for c in (cut_a, cut_b) if c]
    if not cuts:
        # No sources block found — append at the end
        return html + '\n<h2 id="sources">Sources</h2>\n' + sources_html
    cut = min(cuts)
    return html[:cut] + '<h2 id="sources">Sources</h2>\n' + sources_html


# ──────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="Render deep-research Markdown to HTML")
    p.add_argument("--md", required=True, help="Path to the Markdown report")
    p.add_argument("--sources", help="Path to sources.json (optional)")
    p.add_argument("--out", required=True, help="Output HTML path")
    p.add_argument("--title", help="Override the title (otherwise H1 of the MD)")
    p.add_argument("--lang", default="en", help="<html lang> attribute, default: en")
    p.add_argument("--template", help="Path to the HTML template (default: ../assets/report-template.html)")
    args = p.parse_args()

    md_path = Path(args.md)
    md_text = md_path.read_text(encoding="utf-8")

    # Find title
    title = args.title
    if not title:
        m = re.search(r"^#\s+(.+)$", md_text, re.MULTILINE)
        title = m.group(1).strip() if m else "Deep research report"

    # Load sources
    sources = []
    if args.sources and Path(args.sources).exists():
        try:
            sources_data = json.loads(Path(args.sources).read_text(encoding="utf-8"))
            if isinstance(sources_data, list):
                sources = sources_data
            elif isinstance(sources_data, dict) and "sources" in sources_data:
                sources = sources_data["sources"]
        except Exception as e:
            print(f"[warn] could not parse {args.sources}: {e}", file=sys.stderr)
    if not sources:
        sources = parse_footnote_sources_from_md(md_text)

    # Render markdown
    html_body = render_markdown(md_text)
    html_body = ensure_heading_ids(html_body)
    html_body = style_tags(html_body)
    sources_html = build_sources_section(sources)
    html_body = replace_sources_section(html_body, sources_html)

    # TOC
    toc_html = extract_toc(html_body)

    # Template
    template_path = (
        Path(args.template)
        if args.template
        else Path(__file__).parent.parent / "assets" / "report-template.html"
    )
    template = template_path.read_text(encoding="utf-8")
    out_html = (
        template
        .replace("{{TITLE}}", _escape(title))
        .replace("{{LANG}}", args.lang)
        .replace("{{TOC}}", toc_html)
        .replace("{{BODY}}", html_body)
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(out_html, encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
