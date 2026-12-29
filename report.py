"""Turn output.json into one self-contained HTML page: python report.py output.json

Everything on the page came from scraped websites, so every value is escaped and only https links are linked.
"""
import json
import sys
from html import escape
from pathlib import Path

CSS = """
:root{--bg:#eef1f7;--panel:#fff;--ink:#14203a;--muted:#58647c;--line:#d9dfeb;--accent:#2a47c9;
 --good:#0b6b4c;--good-bg:#e2f4ed;--warn:#855000;--warn-bg:#fcefd8;--bad:#a3261f;--track:#e3e8f2}
@media (prefers-color-scheme:dark){:root{--bg:#0f1421;--panel:#171e2f;--ink:#e9edf7;--muted:#9ba6be;
 --line:#2a3350;--accent:#93a8ff;--good:#5ad6a8;--good-bg:#12342b;--warn:#f2b45c;--warn-bg:#3a2a0f;
 --bad:#ff8f86;--track:#252e47}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Avenir Next","Segoe UI",system-ui,sans-serif}
main{max-width:1080px;margin:0 auto;padding:40px 20px 72px}
h1,h2{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-weight:600;line-height:1.15}
h1{font-size:2.4rem;margin:0 0 6px}
h2{font-size:1.9rem;margin:0}
h3{font-size:1rem;margin:26px 0 8px}
p{margin:0;max-width:68ch}
a{color:var(--accent);text-underline-offset:3px;overflow-wrap:anywhere}
a:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:3px;border-radius:3px}
.muted{color:var(--muted)}
.scroll{overflow-x:auto;margin:28px 0 40px;background:var(--panel);border:1px solid var(--line);border-radius:14px}
table{width:100%;border-collapse:collapse;min-width:560px;font-variant-numeric:tabular-nums}
th,td{padding:12px 18px;text-align:right;border-bottom:1px solid var(--line)}
th{font-weight:600;font-size:.88rem;color:var(--muted)}
th:first-child,td:first-child{text-align:left}
tr:last-child td{border-bottom:0}
td a{font-weight:600}
.meter{display:inline-block;width:92px;height:8px;margin-right:10px;border-radius:99px;background:var(--track);
 overflow:hidden;vertical-align:middle}
.meter i{display:block;height:100%}
.high{background:var(--good)}.mid{background:var(--warn)}.low{background:var(--bad)}
section{background:var(--panel);border:1px solid var(--line);border-radius:14px;margin-top:20px;padding:28px;
 display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:8px 40px;scroll-margin-top:16px}
section>header{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:baseline;gap:12px;
 padding-bottom:14px;border-bottom:1px solid var(--line)}
.overview{font-size:1.12rem;margin-top:14px}
dt{font-weight:600;margin-top:18px}
dd{margin:2px 0 0;max-width:62ch}
ul{list-style:none;margin:0;padding:0}
.people li{padding:12px 0;border-top:1px solid var(--line)}
.people strong{font-size:1.06rem}
.tag{display:inline-block;padding:1px 10px;border-radius:99px;font-size:.8rem;background:var(--track)}
.tag.good{background:var(--good-bg);color:var(--good)}
.tag.warn{background:var(--warn-bg);color:var(--warn)}
.score{font-size:2.6rem;font-weight:600;line-height:1.1;margin-top:14px;font-variant-numeric:tabular-nums}
.score+.meter{width:100%}
.bar{height:14px;border-radius:4px;background:var(--track);margin:3px 0 10px}
.bar.sent{background:var(--accent);min-width:4px}
.stat{display:flex;justify-content:space-between;gap:12px;font-variant-numeric:tabular-nums}
details{grid-column:1/-1;margin-top:14px}
summary{cursor:pointer;font-weight:600}
pre{overflow:auto;max-height:340px;padding:14px;border-radius:8px;background:var(--bg);font-size:.8rem}
@media (max-width:760px){section{grid-template-columns:minmax(0,1fr);padding:20px}h1{font-size:1.9rem}}
@media (max-width:560px){table{min-width:0}th,td{padding:10px 12px}th:nth-child(n+4),td:nth-child(n+4){display:none}
 .meter{width:54px;margin-right:8px}}
"""


def text(value: object) -> str:
    return escape(str(value), quote=True)


def link(url: str, label: str) -> str:
    safe = str(url).startswith("https://")
    return f'<a href="{text(url)}" rel="noreferrer" target="_blank">{text(label)}</a>' if safe else text(label)


def meter(score: float) -> str:
    level = "high" if score >= 0.75 else "mid" if score >= 0.5 else "low"
    return f'<span class="meter"><i class="{level}" style="width:{max(0.0, min(score, 1.0)) * 100:.0f}%"></i></span>'


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def headline(results: list[dict]) -> str:
    leaders = sum(len(r.get("leadership", [])) for r in results)
    emails = sum(len(r.get("contact_emails", [])) for r in results)
    return f"{plural(len(results), 'domain')} in, {plural(leaders, 'leader')} and {plural(emails, 'email')} out"


def subline(results: list[dict], model: str) -> str:
    html_chars = sum((r.get("context") or {}).get("html_chars", 0) for r in results)
    sent = sum((r.get("context") or {}).get("sent_to_llm_chars", 0) for r in results)
    if not html_chars:
        return f"Public information from company websites, summarised by {model}."
    return (f"The pages weighed {html_chars:,} characters of HTML. "
            f"{model} only had to read {sent:,} of them.")


def person_item(person: dict, names_from_search: bool) -> str:
    if names_from_search:
        tag = '<span class="tag warn">Name found by web search</span>'
    else:
        tag = '<span class="tag good">Named on the company site</span>'
    url = person.get("linkedin_url")
    if url:
        found_on = ("linked from their site" if person.get("linkedin_source") == "website"
                    else "found by web search, check before use")
        profile = f'{link(url, "LinkedIn profile")} <span class="muted">{found_on}</span>'
    else:
        profile = '<span class="muted">No LinkedIn profile found</span>'
    return f'<li><strong>{text(person["name"])}</strong>, {text(person["role"])} {tag}<br>{profile}</li>'


def context_bars(record: dict) -> str:
    context = record.get("context") or {}
    html_chars, sent = context.get("html_chars", 0), context.get("sent_to_llm_chars", 0)
    if not html_chars:
        return ""
    share = min(sent / html_chars, 1) * 100
    return (f'<h3>What the model had to read</h3>'
            f'<div class="stat"><span>Rendered HTML</span><span>{html_chars:,} characters</span></div>'
            f'<div class="bar"></div>'
            f'<div class="stat"><span>Sent after trimming</span><span>{sent:,}</span></div>'
            f'<div class="bar sent" style="width:{share:.2f}%"></div>'
            f'<p class="muted">{100 - share:.1f}% of the page weight never reached the model.</p>')


def company(record: dict) -> str:
    domain, status = record.get("domain", ""), record.get("status", "failed")
    badge = "" if status == "ok" else f'<span class="tag warn">{text(status)}</span>'
    warnings = record.get("warnings", []) + ([record["error"]] if record.get("error") else [])
    usage = record.get("usage", {})

    people = "".join(person_item(p, record.get("leadership_source") == "web_search")
                     for p in record.get("leadership", []))
    main = (f'<div><p class="overview">{text(record.get("company_overview") or "No summary was produced.")}</p>'
            f'<dl><dt>Built for</dt><dd>{text(record.get("target_audience") or "Not identified")}</dd></dl>'
            f'<h3>Leadership</h3>'
            f'<ul class="people">{people or "<li class=muted>No leaders could be verified.</li>"}</ul></div>')

    score = record.get("data_confidence_score", 0)
    emails = "".join(f'<li><a href="mailto:{text(e)}">{text(e)}</a></li>' for e in record.get("contact_emails", []))
    pages = "".join(f"<li>{link(u, u.split('://')[-1].rstrip('/'))}</li>" for u in record.get("pages_crawled", []))
    side = (f'<aside><div class="score">{score:.2f}</div>{meter(score)}<p class="muted">Data confidence</p>'
            f'<h3>Contact emails</h3><ul>{emails or "<li class=muted>None published on the site.</li>"}</ul>'
            f'{context_bars(record)}'
            f'<h3>Pages read</h3><ul>{pages or "<li class=muted>None</li>"}</ul>'
            f'<h3>Cost of this run</h3>'
            f'<div class="stat"><span>Tokens in and out</span>'
            f'<span>{usage.get("input_tokens", 0):,} and {usage.get("output_tokens", 0):,}</span></div>'
            f'<div class="stat"><span>Estimated API cost</span>'
            f'<span>${usage.get("estimated_cost_usd", 0):.4f}</span></div>'
            f'<div class="stat"><span>Time</span><span>{record.get("seconds", 0):.0f} s</span></div></aside>')

    notes = ""
    if warnings:
        items = "".join(f"<li>{text(w)}</li>" for w in warnings)
        notes = f"<details><summary>Problems handled ({len(warnings)})</summary><ul>{items}</ul></details>"
    raw = text(json.dumps(record, indent=2, ensure_ascii=False))
    return (f'<section id="{text(domain)}"><header><h2>{text(domain)}</h2>{badge}</header>{main}{side}{notes}'
            f"<details><summary>JSON for this company</summary><pre>{raw}</pre></details></section>")


def row(record: dict) -> str:
    usage, score = record.get("usage", {}), record.get("data_confidence_score", 0)
    return (f'<tr><td><a href="#{text(record.get("domain", ""))}">{text(record.get("domain", ""))}</a></td>'
            f'<td>{meter(score)}{score:.2f}</td><td>{len(record.get("leadership", []))}</td>'
            f'<td>{len(record.get("contact_emails", []))}</td>'
            f'<td>{usage.get("input_tokens", 0) + usage.get("output_tokens", 0):,}</td></tr>')


def render(data: dict) -> str:
    results = data.get("results", [])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            f"<title>Lead enrichment report</title><style>{CSS}</style></head><body><main>"
            f"<h1>{text(headline(results))}</h1>"
            f'<p class="muted">{text(subline(results, data.get("model", "The model")))}</p>'
            '<div class="scroll"><table><thead><tr><th>Company</th><th>Confidence</th><th>Leaders</th>'
            f"<th>Emails</th><th>Tokens</th></tr></thead><tbody>{''.join(map(row, results))}</tbody></table></div>"
            f"{''.join(map(company, results))}</main></body></html>")


if __name__ == "__main__":
    source = Path(sys.argv[1] if len(sys.argv) > 1 else "output.json")
    target = source.with_suffix(".html")
    target.write_text(render(json.loads(source.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"saved {target}")
