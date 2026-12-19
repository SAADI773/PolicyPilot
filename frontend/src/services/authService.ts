import { AuthSession, AuthUser, UserRole } from '../types/compliance';
import { getBackendEndpoints } from './backendConfig';

export const MIN_PASSWORD_LENGTH = 8;
const SESSION_STORAGE_KEY = 'policypilot_auth_session';

export type AuthErrorCode =
  | 'INVALID_CREDENTIALS'
  | 'DUPLICATE_EMAIL'
  | 'VALIDATION_ERROR'
  | 'NETWORK_ERROR'
  | 'UNAUTHORIZED';

export class AuthError extends Error {
  code: AuthErrorCode;
  field?: 'email' | 'password';

  constructor(code: AuthErrorCode, message: string, field?: 'email' | 'password') {
    super(message);
    this.name = 'AuthError';
    this.code = code;
    this.field = field;
  }
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterPayload {
  email: string;
  password: string;
  fullName?: string;
  organization?: string;
}

interface BackendUserResponse {
  id: string;
  email: string;
  role: string;
  full_name?: string | null;
  organization?: string | null;
  plan?: string | null;
}

interface BackendTokenResponse {
  access_token: string;
  token_type: string;
  user: BackendUserResponse;
}

type SessionListener = (session: AuthSession | null) => void;

let currentSession: AuthSession | null = null;
const sessionListeners = new Set<SessionListener>();

function normalizeEmail(email: string): string {
  return email.trim().toLowerCase();
}

function deriveNameFromEmail(email: string): string {
  return email
    .split('@')[0]
    .replace(/[._-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function mapBackendUser(user: BackendUserResponse): AuthUser {
  const role: UserRole =
    user.role?.toLowerCase() === 'admin' ? 'admin' : 'reviewer';
  return {
    id: user.id,
    email: user.email,
    fullName: user.full_name?.trim() || deriveNameFromEmail(user.email),
    organization: user.organization?.trim() || 'PolicyPilot Workspace',
    role,
    plan: user.plan?.trim() || 'Team Pro',
  };
}

function parseJwtExpiry(token: string): string {
  try {
    const parts = token.split('.');
    if (parts.length === 3) {
      const payloadJson = atob(parts[1].replace(/-/g, '+').replace(/_/g, '/'));
      const payload = JSON.parse(payloadJson) as { exp?: number };
      if (typeof payload.exp === 'number' && payload.exp > 0) {
        return new Date(payload.exp * 1000).toISOString();
      }
    }
  } catch {
    // fallback below
  }
  return new Date(Date.now() + 1000 * 60 * 60).toISOString();
}

function persistSession(next: AuthSession | null): void {
  try {
    if (next) {
      sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(next));
    } else {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

function loadPersistedSession(): AuthSession | null {
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AuthSession;
    if (!parsed?.accessToken || !parsed?.user?.id || !parsed?.expiresAt) {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    if (new Date(parsed.expiresAt).getTime() <= Date.now()) {
      sessionStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function notifySessionListeners(): void {
  sessionListeners.forEach((listener) => listener(currentSession));
}

function setSession(next: AuthSession | null): void {
  currentSession = next;
  persistSession(next);
  notifySessionListeners();
}

// Initialize from sessionStorage so refresh within the same tab keeps the user logged in.
currentSession = loadPersistedSession();

export function validateEmailFormat(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) return 'Email address is required.';
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
    return 'Please enter a valid email address.';
  }
  return null;
}

export function validateLoginInput(credentials: LoginCredentials): {
  email?: string;
  password?: string;
} {
  const errors: { email?: string; password?: string } = {};
  const emailErr = validateEmailFormat(credentials.email);
  if (emailErr) errors.email = emailErr;
  if (!credentials.password) {
    errors.password = 'Password is required.';
  }
  return errors;
}

export function validateRegistrationInput(payload: RegisterPayload): {
  email?: string;
  password?: string;
} {
  const errors: { email?: string; password?: string } = {};
  const emailErr = validateEmailFormat(payload.email);
  if (emailErr) errors.email = emailErr;
  if (!payload.password) {
    errors.password = 'Password is required.';
  } else if (payload.password.length < MIN_PASSWORD_LENGTH) {
    errors.password = `Password must be at least ${MIN_PASSWORD_LENGTH} characters long.`;
  }
  return errors;
}

export function getCurrentSession(): AuthSession | null {
  if (!currentSession) return null;
  if (new Date(currentSession.expiresAt).getTime() <= Date.now()) {
    setSession(null);
    return null;
  }
  return currentSession;
}

export function getAuthToken(): string | null {
  return getCurrentSession()?.accessToken ?? null;
}

export function getAuthHeaders(): Record<string, string> {
  const session = getCurrentSession();
  if (!session) return {};
  return {
    Authorization: `Bearer ${session.accessToken}`,
  };
}

export function subscribeSession(listener: SessionListener): () => void {
  sessionListeners.add(listener);
  return () => {
    sessionListeners.delete(listener);
  };
}

export function clearSession(): void {
  setSession(null);
}

export function updateSessionProfile(
  updates: Partial<Pick<AuthUser, 'fullName' | 'organization' | 'plan' | 'role'>>
): AuthSession | null {
  const session = getCurrentSession();
  if (!session) return null;
  const nextUser: AuthUser = {
    ...session.user,
    ...(updates.fullName !== undefined
      ? { fullName: updates.fullName.trim() || session.user.fullName }
      : {}),
    ...(updates.organization !== undefined
      ? { organization: updates.organization.trim() || session.user.organization }
      : {}),
    ...(updates.plan !== undefined ? { plan: updates.plan.trim() || session.user.plan } : {}),
    ...(updates.role !== undefined ? { role: updates.role } : {}),
  };
  const nextSession: AuthSession = { ...session, user: nextUser };
  setSession(nextSession);
  return nextSession;
}

async function extractErrorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string | Array<{ msg?: string }> };
    if (typeof data?.detail === 'string' && data.detail.trim()) return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  } catch {
    // ignore JSON error
  }
  return fallback;
}

export async function login(credentials: LoginCredentials): Promise<AuthSession> {
  const fieldErrors = validateLoginInput(credentials);
  if (fieldErrors.email || fieldErrors.password) {
    throw new AuthError(
      'VALIDATION_ERROR',
      fieldErrors.email ?? fieldErrors.password ?? 'Please check your login details.',
      fieldErrors.email ? 'email' : 'password'
    );
  }

  const { authLogin } = getBackendEndpoints();
  let res: Response;
  try {
    res = await fetch(authLogin, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: normalizeEmail(credentials.email),
        password: credentials.password,
      }),
    });
  } catch {
    throw new AuthError(
      'NETWORK_ERROR',
      'Unable to reach the backend server. Please make sure FastAPI is running.'
    );
  }

  if (res.status === 401) {
    const msg = await extractErrorDetail(res, 'Invalid email or password.');
    throw new AuthError('INVALID_CREDENTIALS', msg);
  }
  if (!res.ok) {
    const msg = await extractErrorDetail(res, `Sign in failed (HTTP ${res.status}).`);
    throw new AuthError('NETWORK_ERROR', msg);
  }

  const data = (await res.json()) as BackendTokenResponse;
  const session: AuthSession = {
    user: mapBackendUser(data.user),
    accessToken: data.access_token,
    tokenType: 'Bearer',
    expiresAt: parseJwtExpiry(data.access_token),
  };
  setSession(session);
  return session;
}

export async function register(payload: RegisterPayload): Promise<AuthSession> {
  const fieldErrors = validateRegistrationInput(payload);
  if (fieldErrors.email || fieldErrors.password) {
    throw new AuthError(
      'VALIDATION_ERROR',
      fieldErrors.email ?? fieldErrors.password ?? 'Please check your registration details.',
      fieldErrors.email ? 'email' : 'password'
    );
  }

  const emailKey = normalizeEmail(payload.email);
  const { authRegister } = getBackendEndpoints();
  let res: Response;
  try {
    res = await fetch(authRegister, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: emailKey,
        password: payload.password,
        full_name: payload.fullName?.trim() || undefined,
        organization: payload.organization?.trim() || undefined,
      }),
    });
  } catch {
    throw new AuthError(
      'NETWORK_ERROR',
      'Unable to reach the backend server. Please make sure FastAPI is running.'
    );
  }

  if (res.status === 409) {
    const msg = await extractErrorDetail(
      res,
      'An account with this email already exists. Please sign in instead.'
    );
    throw new AuthError('DUPLICATE_EMAIL', msg, 'email');
  }
  if (res.status === 422) {
    const msg = await extractErrorDetail(res, 'Please check your registration details.');
    throw new AuthError('VALIDATION_ERROR', msg);
  }
  if (!res.ok) {
    const msg = await extractErrorDetail(res, `Registration failed (HTTP ${res.status}).`);
    throw new AuthError('NETWORK_ERROR', msg);
  }

  // FastAPI /auth/register returns UserResponse; immediately log in to obtain a real JWT.
  return login({ email: emailKey, password: payload.password });
}

export async function restoreSession(): Promise<AuthSession | null> {
  const existing = getCurrentSession();
  if (!existing) return null;

  const { authMe } = getBackendEndpoints();
  try {
    const res = await fetch(authMe, {
      method: 'GET',
      headers: { Authorization: `Bearer ${existing.accessToken}` },
    });
    if (res.status === 401) {
      setSession(null);
      return null;
    }
    if (!res.ok) {
      return existing;
    }
    const user = mapBackendUser((await res.json()) as BackendUserResponse);
    const refreshed: AuthSession = { ...existing, user };
    setSession(refreshed);
    return refreshed;
  } catch {
    // Keep existing token in memory if backend is temporarily unreachable.
    return existing;
  }
}

export async function logout(): Promise<void> {
  // FastAPI uses stateless JWT Bearer tokens; clear local session state immediately.
  setSession(null);
}
