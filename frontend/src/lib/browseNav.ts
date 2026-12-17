import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';

/**
 * Where a book was opened from in the library: the query of the list and the
 * book's place in it, so its page can step to the previous and next book in
 * the same order. Kept per tab (sessionStorage).
 *
 * Stepping is meant to feel instant: a window of the list's ids is kept in
 * memory, and the books around the open one are fetched ahead, so an arrow
 * shows the next book without waiting for the server.
 */
export type BrowseNav = {
	lib: string;
	query: Record<string, unknown>;
	index: number;
	total: number;
};

const KEY = 'polica.browse';

export function rememberBrowse(nav: BrowseNav) {
	window_ = null;
	ahead.clear(); // the list may have been edited since: fetch afresh
	save(nav);
}

function save(nav: BrowseNav) {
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

/** A slice of the list's ids in memory: stepping inside it needs no request. */
type Window = { key: string; offset: number; ids: string[]; total: number };
let window_: Window | null = null;
let loading: Promise<Window | null> | null = null;
const WINDOW = 60;
const keyOf = (nav: BrowseNav) => JSON.stringify([nav.lib, nav.query]);

function fromWindow(nav: BrowseNav, workId: string, persist = true): Neighbours | null {
	const w = window_;
	if (!w || w.key !== keyOf(nav)) return null;
	const pos = w.ids.indexOf(workId);
	if (pos < 0) return null;
	const index = w.offset + pos;
	// the first or last book of the window has a neighbour outside it: load more
	if ((pos === 0 && index > 0) || (pos === w.ids.length - 1 && index < w.total - 1)) return null;
	if (persist && index !== nav.index) save({ ...nav, index, total: w.total });
	return {
		prev: w.ids[pos - 1] ?? null,
		next: w.ids[pos + 1] ?? null,
		index,
		total: w.total
	};
}

function loadWindow(nav: BrowseNav): Promise<Window | null> {
	const offset = Math.max(0, nav.index - WINDOW / 2);
	const key = keyOf(nav);
	loading = api(
		client.GET('/api/v1/libraries/{library_id}/browse', {
			params: {
				path: { library_id: nav.lib },
				query: { ...nav.query, details: undefined, limit: WINDOW, offset } as never
			}
		})
	)
		.then((res) => (window_ = { key, offset, ids: res.items.map((x) => x.id), total: res.total }))
		.finally(() => (loading = null));
	return loading;
}

/**
 * The neighbours from memory, at once; null when they must be loaded first.
 * `persist` remembers the book as the place in the list (the open book does,
 * a look further ahead does not).
 */
export function neighboursNow(lib: string, workId: string, persist = true): Neighbours | null {
	const nav = read(lib);
	if (!nav) return null;
	const n = fromWindow(nav, workId, persist);
	// close to an end of the window: move it ahead of the steps
	const w = window_;
	if (n && w && !loading) {
		const pos = n.index - w.offset;
		const nearEnd =
			(pos < 10 && w.offset > 0) || (pos > w.ids.length - 10 && w.offset + w.ids.length < w.total);
		if (nearEnd) void loadWindow({ ...nav, index: n.index }).catch(() => {});
	}
	return n;
}

/** The books around `workId` in the list it was opened from, or null without one. */
export async function neighbours(lib: string, workId: string): Promise<Neighbours | null> {
	const now = neighboursNow(lib, workId);
	if (now) return now;
	const nav = read(lib);
	if (!nav) return null;
	await loadWindow(nav);
	// the list changed since and the book is not in it: no arrows rather than wrong ones
	return fromWindow(nav, workId) ?? fromWindowEdge(nav, workId);
}

/** At the very start or end of the list the window has no book beyond it. */
function fromWindowEdge(nav: BrowseNav, workId: string): Neighbours | null {
	const w = window_;
	if (!w) return null;
	const pos = w.ids.indexOf(workId);
	if (pos < 0) return null;
	const index = w.offset + pos;
	save({ ...nav, index, total: w.total });
	return { prev: w.ids[pos - 1] ?? null, next: w.ids[pos + 1] ?? null, index, total: w.total };
}

/** Move the remembered place before stepping to a neighbour. */
export function stepBrowse(lib: string, by: number) {
	const nav = read(lib);
	if (nav) save({ ...nav, index: Math.max(0, nav.index + by) });
}

// ---- book details fetched ahead

export type WorkDetail = Schemas['WorkDetail'];
type Ahead = { at: number; detail?: WorkDetail; promise: Promise<WorkDetail> };
const ahead = new Map<string, Ahead>();
/** A detail fetched ahead is shown only while fresh; the page then reloads it anyway. */
const FRESH_MS = 60_000;

/** Fetch a book's detail (and its cover) so opening it needs no request. */
export function fetchAhead(lib: string, workId: string) {
	const key = `${lib}/${workId}`;
	const known = ahead.get(key);
	if (known && Date.now() - known.at < FRESH_MS) return;
	const entry: Ahead = {
		at: Date.now(),
		promise: api(
			client.GET('/api/v1/libraries/{library_id}/works/{work_id}/detail', {
				params: { path: { library_id: lib, work_id: workId } }
			})
		)
	};
	entry.promise.then(
		(d) => {
			entry.detail = d;
			const cover = d.editions.find((e) => e.cover_id)?.cover_id;
			if (cover) new Image().src = mediaUrl(lib, cover, 'full');
		},
		() => ahead.delete(key)
	);
	ahead.set(key, entry);
	if (ahead.size > 30) ahead.delete(ahead.keys().next().value as string);
}

/** A book's detail fetched ahead (or still on its way), while fresh. */
export function cachedWork(lib: string, workId: string): WorkDetail | Promise<WorkDetail> | null {
	const entry = ahead.get(`${lib}/${workId}`);
	if (!entry || Date.now() - entry.at >= FRESH_MS) return null;
	return entry.detail ?? entry.promise;
}

/** Keep a detail just loaded, so stepping back to the book is instant too. */
export function keepWork(lib: string, workId: string, detail: WorkDetail) {
	ahead.set(`${lib}/${workId}`, { at: Date.now(), detail, promise: Promise.resolve(detail) });
	if (ahead.size > 30) ahead.delete(ahead.keys().next().value as string);
}

/** After a change to the book: the next load asks the server. */
export function forgetWork(lib: string, workId: string) {
	ahead.delete(`${lib}/${workId}`);
}

/** Leaving the book pages: other screens may change books, so start afresh next time. */
export function forgetAll() {
	ahead.clear();
	window_ = null;
}
