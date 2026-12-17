import { api, client } from '#lib/api/client.ts';

/**
 * Where a book was opened from in the library: the query of the list and the
 * book's place in it, so its page can step to the previous and next book in
 * the same order. Kept per tab (sessionStorage).
 */
export type BrowseNav = {
	lib: string;
	query: Record<string, unknown>;
	index: number;
	total: number;
};

const KEY = 'polica.browse';

export function rememberBrowse(nav: BrowseNav) {
	try {
		sessionStorage.setItem(KEY, JSON.stringify(nav));
	} catch {
		// private mode or full storage: no arrows, nothing else breaks
	}
}

function read(lib: string): BrowseNav | null {
	try {
		const nav = JSON.parse(sessionStorage.getItem(KEY) ?? 'null') as BrowseNav | null;
		return nav && nav.lib === lib && typeof nav.index === 'number' ? nav : null;
	} catch {
		return null;
	}
}

export type Neighbours = { prev: string | null; next: string | null; index: number; total: number };

/** The books around `workId` in the list it was opened from, or null without one. */
export async function neighbours(lib: string, workId: string): Promise<Neighbours | null> {
	const nav = read(lib);
	if (!nav) return null;
	const offset = Math.max(0, nav.index - 1);
	const res = await api(
		client.GET('/api/v1/libraries/{library_id}/browse', {
			params: {
				path: { library_id: lib },
				query: { ...nav.query, details: undefined, limit: 3, offset } as never
			}
		})
	);
	const pos = res.items.findIndex((w) => w.id === workId);
	if (pos < 0) return null; // the list changed since: no arrows rather than wrong ones
	const index = offset + pos;
	rememberBrowse({ ...nav, index, total: res.total });
	return {
		prev: res.items[pos - 1]?.id ?? null,
		next: res.items[pos + 1]?.id ?? null,
		index,
		total: res.total
	};
}

/** Move the remembered place before stepping to a neighbour. */
export function stepBrowse(lib: string, by: number) {
	const nav = read(lib);
	if (nav) rememberBrowse({ ...nav, index: Math.max(0, nav.index + by) });
}
