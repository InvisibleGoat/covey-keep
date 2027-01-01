import { clearToken, getToken } from './session'

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

// The terms version the sign-in form and the terms screen present, recorded
// per account. 1 = the CK-26 private test notice; 2 = the notice as revised
// at CK-73.3; 3 = version 2 with CK-83b's paragraph on covers; 4 = version 3
// with CK-100's photos and email paragraphs; 5 = version 4 with CK-102's
// paragraph on the chat; 6 = version 5 with CK-104's sentences on reactions,
// how far a person has read and typing; 7 = the published Terms of Service
// and Privacy Policy (CK-112), /tos and /privacy; 8 = version 7 with the
// photo backup and the database's backups (CK-114); 9 = version 8 with the
// 6-digit sign-in code (CK-115); 10 = version 9 with a group's past messages,
// which its admin can open to every member (CK-116); 11 = version 10 with
// alerts (CK-119); 12 = version 11 with a group's description, and what
// someone invited sees before they are in (CK-119.2). Bump only when the text
// behind either page changes — a changed text is a NEW number, never a
// rewrite under the old one, an existing version is never renumbered, and
// the server then asks every account again after sign-in
// (decisions/2026-08-31-private-alpha-scope.md §3, §3.1).
export const TOS_VERSION = 12

export function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  return fetch(`${API_URL}${path}`, init)
}

export async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const token = getToken()
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(`${API_URL}${path}`, { ...init, headers })
  // A 401 means the server expired or revoked the session — drop the stored
  // token so auth state returns to signed-out instead of retry-looping.
  if (response.status === 401) clearToken()
  return response
}
