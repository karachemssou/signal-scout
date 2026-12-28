import pytest


@pytest.mark.parametrize(
    ("title", "category"),
    [
        ("GTM Engineer", "gtm_engineer"),
        ("Founding GTM Engineer (London)", "gtm_engineer"),
        ("Go-to-Market Engineer", "gtm_engineer"),
        ("Go To Market (GTM) Engineer", "gtm_engineer"),
        ("GTM Systems Engineer", "gtm_engineer"),
        ("Director, GTM AI Engineering", "gtm_engineer"),
        ("Head of RevOps", "revops"),
        ("Rev-Ops Analyst", "revops"),
        ("Director, Revenue Operations", "revops"),
        ("Senior Revenue Ops", "revops"),
        ("Senior Growth Engineer, Acquisitions", "growth_engineer"),
        ("Growth GTM Engineer", "growth_engineer"),
        ("Sr. Marketing Ops Manager I", "marketing_ops"),
        ("Sales & Marketing Operations Lead", "marketing_ops"),
        ("Sales Operation Manager", "sales_ops"),
        ("Head of Demand Generation", "demand_gen"),
        ("DEMAND GEN MANAGER", "demand_gen"),
    ],
)
def test_kept(matcher, title, category):
    assert category in matcher.match(title)


@pytest.mark.parametrize(
    "title",
    [
        "Software Engineer",
        "GTM Recruiter",
        "Recruiter, Revenue Operations",
        "Talent Partner, Sales Operations",
        "Account Executive (GTM Engineering)",
        "Commercial Counsel, Revenue Operations",
        "Future Sales Openings: US",  # "sales op..." is not "sales ops"
        "Post-Sales Operations Manager",
        "Growth Marketing Manager",
        "Engineering Manager, Growth",
        "Senior Engineer, Revenue Platform",
        "Sales and Operations Finance Analyst",
        "GTM Enablement Manager",
        "",
    ],
)
def test_not_kept(matcher, title):
    assert matcher.match(title) == []


def test_a_job_can_match_two_categories(matcher):
    assert matcher.match("GTM Engineer, Revenue Operations") == ["gtm_engineer", "revops"]
