"""Turn output.json into one self-contained HTML page: python report.py output.json

Everything on the page came from scraped websites, so every value is escaped and only https links are linked.
"""
import json
import sys
from html import escape
from pathlib import Path

CSS = """
:root{--bg:#f8f3e6;--ink:#25221b;--muted:#746d5c;--line:#e4dbc4;--warn:#8a5600;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:16px/1.65 -apple-system,BlinkMacSystemFont,"Helvetica Neue","Segoe UI",system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:80px 24px 96px}
h1,h2{margin:0;font-weight:500;line-height:1.25;letter-spacing:-.015em}
h1{font-size:1.85rem}
h2{font-size:1.35rem}
p{margin:0}
a{color:inherit;text-underline-offset:3px;text-decoration-color:#b3a785;overflow-wrap:anywhere}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible,summary:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.muted{color:var(--muted)}
.warn{color:var(--warn)}
table{width:100%;margin:44px 0 28px;border-collapse:collapse;font-variant-numeric:tabular-nums}
table+section{border-top:0}
th,td{padding:11px 0 11px 12px;border-bottom:1px solid var(--line);text-align:right}
th{font-weight:400;font-size:.875rem;color:var(--muted)}
th:first-child,td:first-child{padding-left:0;text-align:left}
section{padding:44px 0;border-top:1px solid var(--line);scroll-margin-top:16px}
header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 16px}
.overview{margin-top:14px}
dl{display:grid;grid-template-columns:90px minmax(0,1fr);gap:18px 20px;margin:28px 0}
dt{color:var(--muted)}
dd{margin:0}
ul{margin:0;padding:0;list-style:none}
.run,details{font-size:.875rem;color:var(--muted)}
.run{margin-bottom:14px;font-variant-numeric:tabular-nums}
details{margin-top:4px}
summary{cursor:pointer}
pre{overflow:auto;max-height:340px;padding:16px;border-radius:4px;background:#f0e9d7;color:var(--ink);font-size:.8rem}
@media (max-width:560px){main{padding:44px 18px 64px}h1{font-size:1.5rem}
 dl{grid-template-columns:minmax(0,1fr);gap:2px}dd{margin-bottom:16px}}
"""


def text(value: object) -> str:
    return escape(str(value), quote=True)


def link(url: str, label: str) -> str:
    safe = str(url).startswith("https://")
    return f'<a href="{text(url)}" rel="noreferrer" target="_blank">{text(label)}</a>' if safe else text(label)


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def headline(results: list[dict]) -> str:
    leaders = sum(len(r.get("leadership", [])) for r in results)
    emails = sum(len(r.get("contact_emails", [])) for r in results)
    return f"{plural(len(results), 'domain')} in, {plural(leaders, 'leader')} and {plural(emails, 'email')} out"


def person_item(person: dict) -> str:
    url = person.get("linkedin_url")
    if url:
        label = "LinkedIn" if person.get("linkedin_source") == "website" else "LinkedIn (search)"
        profile = link(url, label)
    else:
        profile = '<span class="muted">no LinkedIn found</span>'
    return f'<li>{text(person["name"])}<span class="muted">, {text(person["role"])}.</span> {profile}</li>'


def run_line(record: dict) -> str:
    context, usage = record.get("context") or {}, record.get("usage", {})
    parts = []
    if context.get("html_chars"):
        parts.append(f"{context['html_chars']:,} characters of HTML trimmed to {context.get('sent_to_llm_chars', 0):,}.")
    parts.append(f"{usage.get('input_tokens', 0):,} + {usage.get('output_tokens', 0):,} tokens, "
                 f"${usage.get('estimated_cost_usd', 0):.4f}, {record.get('seconds', 0):.0f} s.")
    return f'<p class="run">{" ".join(parts)}</p>'


def folded(title: str, body: str) -> str:
    return f"<details><summary>{title}</summary>{body}</details>"


def company(record: dict) -> str:
    domain, status = record.get("domain", ""), record.get("status", "failed")
    score = record.get("data_confidence_score", 0)
    state = f'{score:.2f} confidence' if status == "ok" else f'<span class="warn">{text(status)}</span>, {score:.2f}'

    people = "".join(map(person_item, record.get("leadership", [])))
    leaders = f"<ul>{people}</ul>" if people else '<span class="muted">None could be verified.</span>'
    if people and record.get("leadership_source") == "web_search":
        leaders += "<p class=warn>Names are from a web search, not the company's site. Check before use.</p>"
    emails = "".join(f'<li><a href="mailto:{text(e)}">{text(e)}</a></li>' for e in record.get("contact_emails", []))
    emails = f"<ul>{emails}</ul>" if emails else '<span class="muted">None published on the site.</span>'

    pages = record.get("pages_crawled", [])
    warnings = record.get("warnings", []) + ([record["error"]] if record.get("error") else [])
    extras = ""
    if pages:
        items = "".join(f"<li>{link(u, u.split('://')[-1].rstrip('/'))}</li>" for u in pages)
        extras += folded(f"Pages read ({len(pages)})", f"<ul>{items}</ul>")
    if warnings:
        items = "".join(f"<li>{text(w)}</li>" for w in warnings)
        extras += folded(f"Problems handled ({len(warnings)})", f"<ul>{items}</ul>")
    raw = text(json.dumps(record, indent=2, ensure_ascii=False))
    extras += folded("JSON for this company", f"<pre>{raw}</pre>")

    return (f'<section id="{text(domain)}">'
            f'<header><h2>{text(domain)}</h2><span class="muted">{state}</span></header>'
            f'<p class="overview">{text(record.get("company_overview") or "No summary was produced.")}</p>'
            f'<dl><dt>Built for</dt><dd>{text(record.get("target_audience") or "Not identified")}</dd>'
            f"<dt>Leaders</dt><dd>{leaders}</dd><dt>Emails</dt><dd>{emails}</dd></dl>"
            f"{run_line(record)}{extras}</section>")


def row(record: dict) -> str:
    domain = text(record.get("domain", ""))
    return (f'<tr><td><a href="#{domain}">{domain}</a></td>'
            f'<td>{record.get("data_confidence_score", 0):.2f}</td><td>{len(record.get("leadership", []))}</td>'
            f'<td>{len(record.get("contact_emails", []))}</td></tr>')


def render(data: dict) -> str:
    results = data.get("results", [])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            f"<title>Lead enrichment report</title><style>{CSS}</style></head><body><main>"
            f"<h1>{text(headline(results))}</h1>"
            f'<p class="muted">Public company pages, summarised by {text(data.get("model", "a language model"))}.</p>'
            "<table><thead><tr><th>Company</th><th>Confidence</th><th>Leaders</th><th>Emails</th></tr></thead>"
            f"<tbody>{''.join(map(row, results))}</tbody></table>"
            f"{''.join(map(company, results))}</main></body></html>")


if __name__ == "__main__":
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "output.json")
    target = source.with_suffix(".html")
    target.write_text(render(json.loads(source.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"saved {target}")
