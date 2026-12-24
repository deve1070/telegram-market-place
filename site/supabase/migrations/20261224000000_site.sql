-- The advert website's own data. Shops, products and orders stay in the bot's database; nothing here refers to them
-- except a testimonial's optional shop slug.
--
-- Access: the website's server uses the service role key, which bypasses row-level security. Browsers use the anon
-- key: they may read published testimonials and posts only. Signed-in admins (Supabase Auth users whose email is in
-- public.admins) may read and change everything.

create table public.admins (
  email text primary key check (email = lower(email))
);

create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.admins where email = lower(coalesce(auth.jwt() ->> 'email', '')));
$$;

-- "Help me set up my shop" requests. ip_hash: sha256 of the visitor's IP and a server secret, only to limit how many
-- requests one visitor can send in an hour; the IP itself is never stored.
create table public.leads (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  name text not null check (char_length(name) between 1 and 80),
  contact text not null check (char_length(contact) between 3 and 80),
  sells text not null default '' check (char_length(sells) <= 200),
  city text not null default '' check (char_length(city) <= 60),
  lang text not null default 'en' check (lang in ('en', 'am')),
  source text not null default '' check (char_length(source) <= 40),
  ip_hash text not null,
  notified boolean not null default false,
  contacted_at timestamptz
);
create index leads_ip_recent on public.leads (ip_hash, created_at desc);

create table public.testimonials (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  quote_en text not null default '',
  quote_am text not null default '',
  person text not null check (char_length(person) between 1 and 80),
  shop_name text not null default '',
  shop_slug text not null default '',
  photo_path text, -- in the "public" storage bucket
  published boolean not null default false,
  sort int not null default 0
);

create table public.posts (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  lang text not null check (lang in ('en', 'am')),
  slug text not null check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and char_length(slug) <= 80),
  title text not null check (char_length(title) between 1 and 160),
  summary text not null default '' check (char_length(summary) <= 300),
  body_md text not null default '',
  cover_path text,
  published_at timestamptz, -- null: draft
  unique (lang, slug)
);

-- Page visits and button clicks, counted per day; no visitor is identified.
create table public.events (
  day date not null,
  path text not null check (char_length(path) <= 200),
  source text not null default '' check (char_length(source) <= 40),
  kind text not null check (char_length(kind) <= 40), -- "view" or a button's data-track name
  count bigint not null default 0,
  primary key (day, path, source, kind)
);

create or replace function public.bump_event(p_path text, p_source text, p_kind text) returns void
language sql security definer set search_path = public as $$
  insert into public.events (day, path, source, kind, count)
  values ((now() at time zone 'Africa/Addis_Ababa')::date, left(p_path, 200), left(p_source, 40), left(p_kind, 40), 1)
  on conflict (day, path, source, kind) do update set count = public.events.count + 1;
$$;
revoke execute on function public.bump_event(text, text, text) from public, anon, authenticated;

alter table public.admins enable row level security;
alter table public.leads enable row level security;
alter table public.testimonials enable row level security;
alter table public.posts enable row level security;
alter table public.events enable row level security;

create policy "admins read admins" on public.admins for select to authenticated using (public.is_admin());
create policy "admins manage leads" on public.leads for all to authenticated using (public.is_admin()) with check (public.is_admin());
create policy "anyone reads published testimonials" on public.testimonials for select to anon, authenticated using (published);
create policy "admins manage testimonials" on public.testimonials for all to authenticated using (public.is_admin()) with check (public.is_admin());
create policy "anyone reads published posts" on public.posts for select to anon, authenticated using (published_at is not null and published_at <= now());
create policy "admins manage posts" on public.posts for all to authenticated using (public.is_admin()) with check (public.is_admin());
create policy "admins read events" on public.events for select to authenticated using (public.is_admin());

-- pictures for testimonials and posts: anyone may view, only admins may upload or delete
insert into storage.buckets (id, name, public) values ('public', 'public', true) on conflict (id) do nothing;
create policy "admins upload pictures" on storage.objects for insert to authenticated
  with check (bucket_id = 'public' and public.is_admin());
create policy "admins change pictures" on storage.objects for update to authenticated
  using (bucket_id = 'public' and public.is_admin());
create policy "admins delete pictures" on storage.objects for delete to authenticated
  using (bucket_id = 'public' and public.is_admin());
