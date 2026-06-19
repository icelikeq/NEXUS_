/* actions.ts – Server‑side actions for authentication */

'use server';

import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';

// Helper to extract error message from API response
function handleErrorResponse(response: Response) {
  return response.json().then((data) => {
    const message = data.detail || data.message || 'Operation failed';
    redirect(`/?error=${encodeURIComponent(message)}`);
  });
}

/** Login action */
export async function login(formData: FormData) {
  const email = formData.get('email') as string;
  const password = formData.get('password') as string;

  const response = await fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });

  if (!response.ok) {
    await handleErrorResponse(response);
    return; // Redirect already issued
  }

  // Successful login – redirect to home (client can store tokens as needed)
  revalidatePath('/', 'layout');
  redirect('/');
}

/** Signup action */
export async function signup(formData: FormData) {
  const email = formData.get('email') as string;
  const password = formData.get('password') as string;
  // Optionally capture full name if your UI provides it
  const full_name = (formData.get('full_name') as string) ?? '';

  const response = await fetch('/api/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, full_name }),
  });

  if (!response.ok) {
    await handleErrorResponse(response);
    return;
  }

  revalidatePath('/', 'layout');
  redirect('/');
}

/** Logout action */
export async function logout() {
  // Calls the server endpoint to invalidate the session (if any server‑side state)
  const response = await fetch('/api/auth/logout', {
    method: 'POST',
    credentials: 'include', // Send cookies if JWT stored in http‑only cookies
  });

  // Even if logout fails, we still navigate to the landing page
  revalidatePath('/', 'layout');
  redirect('/');
}