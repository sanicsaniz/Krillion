-- Constellation: accounts + leaderboards
-- Paste this whole file into Supabase: SQL Editor -> New query -> Run.
-- Safe to run more than once.

-- ---------- profiles: one per account, holds the public username ----------
create table if not exists public.profiles (
  id         uuid primary key references auth.users (id) on delete cascade,
  username   text not null check (username ~ '^[A-Za-z0-9_]{3,16}$'),
  created_at timestamptz not null default now()
);
create unique index if not exists profiles_username_lower on public.profiles (lower(username));

-- Create the profile automatically when someone signs up (username comes from sign-up metadata).
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, username)
  values (new.id, new.raw_user_meta_data ->> 'username');
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- games: one row per finished game ----------
create table if not exists public.games (
  id         bigint generated always as identity primary key,
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  mode       text not null check (mode in ('daily', 'quick', 'multi')),
  daily_key  date,
  total      int  not null check (total between 0 and 10000),
  deep_cuts  int  not null default 0 check (deep_cuts between 0 and 10),
  results    jsonb,
  created_at timestamptz not null default now(),
  check ((mode = 'daily') = (daily_key is not null))
);
-- Each account can submit each day's daily only once.
create unique index if not exists games_one_daily on public.games (user_id, daily_key) where mode = 'daily';
create index if not exists games_daily_total on public.games (daily_key, total desc) where mode = 'daily';

-- ---------- row level security ----------
alter table public.profiles enable row level security;
alter table public.games    enable row level security;

drop policy if exists "profiles are public" on public.profiles;
create policy "profiles are public" on public.profiles for select using (true);

drop policy if exists "games are public" on public.games;
create policy "games are public" on public.games for select using (true);

drop policy if exists "players add their own games" on public.games;
create policy "players add their own games" on public.games for insert to authenticated
  with check (user_id = auth.uid());
-- No update or delete policies: finished games can't be edited.

-- ---------- leaderboard views ----------
create or replace view public.leaderboard_daily with (security_invoker = true) as
  select g.daily_key, p.username, g.total, g.deep_cuts, g.created_at
  from public.games g join public.profiles p on p.id = g.user_id
  where g.mode = 'daily';

create or replace view public.leaderboard_best with (security_invoker = true) as
  select p.username, max(g.total) as best
  from public.games g join public.profiles p on p.id = g.user_id
  where g.mode in ('quick', 'daily')
  group by p.username;

create or replace view public.leaderboard_totals with (security_invoker = true) as
  select p.username, sum(g.total)::int as points, sum(g.deep_cuts)::int as deep_cuts, count(*)::int as games
  from public.games g join public.profiles p on p.id = g.user_id
  group by p.username;

grant select on public.leaderboard_daily, public.leaderboard_best, public.leaderboard_totals to anon, authenticated;

-- ---------- answer_counts: how many players picked each answer (drives live rarity) ----------
create table if not exists public.answer_counts (
  prompt_key text   not null check (char_length(prompt_key) between 1 and 120),
  answer     text   not null check (char_length(answer) between 1 and 60),
  picks      bigint not null default 0,
  primary key (prompt_key, answer)
);
alter table public.answer_counts enable row level security;
drop policy if exists "answer counts are public" on public.answer_counts;
create policy "answer counts are public" on public.answer_counts for select using (true);
-- No insert/update policies: the only way to add a pick is this function, one pick per call.
create or replace function public.record_answer(p_prompt text, p_answer text)
returns void
language sql
security definer
set search_path = public
as $$
  insert into public.answer_counts (prompt_key, answer, picks)
  values (left(p_prompt, 120), left(p_answer, 60), 1)
  on conflict (prompt_key, answer) do update set picks = answer_counts.picks + 1;
$$;
revoke all on function public.record_answer(text, text) from public;
grant execute on function public.record_answer(text, text) to anon, authenticated;

-- ---------- friends: who you follow (one-way, like a friends list you build yourself) ----------
create table if not exists public.friends (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  friend_id  uuid not null references public.profiles (id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (user_id, friend_id),
  check (user_id <> friend_id)
);
alter table public.friends enable row level security;
drop policy if exists "see your own friends" on public.friends;
create policy "see your own friends" on public.friends for select to authenticated using (user_id = auth.uid());
drop policy if exists "add your own friends" on public.friends;
create policy "add your own friends" on public.friends for insert to authenticated with check (user_id = auth.uid());
drop policy if exists "remove your own friends" on public.friends;
create policy "remove your own friends" on public.friends for delete to authenticated using (user_id = auth.uid());

-- ---------- comet: the snake-style mini game ----------
create table if not exists public.comet_scores (
  id         bigint generated always as identity primary key,
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  score      int  not null check (score between 0 and 100000),
  speed      text not null check (speed in ('slow', 'normal', 'fast')),
  wrap       boolean not null default false,
  created_at timestamptz not null default now()
);
alter table public.comet_scores enable row level security;
drop policy if exists "comet scores are public" on public.comet_scores;
create policy "comet scores are public" on public.comet_scores for select using (true);
drop policy if exists "players add their own comet scores" on public.comet_scores;
create policy "players add their own comet scores" on public.comet_scores for insert to authenticated with check (user_id = auth.uid());
create or replace view public.leaderboard_comet with (security_invoker = true) as
  select p.username, max(c.score) as best
  from public.comet_scores c join public.profiles p on p.id = c.user_id
  group by p.username;
grant select on public.leaderboard_comet to anon, authenticated;
