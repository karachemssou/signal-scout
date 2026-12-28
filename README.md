# Signal Scout

A signal-based GTM agent. Every day it finds companies that are hiring for go-to-market
roles (GTM engineers, RevOps, demand gen and similar) and keeps one clean record per company
in Postgres. A company building its GTM team is a company with a GTM problem to solve today.

## Architecture

```
signals → enrich → dedupe → score → route → AI drafts → evals → approval
└──────── built (week 1) ┘  └───────────────── planned ────────────────┘
```

| Step | What it does | Status |
|---|---|---|
| Signals | Reads open jobs from public job-board APIs, keeps the GTM titles | Built |
| Enrich | Open roles, departments, locations and remote share, from the same data | Built, free data only |
| Dedupe | One row per company, one row per job, closes jobs that disappear | Built |
| Score, route | Decide which companies matter and who should handle them | Planned |
| AI drafts, evals | Write a first message and measure its quality | Planned |
| Approval | A person approves before anything is sent | Planned |

```
companies.csv ─→ fetch.py ─→ matching.py ─→ store.py ─→ Postgres ─→ sql/report.sql
 150 boards      3 APIs      match_rules     dedupe     companies
                 + retries   .yaml           + enrich   jobs, runs
```

## Data sources

Only the public, documented endpoints companies use to publish their own openings. No login,
no key, no page scraping, no LinkedIn.

| Source | Documentation | Pace |
|---|---|---|
| Greenhouse | [Job Board API](https://docs.greenhouse.io/job-board.html) | 1 request, then 0.5 s pause |
| Lever | [Postings API](https://github.com/lever/postings-api) | 1 request, then 1 s pause, as its robots.txt asks |
| Ashby | [Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api) | 1 request, then 0.5 s pause |

Network errors, 429 and 5xx answers are tried up to 4 times with growing waits.

### How the company list was made

1. About 310 well-known B2B SaaS, AI and fintech companies were written down by hand.
2. Each name was tried on the three APIs. 236 had a live board with open jobs.
3. Boards that never mention the company's website were read one by one. Boards of *other*
   companies with the same name were removed: `relativity` on Greenhouse is Relativity Space,
   `knock` is a mortgage lender, `lovable` is an Italian clothing chain.
4. Consumer and out-of-scope companies and very small boards were dropped, leaving 150.

It is a hand-picked list, not a market sample. To add a company, add a line to
`companies.csv`. The `domain` column is required because these APIs do not return the
company's website, and the domain is what identifies a company.

## Rules worth knowing

- **Titles.** All matching rules are in [`config/match_rules.yaml`](config/match_rules.yaml).
- **Same company.** Same normalized domain = same company, whatever the name or the board.
  Same name on two domains is logged but never merged, because it is often two companies.
- **Same job.** Identified by source, board and the board's own job id. Seen again: `last_seen`
  moves. Gone: `closed`. Back: open again.
- **Failures close nothing.** Jobs are closed only when their board was read successfully. A
  board that suddenly lists nothing is flagged and its jobs wait 7 days.
- **Remote.** Lever and Ashby say it. Greenhouse does not, so it is read from the location text.
  Hybrid is not remote. (Ashby sets `isRemote` on hybrid jobs, so `workplaceType` is used.)
- **Posted date.** Lever gives the creation date, not the publication date.

Known limits: a role advertised once per country is one job per advert, because the board gives
each its own id. The same role published on two different boards counts twice.

## Run it

Needs [uv](https://docs.astral.sh/uv/), which installs Python 3.12 by itself.

```
uv sync
uv run signal-scout run --dry-run   # real data, no database, about 6 minutes
uv run pytest                       # database tests are skipped without TEST_DATABASE_URL
uv run ruff check
```

### Set up the database (Supabase free tier)

1. Create a new project on [supabase.com](https://supabase.com), separate from any other one.
   Save the database password it shows.
2. Open **SQL Editor**, paste [`sql/001_init.sql`](sql/001_init.sql), press **Run**.
3. Press **Connect** at the top and copy the **Session pooler** string. The direct connection
   does not work here: it needs IPv6, which GitHub Actions does not have.
4. Replace `[YOUR-PASSWORD]` in the string with the password. If it has special characters,
   they must be URL-encoded, so a password of letters and digits is easier.
5. In this repository: **Settings → Secrets and variables → Actions → New repository secret**.
   Name `SUPABASE_DB_URL`, value the full string.
6. **Actions → Daily run → Run workflow** for the first run.

The tables have row level security on and no policy, so Supabase's public web API cannot read
them.

### See the result

Paste [`sql/report.sql`](sql/report.sql) into the SQL Editor: totals, then the top 10 companies.

## Schedule

[`daily.yml`](.github/workflows/daily.yml) runs at 06:00 UTC. Every run writes a row in `runs`
with its counts and errors. If more than 20% of boards fail, the workflow fails and GitHub sends
an email.

Cost: $0. GitHub Actions is free for public repositories. GitHub pauses scheduled workflows in
public repositories after 60 days without activity; one click turns them back on.

## Not built yet

Paid enrichment (company size, funding, contacts) is marked as a TODO in
[`enrich.py`](src/signal_scout/enrich.py). Scoring, routing, AI drafts and emails come next.
