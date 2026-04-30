-- Migration 002: user_prefs table (untuk modal, fee rates per user)
-- Jalankan di Supabase SQL Editor

create table if not exists user_prefs (
  user_id  text not null,
  key      text not null,
  value    text not null,
  primary key (user_id, key)
);
