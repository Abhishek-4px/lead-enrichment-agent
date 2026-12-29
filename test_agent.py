"""Offline checks for the logic that protects output quality: python test_agent.py"""
from agent import Extraction, Leader, ground, identity_text, linkedin_profile, profile_matches
from crawl import Page, compact, find_emails, is_public_ip, rank_links, same_site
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
assert Extraction(company_overview="Acme.io makes APIs. It is remote.", target_audience="Developers building APIs")
trimmed = Extraction(company_overview="One. Two. Three.", target_audience="devs").company_overview
assert trimmed == "One. Two."
assert not same_site("https://acme.io:x@evil.com/about", "acme.io") and same_site("https://www.acme.io/a", "acme.io")
assert not is_public_ip("127.0.0.1") and not is_public_ip("169.254.169.254") and is_public_ip("8.8.8.8")
assert linkedin_profile("https://evil.com/linkedin.com/in/jane-doe") is None
assert linkedin_profile("https://in.linkedin.com/in/jane?x=1") == "https://in.linkedin.com/in/jane"
for bad in ("localhost", "127.0.0.1", "http://[::1]/"):
    try:
        clean_domain(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok")
