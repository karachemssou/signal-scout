-- Signal Scout, week 1 tables. Paste into the Supabase SQL editor and run once.
-- Safe to run again: it never drops or empties anything.

create table if not exists runs (
    id               bigint generated always as identity primary key,
    started_at       timestamptz not null default now(),
    finished_at      timestamptz,
    status           text not null default 'running'
                     check (status in ('running', 'ok', 'partial', 'failed')),
    boards_total     integer not null default 0,
    boards_failed    integer not null default 0,
    companies_scanned integer not null default 0,
    jobs_found       integer not null default 0,
    jobs_matched     integer not null default 0,
    jobs_new         integer not null default 0,
    jobs_reopened    integer not null default 0,
    jobs_closed      integer not null default 0,
    errors           jsonb not null default '[]'
);

-- One row per company. The normalized domain is the identity.
create table if not exists companies (
    id              bigint generated always as identity primary key,
    domain          text not null unique check (domain = lower(domain) and domain <> ''),
    name            text not null,
    name_normalized text not null,
    aliases         text[] not null default '{}',  -- every name it is listed under
    boards          text[] not null default '{}',  -- for example {ashby:ramp}
    open_roles      integer,                       -- all open jobs, not only GTM
    departments     jsonb not null default '{}',   -- {"Sales": 12, ...}
    locations       jsonb not null default '{}',
    remote_share    numeric(4, 3),                 -- 0.250 = 25% of open jobs
    enriched_at     timestamptz,
    first_seen      timestamptz not null default now(),
    last_seen       timestamptz not null default now()
);

create index if not exists companies_name_idx on companies (name_normalized);

-- Only jobs whose title matches config/match_rules.yaml.
create table if not exists jobs (
    id          bigint generated always as identity primary key,
    company_id  bigint not null references companies (id),
    source      text not null check (source in ('greenhouse', 'lever', 'ashby')),
    board_slug  text not null,
    external_id text not null,
    title       text not null,
    categories  text[] not null,
    location    text,
    department  text,
    remote      boolean not null,
    posted_at   timestamptz,
    url         text not null,
    raw         jsonb not null,
    raw_hash    text not null,
    status      text not null default 'open' check (status in ('open', 'closed')),
    first_seen  timestamptz not null default now(),
    last_seen   timestamptz not null default now(),
    closed_at   timestamptz,
    unique (source, board_slug, external_id),
    check ((status = 'closed') = (closed_at is not null))
);

create index if not exists jobs_company_idx on jobs (company_id);
create index if not exists jobs_open_idx on jobs (company_id) where status = 'open';

-- Supabase publishes the public schema through its web API. Row level security with no
-- policy blocks that access. The daily job connects as the table owner and is not affected.
alter table runs enable row level security;
alter table companies enable row level security;
alter table jobs enable row level security;
