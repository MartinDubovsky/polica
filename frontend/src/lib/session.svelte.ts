/**
 * The signed-in user and their preferences (theme, language).
 */
import { getLocale, locales, setLocale } from '#lib/paraglide/runtime.js';
import { api, client, setCsrfToken, type Schemas } from './api/client.ts';

export type User = Schemas['UserOut'];
export type Theme = 'system' | 'light' | 'dark';

export const session = $state<{ user: User | null }>({ user: null });

/** Start-up state: checked once per page load by the root layout. */
export const boot = { started: false, needsSetup: false };

const THEME_KEY = 'polica.theme';
const dark =
	typeof window !== 'undefined' ? window.matchMedia('(prefers-color-scheme: dark)') : null;

export function applyTheme(theme: Theme): void {
	localStorage.setItem(THEME_KEY, theme);
	const isDark = theme === 'dark' || (theme === 'system' && !!dark?.matches);
	document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
}

/** Theme before login: last used one on this device. */
export function initTheme(): void {
	const stored = localStorage.getItem(THEME_KEY);
	applyTheme(stored === 'light' || stored === 'dark' ? stored : 'system');
	dark?.addEventListener('change', () => {
		const t = localStorage.getItem(THEME_KEY);
		if (t !== 'light' && t !== 'dark') applyTheme('system');
	});
	// Paper is white: print and "Save as PDF" always use the light theme.
	let screenTheme: string | undefined;
	window.addEventListener('beforeprint', () => {
		screenTheme = document.documentElement.dataset.theme;
		document.documentElement.dataset.theme = 'light';
	});
	window.addEventListener('afterprint', () => {
		if (screenTheme) document.documentElement.dataset.theme = screenTheme;
	});
}

function isLocale(value: string): value is (typeof locales)[number] {
	return (locales as readonly string[]).includes(value);
}

/** Switch the UI language; reloads the page when it changes. */
export function applyLocale(locale: string): void {
	if (isLocale(locale) && locale !== getLocale()) void setLocale(locale);
}

export function applySession(s: Schemas['SessionOut'] | null): void {
	session.user = s?.user ?? null;
	setCsrfToken(s?.csrf_token ?? null);
	if (s) {
		applyTheme(s.user.theme as Theme);
		applyLocale(s.user.locale);
	}
}

export async function loadSession(): Promise<User | null> {
	const s = await api(client.GET('/api/v1/auth/session'));
	applySession(s ?? null);
	return session.user;
}

export async function logout(): Promise<void> {
	try {
		await api(client.POST('/api/v1/auth/logout'));
	} finally {
		applySession(null);
	}
}
