"""Terminal output: live steps and a summary table. Plain text when piped or when NO_COLOR is set."""
import os
import sys

COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ
BOLD, DIM, RED, GREEN, YELLOW, BLUE = "1", "2", "31", "32", "33", "34"


def paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def meter(score: float, width: int = 10) -> str:
    filled = round(score * width)
    color = GREEN if score >= 0.75 else YELLOW if score >= 0.5 else RED
    return paint(color, "█" * filled) + paint(DIM, "░" * (width - filled))


def header(model: str, provider: str, count: int) -> None:
    print(f"\n{paint(BOLD, 'Lead enrichment agent')}  {paint(DIM, f'{model} via {provider}, {count} domain(s)')}")


def domain_start(number: int, total: int, domain: str) -> None:
    print(f"\n{paint(BLUE, f'[{number}/{total}]')} {paint(BOLD, domain)}", flush=True)


def step(message: str) -> None:
    print(f"      {paint(DIM, message)}", flush=True)


def domain_done(record: dict) -> None:
    status = record["status"]
    if status == "failed":
        reason = record.get("error") or "; ".join(record.get("warnings", [])[:1]) or "no pages could be read"
        print(f"      {paint(RED, 'failed')}  {reason[:160]}", flush=True)
        return
    mark = paint(GREEN, "done") if status == "ok" else paint(YELLOW, "partial")
    score = record.get("data_confidence_score", 0)
    print(f"      {mark}  confidence {meter(score)} {score:.2f}  "
          f"{paint(DIM, str(round(record.get('seconds', 0))) + 's')}", flush=True)
    for person in record.get("leadership", []):
        link = paint(BLUE, person["linkedin_url"]) if person.get("linkedin_url") else paint(DIM, "no LinkedIn found")
        print(f"      {person['name']:<22} {person['role'][:26]:<26} {link}")
    emails = record.get("contact_emails", [])
    if emails:
        print(f"      {paint(DIM, 'email')} {', '.join(emails[:3])}"
              + (paint(DIM, f"  +{len(emails) - 3} more") if len(emails) > 3 else ""), flush=True)


def summary(records: list[dict]) -> None:
    titles = "{:<22}{:<18}{:>7}{:>8}{:>9}{:>10}".format("domain", "confidence", "leaders", "emails", "tokens", "cost")
    print("\n" + paint(BOLD, titles))
    for record in records:
        usage = record.get("usage", {})
        score = record.get("data_confidence_score", 0)
        tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        cost = f"${usage.get('estimated_cost_usd', 0):.4f}"
        print(f"{record['domain'][:21]:<22}{meter(score)} {score:<7.2f}{len(record.get('leadership', [])):>7}"
              f"{len(record.get('contact_emails', [])):>8}{tokens:>9,}{cost:>10}")
