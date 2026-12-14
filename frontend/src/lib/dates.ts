/**
 * Calendar dates (YYYY-MM-DD) handled as local days, never as UTC instants,
 * so a date does not shift by a day in other time zones.
 */
import { getLocale } from '#lib/paraglide/runtime.js';

export type Precision = 'day' | 'month' | 'year' | 'unknown';

export function parseDay(iso: string): Date {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(y!, (m ?? 1) - 1, d ?? 1);
}

export function isoDay(d: Date): string {
	const pad = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const today = (): string => isoDay(new Date());

export function addDays(iso: string, days: number): string {
	const d = parseDay(iso);
	d.setDate(d.getDate() + days);
	return isoDay(d);
}

/** A date as precise as it is known: "2. 3. 2026", "marec 2026" or "2026". */
export function formatDay(iso: string | null | undefined, precision: string = 'day'): string {
	if (!iso || precision === 'unknown') return '';
	const d = parseDay(iso);
	const locale = getLocale();
	if (precision === 'year') return String(d.getFullYear());
	if (precision === 'month')
		return new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric' }).format(d);
	return new Intl.DateTimeFormat(locale, { dateStyle: 'medium' }).format(d);
}

export const monthLabel = (year: number, month: number): string =>
	new Intl.DateTimeFormat(getLocale(), { month: 'long', year: 'numeric' }).format(
		new Date(year, month, 1)
	);

export const monthShort = (month: number): string =>
	new Intl.DateTimeFormat(getLocale(), { month: 'short' }).format(new Date(2000, month, 1));

/** Weekday names starting on Monday. */
export const weekdays = (): string[] =>
	Array.from({ length: 7 }, (_, i) =>
		new Intl.DateTimeFormat(getLocale(), { weekday: 'short' }).format(new Date(2024, 0, 1 + i))
	);

/** Whole days from a to b (b later = positive). */
export const daysBetween = (a: string, b: string): number =>
	Math.round((parseDay(b).getTime() - parseDay(a).getTime()) / 86_400_000);
