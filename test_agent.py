"""Offline checks for the logic that protects output quality: python test_agent.py"""
from agent import (Extraction, Leader, add_linkedin, confidence, ground, identity_text, linkedin_profile, mentions,
                   outreach_order, profile_matches)
from crawl import Page, compact, find_emails, is_public_ip, rank_links, same_site
from main import clean_domain
from report import render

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
# Repeated short role lines are data; long repeated boilerplate is not.
team = Page("t", "T", "Ankit Sobti\nCo-founder\nAbhijit Kane\nCo-founder")
assert compact([team]).count("Co-founder") == 2
footer = "A long cookie notice that every single page repeats word for word."
assert compact([Page("a", "A", footer), Page("b", "B", footer)]).count(footer) == 1
assert find_emails("support@sentry.io %20x") == {"support@sentry.io"}
assert mentions("acme-labs", "CEO of Acme Labs") and not mentions("cal", "Based in California")

site = Extraction(company_overview="One. Two.", target_audience="devs",
                  leadership=[Leader(name="A B", role="CEO"), Leader(name="C D", role="CTO")])
assert confidence(site, ["a@b.co"], 4, "website") > confidence(site, ["a@b.co"], 4, "web_search")

page = render({"model": "m", "results": [{"domain": "x.io", "status": "ok", "company_overview": "<script>alert(1)</script>",
               "leadership": [{"name": "<img src=x>", "role": "CEO", "linkedin_url": "javascript:alert(1)"}]}]})
assert "<script>" not in page and "<img" not in page and 'href="javascript' not in page
assert render({"results": [{"domain": "dead.io", "status": "failed", "error": "boom"}]}).count("boom") >= 1
assert sorted(["abuse@a.co", "jane@a.co", "info@a.co"], key=outreach_order) == ["info@a.co", "jane@a.co", "abuse@a.co"]
short = [Leader(name="Jordan D.", role="CEO")]
assert [p.name for p in ground(short, "Jordan D. - CEO. Jordan Dearsley founded Vapi.")] == ["Jordan Dearsley"]
assert ground(short, "Jordan D. - CEO at Vapi") == []
assert ground([Leader(name="Jane Doe", role="Acme (YC W21)")], "Jane Doe")[0].role == "Role not stated"
assert ground([Leader(name="Jane Doe", role="Co-founder and CTO")], "Jane Doe")[0].role == "Co-founder and CTO"
found = [Leader(name="Jordan Dearsley", role="CEO")]
add_linkedin(found, "vapi", [], False, [], [{"href": "https://www.linkedin.com/in/jordandearsley", "title": "Jordan D. @ Vapi"}])
assert found[0].linkedin_url == "https://www.linkedin.com/in/jordandearsley" and found[0].linkedin_source == "web_search"
# A real search result: Jordan's profile, with Nikhil's title glued on after it.
glued = "Jordan D. - Founder, CEO @ Vapi | LinkedInVapi - LinkedInNikhil Gupta - Vapi (YC W21) | LinkedIn"
jordan = "https://www.linkedin.com/in/jordandearsley"
assert profile_matches("Jordan Dearsley", "vapi", jordan, glued)
assert not profile_matches("Nikhil Gupta", "vapi", jordan, glued)
assert profile_matches("Nikhil Gupta", "vapi", "https://www.linkedin.com/in/nikhilro", "Nikhil Gupta - Vapi (YC W21) | LinkedIn")
print("ok")
