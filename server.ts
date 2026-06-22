/**
 * server.ts — Server-side auth client stub
 * Supabase has been removed. Authentication is handled by the FastAPI
 * backend (http://localhost:8000/api/auth/*) using SQLite + JWT tokens.
 *
 * This file is retained for compatibility but is no longer used.
 */

export const createClient = () => {
    // No-op: auth is handled via fetch() calls to the FastAPI backend.
    return null;
};