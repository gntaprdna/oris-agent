-- Tabel portfolio untuk ORIS
-- Jalankan di Supabase SQL Editor

create table if not exists portfolio (
  id          bigserial primary key,
  user_id     text        not null default 'default',
  kode        text        not null,
  entry_price numeric     not null,
  quantity    integer     not null default 1,
  sl          numeric,
  tp1         numeric,
  tp2         numeric,
  status      text        not null default 'open',  -- open | tp_hit | sl_hit | closed
  notes       text,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- Index untuk query cepat
create index if not exists idx_portfolio_user_status on portfolio(user_id, status);
create index if not exists idx_portfolio_kode on portfolio(kode);

-- Update timestamp otomatis
create or replace function update_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

drop trigger if exists portfolio_updated_at on portfolio;

create trigger portfolio_updated_at
  before update on portfolio
  for each row execute function update_updated_at();

