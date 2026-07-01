-- 00_extensions.sql
-- Phase 1 — Database Foundation
-- Enable required Postgres extensions before any schema is created.
--
-- pgcrypto : provides gen_random_uuid() for primary keys.
-- vector   : pgvector, used later by the RAG/narrative layer (Phase 8) for
--            embedding storage. Enabled now so the extension exists before any
--            table that might reference it; it is inert until Phase 8.
--
-- Guardrail note: enabling pgvector here does NOT authorize the LLM layer to
-- touch deterministic calculations. See ARCHITECTURE_GUARDRAILS.md §2.10–2.11.

create extension if not exists pgcrypto;
create extension if not exists vector;
