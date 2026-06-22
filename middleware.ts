/**
 * middleware.ts — Next.js Middleware stub
 * Supabase has been removed. Authentication is handled by the FastAPI
 * backend (http://localhost:8000/api/auth/*) using SQLite + JWT tokens.
 * This middleware simply forwards all requests without modification.
 */

import { type NextRequest, NextResponse } from "next/server";

export async function middleware(request: NextRequest) {
    // No Supabase integration. Simply forward the request.
    return NextResponse.next();
}

export const config = {
    matcher: [
        /*
         * Match all request paths except for:
         * - _next/static (static files)
         * - _next/image (image optimization)
         * - favicon.ico
         */
        '/((?!_next/static|_next/image|favicon.ico).*)',
    ],
};