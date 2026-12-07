-- ============================================================
--  Esquema de la tabla en Supabase (PostgreSQL)
--  Ejecútalo en el SQL Editor de Supabase una sola vez.
-- ============================================================

create table if not exists public.candidatos_guardias (
    id          bigint generated always as identity primary key,
    empresa     text,
    nombre      text,
    telefono    text,
    sueldo      text,
    turno       text,
    ubicacion   text,
    requisitos  jsonb default '[]'::jsonb,
    descripcion text,
    es_oferta_empleo boolean default false,
    url_imagen  text unique,           -- evita duplicados por imagen
    creado_en   timestamptz default now()
);

-- Índice para búsquedas rápidas por teléfono.
create index if not exists idx_candidatos_telefono
    on public.candidatos_guardias (telefono);
