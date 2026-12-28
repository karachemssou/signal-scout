-- The state after the latest finished run: totals, then the top 10 companies.
with latest as (
    select * from runs where finished_at is not null order by id desc limit 1
),
hiring as (
    select c.name, count(*) as gtm_roles
    from jobs j
    join companies c on c.id = j.company_id
    where j.status = 'open'
    group by c.id, c.name
),
top10 as (
    select row_number() over (order by gtm_roles desc, name) as place, name, gtm_roles
    from hiring
    order by place
    limit 10
)
select 1 as line, 'Companies scanned' as metric, companies_scanned::bigint as value from latest
union all select 2, 'Jobs found', jobs_found from latest
union all select 3, 'Open GTM jobs', (select coalesce(sum(gtm_roles), 0)::bigint from hiring)
union all select 4, 'Companies hiring for GTM', (select count(*) from hiring)
union all select 4 + place, 'Top ' || place || ': ' || name, gtm_roles from top10
order by line;
