"""Offline checks for the logic that protects output quality: python test_agent.py"""
from agent import Extraction, Leader, ground, identity_text, profile_matches
from crawl import Page, compact, find_emails, rank_links
from main import clean_domain

assert clean_domain("https://www.Vapi.ai/pricing") == "vapi.ai"
assert find_emails("write to Sales@acme.io. or you@example.com, logo@2x.png") == {"sales@acme.io"}

links = [{"url": u, "text": ""} for u in (
    "https://acme.io/company/about-us", "https://acme.io/about", "https://evil.com/team",
    "https://acme.io/blog/about", "https://docs.acme.io/pricing#x")]
assert rank_links(links, "acme.io", 5) == ["https://acme.io/about", "https://acme.io/company/about-us",
                                          "https://docs.acme.io/pricing"]

people = [Leader(name="Jane Doe", role="CEO", linkedin_url="https://made.up"), Leader(name="Ghost Person", role="CTO")]
kept = ground(people, "Our CEO Jane Doe started Acme.")
assert [p.name for p in kept] == ["Jane Doe"] and kept[0].linkedin_url is None

assert profile_matches("Jane Doe", "acme", "https://linkedin.com/in/jd", "Jane Doe - CEO - Acme | LinkedIn")
assert not profile_matches("Jane Doe", "acme", "https://linkedin.com/in/jd2", "Jane Doe - Teacher")
assert not profile_matches("Jane Doe", "acme", "https://linkedin.com/company/acme", "Jane Doe Acme")

two = [Page("a", "A", "Same line\nOnly on A"), Page("b", "B", "Same line\nOnly on B")]
assert compact(two).count("Same line") == 1
assert profile_matches("Jordan Dearsley", "vapi", "https://linkedin.com/in/jordandearsley", "Jordan D. - CEO @ Vapi")
assert identity_text([Page("https://a.io/customers", text="Quote Person"), Page("https://a.io/company", text="Jane")]) == "Jane"
assert Extraction(company_overview="Acme.io makes APIs. It is remote.", target_audience="devs")
try:
    Extraction(company_overview="One. Two. Three.", target_audience="devs")
    raise AssertionError("3 sentences accepted")
except ValueError:
    pass
assert identity_text([Page("https://a.io/customers/beteam", text="Customer CTO")]) == ""
assert rank_links([{"url": "https://acme.io/customers/happyteams"}], "acme.io", 5) == []
print("ok")
