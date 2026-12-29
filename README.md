# Lead Enrichment Agent

Takes company domains, crawls their public site with a headless browser, and writes structured company
intelligence to `output.json`: overview, target audience, contact emails, leadership (with LinkedIn URLs
where found), a confidence score, and per-domain token/cost usage.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Pick an LLM:

- **Local, free (default):** install [Ollama](https://ollama.com), then `ollama pull qwen3.5:9b`. No `.env` needed.
- **Hosted (Groq, OpenAI, Together, any OpenAI-compatible API):** `cp .env.example .env` and fill it in.

## Run

```bash
python main.py                                  # postman.com supabase.com vapi.ai
python main.py stripe.com linear.app -o out.json
python main.py --no-search --max-pages 4 vapi.ai
python test_agent.py                            # offline checks
```

## How it works

| File | Job |
|---|---|
| `crawl.py` | Playwright rendering, link ranking, boilerplate stripping, email harvesting. No LLM. |
| `llm.py` | One structured-output call with Pydantic validation, retry, and token/cost accounting. |
| `agent.py` | Per-domain loop: crawl, extract, navigate further, search, verify, score. |
| `main.py` | CLI, browser lifecycle, per-domain failure isolation. |

1. **Crawl:** homepage plus the best about/company/team/contact/pricing/customers links.
If no email is found, privacy/terms/security pages are read for addresses only (not sent to the model).
2. **Trim:** scripts, styles, SVGs, nav, header, footer and forms are removed; repeated lines are dropped;
   text is capped per page and per company. No raw HTML reaches the model.
3. **Extract:** the reply must match a Pydantic schema (including "exactly 2 sentences"); failures are sent
   back to the model to fix.
4. **Navigate:** if no leadership was found, the model picks up to 3 more about/team links to open.
5. **Search:** if the site names no leaders, search results are used instead (`leadership_source: web_search`).
6. **LinkedIn:** taken from site links first, then web search (DuckDuckGo via `ddgs`).

## Accuracy guards

Each of these fixed a wrong value seen on the three test domains:

- Names must appear literally in the source text.
- Website leaders count only from about/team/company pages. Vapi's customer-quote authors were otherwise
  reported as Vapi executives.
- Path matching uses whole words, so the case study `/customers/beteam` is not a "team" page.
- Only company-domain emails are kept (`git@github.com` was otherwise listed).
- Emails and LinkedIn URLs never come from the model.

## Resilience

HTTP 4xx/5xx, timeouts, bot-block pages and search failures are recorded in each result's `warnings`; 429s are
retried. A domain that fails completely is returned with `status: "failed"` and the batch continues.
`output.json` is rewritten after every domain.

## Safety

The crawler only reads pages that end up on the target domain at a public IP, and `main.py` rejects
`localhost` and IP addresses. The check runs after navigation: a redirect request is still sent, but its
content is never read. Run behind an egress proxy if you expose this to untrusted input.

## Confidence score

Computed from what was found, not asked from the model: overview 0.2, audience 0.15, emails 0.15,
leadership (2+) 0.2, LinkedIn (2+) 0.1, pages crawled (4+) 0.2.

## Limits

- Free search is rate-limited, so some `linkedin_url` values are `null` and can differ between runs.
- A `web_search` profile is matched on name + company and should be checked before outreach.
- A small local model gives short audience descriptions; a larger hosted model does better.
- No CAPTCHA or bot-protection bypass.
- Takes a few minutes for three domains on a 16 GB laptop, mostly local inference and search back-off.
