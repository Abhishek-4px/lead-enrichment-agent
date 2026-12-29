"""Headless-browser retrieval: render pages, strip boilerplate, harvest contacts. No LLM here."""
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urljoin, urlparse

from playwright.sync_api import BrowserContext, Error as PlaywrightError

# Path keywords worth visiting, best first. Also used as fallback guesses if the homepage links to none.
KEYWORDS = ["about", "company", "team", "leadership", "contact", "pricing", "customers"]
BLOCK_SIGNS = ("just a moment", "verify you are human", "access denied", "attention required", "captcha")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Placeholder addresses and asset names. Third-party addresses are dropped later by the company-domain filter.
JUNK_EMAIL = re.compile(r"@(example|domain|yourcompany)\.|\.(png|jpe?g|svg|webp|gif)$", re.I)

# Runs inside the rendered page. Links and emails are read BEFORE nav/footer are removed,
# because that is where contact addresses and social links usually live.
HARVEST_JS = """() => {
  const links = [...document.querySelectorAll('a[href]')].map(a => ({
    url: a.href, text: (a.innerText || a.getAttribute('aria-label') || '').trim().slice(0, 80)}));
  const raw = document.body ? document.body.innerText : '';
  const htmlChars = document.documentElement.outerHTML.length;
  document.querySelectorAll('script,style,svg,noscript,iframe,nav,header,footer,form,template,[aria-hidden="true"]')
    .forEach(e => e.remove());
  const main = document.querySelector('main') || document.body;
  // Some sites leave <main> empty, or mark the whole app aria-hidden behind a cookie modal.
  const text = main ? main.innerText : '';
  return {title: document.title, links, raw, htmlChars, text: text.length > 200 ? text : raw};
}"""


@dataclass
class Page:
    url: str
    title: str = ""
    text: str = ""
    links: list[dict] = field(default_factory=list)
    emails: set[str] = field(default_factory=set)
    html_chars: int = 0  # size of the rendered page before any trimming


def find_emails(*chunks: str) -> set[str]:
    return {e.lower().rstrip(".") for c in chunks for e in EMAIL_RE.findall(c) if not JUNK_EMAIL.search(e)}


def same_site(url: str, domain: str) -> bool:
    parsed = urlparse(url)
    if parsed.username or parsed.password:
        return False
    host = (parsed.hostname or "").lower()
    return host == domain or host.endswith("." + domain)


def path_words(url: str) -> set[str]:
    """'/company/about-us' -> {'company', 'about', 'us'}. Whole words, so '/beteam' is not 'team'."""
    return set(re.split(r"[/_.-]+", urlparse(url).path.lower())) - {""}


def is_public_ip(address: str) -> bool:
    """False for loopback, private, link-local and cloud-metadata addresses (SSRF guard)."""
    try:
        return ipaddress.ip_address(address).is_global
    except ValueError:
        return False


def rank_links(links: list[dict], domain: str, limit: int) -> list[str]:
    """One best URL per keyword (shortest path wins), in keyword priority order."""
    best: dict[str, str] = {}
    for link in links:
        url = link["url"].split("#")[0].split("?")[0].rstrip("/")
        if not url.startswith("http") or not same_site(url, domain):
            continue
        path = urlparse(url).path.lower()
        if path.count("/") > 2 or "/docs" in path or "/blog" in path:
            continue
        words = path_words(url)
        if "customers" in words:
            words = {"customers"} if path.count("/") == 1 else set()  # index page only, never case studies
        for kw in KEYWORDS:
            if kw in words and (kw not in best or len(url) < len(best[kw])):
                best[kw] = url
    ordered = [best[k] for k in KEYWORDS if k in best]
    return list(dict.fromkeys(ordered))[:limit]


def fetch(context: BrowserContext, url: str, domain: str, log: list[str], retries: int = 1) -> Page | None:
    """Render one URL. Returns None (and logs why) instead of raising."""
    for attempt in range(retries + 1):
        page = context.new_page()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=25_000)
            try:
                page.wait_for_load_state("networkidle", timeout=6_000)
            except PlaywrightError:
                pass  # analytics-heavy sites never go idle; the DOM we have is enough
            status = resp.status if resp else 0
            if status == 429 and attempt < retries:
                page.wait_for_timeout(5_000)
                continue
            if status >= 400:
                log.append(f"HTTP {status}: {url}")
                return None
            # Checked before reading anything: redirects must stay on the target site and on a public address.
            server = resp.server_addr() if resp else None
            if not same_site(page.url, domain) or (server and not is_public_ip(server["ipAddress"])):
                log.append(f"blocked off-site or private redirect: {url} -> {page.url}")
                return None
            data = page.evaluate(HARVEST_JS)
            head = (data["title"] + " " + data["raw"][:600]).lower()
            if len(data["raw"]) < 2_000 and any(s in head for s in BLOCK_SIGNS):
                log.append(f"bot blocker: {url}")
                return None
            mailtos = " ".join(unquote(l["url"][7:].split("?")[0]) for l in data["links"]
                               if l["url"].startswith("mailto:"))
            return Page(page.url, data["title"], data["text"], data["links"],
                        find_emails(data["raw"], mailtos), data["htmlChars"])
        except PlaywrightError as exc:
            if attempt == retries:
                log.append(f"{type(exc).__name__}: {url}: {str(exc).splitlines()[0][:120]}")
        finally:
            page.close()
    return None


def crawl(context: BrowserContext, domain: str, max_pages: int, log: list[str]) -> list[Page]:
    home = (fetch(context, f"https://{domain}", domain, log)
            or fetch(context, f"https://www.{domain}", domain, log, retries=0))
    if home is None:
        return []
    targets = rank_links(home.links, domain, max_pages - 1)
    if not targets:
        targets = [urljoin(home.url, f"/{k}") for k in KEYWORDS[: max_pages - 1]]
    pages = [home]
    seen = {home.url.rstrip("/")}
    for url in targets:
        page = fetch(context, url, domain, log)
        if page and page.url.rstrip("/") not in seen:  # redirects often land on an already-seen page
            seen.add(page.url.rstrip("/"))
            pages.append(page)
    return pages


def compact(pages: list[Page], per_page: int = 6_000, total: int = 22_000) -> str:
    """Token budget: drop long lines repeated from an earlier page, then cap per page and overall.

    Short lines are always kept: "Co-founder" under three different names is data, not boilerplate.
    """
    seen: set[str] = set()
    out = []
    for page in pages:
        lines = [" ".join(line.split()) for line in page.text.splitlines()]
        lines = [line for line in lines if len(line) > 1 and line not in seen]
        seen.update(line for line in lines if len(line) >= 40)
        out.append(f"## {page.title} ({page.url})\n" + "\n".join(lines)[:per_page])
    return "\n\n".join(out)[:total]
