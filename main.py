#!/usr/bin/env python3
"""CLI: python main.py postman.com supabase.com vapi.ai  ->  output.json"""
import argparse
import json
import re
from urllib.parse import urlparse

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from agent import enrich
from llm import config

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


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous lead enrichment agent")
    parser.add_argument("domains", nargs="*", default=DEFAULT_DOMAINS)
    parser.add_argument("-o", "--output", default="output.json")
    parser.add_argument("--max-pages", type=int, default=6)
    parser.add_argument("--no-search", action="store_true", help="skip web search fallback")
    args = parser.parse_args()
    load_dotenv()

    try:
        domains = [clean_domain(d) for d in args.domains]
    except ValueError as exc:
        parser.error(str(exc))

    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for domain in domains:
            print(f"-> {domain}", flush=True)
            context = browser.new_context(
                user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
                locale="en-US", viewport={"width": 1366, "height": 900})
            context.route("**/*", lambda route: route.abort()
                          if route.request.resource_type in ("image", "media", "font") else route.continue_())
            try:
                record = enrich(context, domain, args.max_pages, not args.no_search)
            except Exception as exc:  # one bad site must never stop the batch
                record = {"domain": domain, "status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            finally:
                context.close()
            results.append(record)
            usage = record.get("usage", {})
            print(f"   {record['status']}: {len(record.get('pages_crawled', []))} pages, "
                  f"{usage.get('input_tokens', 0)}+{usage.get('output_tokens', 0)} tokens, "
                  f"confidence {record.get('data_confidence_score', 0)}", flush=True)
            with open(args.output, "w") as fh:  # written after every domain, so a crash loses nothing
                json.dump({"model": config()["model"], "results": results}, fh, indent=2, ensure_ascii=False)
        browser.close()
    print(f"saved {args.output}")


if __name__ == "__main__":
    main()
