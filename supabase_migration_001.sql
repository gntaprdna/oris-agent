-- Migration: tambah kolom untuk history trade
-- Jalankan di Supabase SQL Editor

alter table portfolio
  add column if not exists exit_price  numeric,
  add column if not exists realized_pnl numeric,
  add column if not exists closed_at   timestamptz;
