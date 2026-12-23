-- Apply in the Supabase SQL editor (Phase 5 moves schema management to Alembic).
-- RLS: every row is visible and writable only by its owner. The service role bypasses RLS; the API never uses it.

create table if not exists public.broker_tokens (
  user_id          uuid not null references auth.users (id) on delete cascade,
  provider         text not null check (provider in ('upstox','angel','kite','groww')),
  token_ciphertext text not null,            -- Fernet ciphertext; plaintext never stored
  expires_at       timestamptz,
  updated_at       timestamptz not null default now(),
  primary key (user_id, provider)
);
alter table public.broker_tokens enable row level security;
alter table public.broker_tokens force row level security;
create policy broker_tokens_select on public.broker_tokens for select using (auth.uid() = user_id);
create policy broker_tokens_insert on public.broker_tokens for insert with check (auth.uid() = user_id);
create policy broker_tokens_update on public.broker_tokens for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy broker_tokens_delete on public.broker_tokens for delete using (auth.uid() = user_id);

create table if not exists public.conversations (
  id         text primary key,
  user_id    uuid not null references auth.users (id) on delete cascade,
  messages   jsonb not null default '[]',
  updated_at timestamptz not null default now()
);
alter table public.conversations enable row level security;
alter table public.conversations force row level security;
create policy conversations_owner on public.conversations for all using (auth.uid() = user_id) with check (auth.uid() = user_id);
