#!/usr/bin/env python3
"""CLI: python main.py postman.com supabase.com vapi.ai  ->  output.json and a browsable output.html"""
import argparse
import json
import os
import re
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

import report
import ui
from agent import enrich
from llm import config, preflight

DEFAULT_DOMAINS = ["postman.com", "supabase.com", "vapi.ai"]


def clean_domain(value: str) -> str:
    """Accept 'https://www.x.com/path' or 'x.com'."""
    value = value.strip().lower()
    host = urlparse(value if "://" in value else f"https://{value}").netloc.split(":")[0]
    host = host.removeprefix("www.")
    # Public domain names only: no localhost, bare hostnames or IP literals.
    if not re.fullmatch(r"([a-z0-9-]+\.)+[a-z][a-z0-9-]+", host):
        raise ValueError(f"not a public domain: {value!r}")
    return host


def save(path: str, results: list[dict]) -> Path:
    """Write the JSON and its HTML view. Replaced atomically, so a crash never leaves half a file."""
    data = {"model": config()["model"], "results": results}
    page = Path(path).with_suffix(".html")
    for target, content in ((Path(path), json.dumps(data, indent=2, ensure_ascii=False)), (page, report.render(data))):
        partial = target.with_name(target.name + ".tmp")
        partial.write_text(content, encoding="utf-8")
        os.replace(partial, target)
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous lead enrichment agent")
    parser.add_argument("domains", nargs="*", default=DEFAULT_DOMAINS)
    parser.add_argument("-o", "--output", default="output.json")
    parser.add_argument("--max-pages", type=int, default=6)
    parser.add_argument("--no-search", action="store_true", help="skip web search fallback")
    parser.add_argument("--open", action="store_true", help="open the HTML report when finished")
    args = parser.parse_args()
    load_dotenv()

    if Path(args.output).suffix != ".json":
        parser.error("--output must end in .json")
    try:
        domains = list(dict.fromkeys(clean_domain(d) for d in args.domains))
    except ValueError as exc:
        parser.error(str(exc))
    if problem := preflight():
        parser.error(problem)

    cfg = config()
    ui.header(cfg["model"], cfg["provider"], len(domains))
    results: list[dict] = []
    page = Path(args.output).with_suffix(".html")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for number, domain in enumerate(domains, 1):
            ui.domain_start(number, len(domains), domain)
            context = browser.new_context(
                user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
                locale="en-US", viewport={"width": 1366, "height": 900})
            context.route("**/*", lambda route: route.abort()
                          if route.request.resource_type in ("image", "media", "font") else route.continue_())
            try:
                record = enrich(context, domain, args.max_pages, not args.no_search, ui.step)
            except Exception as exc:  # one bad site must never stop the batch
                record = {"domain": domain, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            finally:
                context.close()
            results.append(record)
            ui.domain_done(record)
            page = save(args.output, results)  # after every domain, so a crash loses nothing
        browser.close()

    ui.summary(results)
    print(f"\nsaved {args.output} and {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())


if __name__ == "__main__":
    main()
