/**
 * Filter trees for the library view (same JSON model as the backend's
 * `services/filters.py`): groups combined with AND / OR, any node negated.
 *
 * The library page keeps simple ("quick") filters as separate URL parameters
 * and the rest of the tree in `f`; `compose` joins them into one tree for the
 * API and saved views, `decompose` splits a saved tree back.
 */
import type { Schemas } from './api/client.ts';
import {
	AUDIENCES,
	audienceLabel,
	CONDITIONS,
	conditionLabel,
	FORMATS,
	formatLabel,
	OWNERSHIP,
	ownershipLabel
} from './i18n.ts';
import { m } from '#lib/paraglide/messages.js';

export type Condition = Schemas['Condition'];
export type Field = Condition['field'];
export type Value = string | number | null;
export type Group = { op: 'and' | 'or'; items: Node[]; negate?: boolean };
export type Node = Condition | Group;

export const isGroup = (n: Node): n is Group => 'op' in n;

export type FieldKind =
	'text' | 'enum' | 'facet' | 'location' | 'list' | 'flag' | 'range' | 'dates' | 'person';

export const FIELDS: { field: Field; kind: FieldKind; label: () => string }[] = [
	{ field: 'q', kind: 'text', label: m.filter_field_text },
	{ field: 'creator', kind: 'facet', label: m.filter_field_creator },
	{ field: 'genre', kind: 'facet', label: m.filter_field_genre },
	{ field: 'subject', kind: 'facet', label: m.filter_field_subject },
	{ field: 'series', kind: 'facet', label: m.filter_field_series },
	{ field: 'language', kind: 'facet', label: m.filter_field_language },
	{ field: 'format', kind: 'enum', label: m.filter_field_format },
	{ field: 'audience', kind: 'enum', label: m.filter_field_audience },
	{ field: 'list', kind: 'list', label: m.filter_field_list },
	{ field: 'room', kind: 'location', label: m.filter_field_room },
	{ field: 'bookcase', kind: 'location', label: m.filter_field_bookcase },
	{ field: 'shelf', kind: 'location', label: m.filter_field_shelf },
	{ field: 'unplaced', kind: 'flag', label: m.filter_unplaced },
	{ field: 'year', kind: 'range', label: m.filter_field_year },
	{ field: 'added', kind: 'dates', label: m.filter_field_added },
	{ field: 'ownership', kind: 'enum', label: m.filter_field_ownership },
	{ field: 'condition', kind: 'enum', label: m.filter_field_condition },
	{ field: 'read_status', kind: 'enum', label: m.filter_field_read_status },
	{ field: 'read_by', kind: 'person', label: m.filter_field_read_by },
	{ field: 'reading_by', kind: 'person', label: m.filter_field_reading_by },
	{ field: 'reader', kind: 'person', label: m.filter_field_reader },
	{ field: 'rating', kind: 'range', label: m.filter_field_rating },
	{ field: 'wish', kind: 'enum', label: m.filter_field_wish },
	{ field: 'has_copy', kind: 'flag', label: m.filter_field_has_copy },
	{ field: 'has_cover', kind: 'flag', label: m.filter_field_has_cover },
	{ field: 'signed', kind: 'flag', label: m.filter_field_signed },
	{ field: 'first_edition', kind: 'flag', label: m.filter_field_first_edition }
];

export const fieldKind = (f: Field): FieldKind => FIELDS.find((x) => x.field === f)?.kind ?? 'text';
export const fieldLabel = (f: Field): string => FIELDS.find((x) => x.field === f)?.label() ?? f;

/** Choices of the fields with a fixed set of values. */
export function enumOptions(f: Field): { value: string; label: string }[] {
	const opts = (values: readonly string[], label: (v: string) => string) =>
		values.map((value) => ({ value, label: label(value) }));
	switch (f) {
		case 'format':
			return opts(FORMATS, formatLabel);
		case 'audience':
			return opts(AUDIENCES, audienceLabel);
		case 'ownership':
			return opts(OWNERSHIP, ownershipLabel);
		case 'condition':
			return opts(CONDITIONS, conditionLabel);
		case 'read_status':
			return [
				{ value: 'reading', label: m.reading_status_reading() },
				{ value: 'finished', label: m.reading_status_finished() },
				{ value: 'abandoned', label: m.reading_status_abandoned() }
			];
		case 'wish':
			return [
				{ value: 'read', label: m.wish_read() },
				{ value: 'buy', label: m.wish_buy() }
			];
		default:
			return [];
	}
}

export const emptyGroup = (): Group => ({ op: 'and', items: [] });

export const newCondition = (field: Field): Condition => ({
	field,
	values: [],
	negate: false
});

/** Conditions that do something (a text condition without text does not). */
function useful(n: Node): boolean {
	if (isGroup(n)) return n.items.some(useful);
	if (n.field === 'q') return (n.values ?? []).some((v) => String(v ?? '').trim());
	const kind = fieldKind(n.field);
	if (kind === 'range' || kind === 'dates')
		return (n.values ?? []).some((v) => v !== null && v !== '');
	return true;
}

/** Drop empty conditions and groups so the tree is valid and minimal. */
export function clean(g: Group): Group {
	const items = g.items
		.filter(useful)
		.map((n) => (isGroup(n) ? clean(n) : n))
		.filter((n) => !isGroup(n) || n.items.length > 0);
	return { op: g.op, items, ...(g.negate ? { negate: true } : {}) };
}

export const countConditions = (g: Group): number =>
	g.items.reduce((n, i) => n + (isGroup(i) ? countConditions(i) : 1), 0);

// ------------------------------------------------------------ quick filters

export type Quick = {
	q: string;
	formats: string[];
	authors: string[];
	genres: string[];
	subjects: string[];
	series: string[];
	room: string;
	shelf: string;
	unplaced: boolean;
	lists: string[];
	listsAny: boolean;
	notLists: string[];
	readState: '' | 'finished' | 'reading' | 'unread';
	readPerson: string;
};

export const QUICK_PARAMS = [
	'q',
	'format',
	'author',
	'genre',
	'subject',
	'series',
	'room',
	'shelf',
	'unplaced',
	'list',
	'listop',
	'xlist',
	'rs',
	'rp',
	'f'
] as const;

type Params = Pick<URLSearchParams, 'get' | 'getAll'>;

export function readQuick(p: Params): Quick {
	return {
		q: p.get('q') ?? '',
		formats: p.getAll('format'),
		authors: p.getAll('author'),
		genres: p.getAll('genre'),
		subjects: p.getAll('subject'),
		series: p.getAll('series'),
		room: p.get('room') ?? '',
		shelf: p.get('shelf') ?? '',
		unplaced: p.get('unplaced') === '1',
		lists: p.getAll('list'),
		listsAny: p.get('listop') === 'or',
		notLists: p.getAll('xlist'),
		readState: (['finished', 'reading', 'unread'].includes(p.get('rs') ?? '')
			? p.get('rs')
			: '') as Quick['readState'],
		readPerson: p.get('rp') ?? ''
	};
}

export function readAdvanced(p: Params): Group {
	const raw = p.get('f');
	if (!raw) return emptyGroup();
	try {
		const g = JSON.parse(raw) as Group;
		return g && typeof g === 'object' && Array.isArray(g.items) ? g : emptyGroup();
	} catch {
		return emptyGroup();
	}
}

const cond = (field: Field, values: Value[] = [], negate = false): Condition => ({
	field,
	values,
	negate
});

/** Quick filters + the advanced tree → one tree (for the API and saved views). */
export function compose(quick: Quick, advanced: Group): Group {
	const items: Node[] = [];
	if (quick.q.trim()) items.push(cond('q', [quick.q.trim()]));
	if (quick.formats.length) items.push(cond('format', quick.formats));
	if (quick.authors.length) items.push(cond('creator', quick.authors));
	if (quick.genres.length) items.push(cond('genre', quick.genres));
	if (quick.subjects.length) items.push(cond('subject', quick.subjects));
	if (quick.series.length) items.push(cond('series', quick.series));
	if (quick.room) items.push(cond('room', [quick.room]));
	if (quick.shelf) items.push(cond('shelf', [quick.shelf]));
	if (quick.unplaced) items.push(cond('unplaced'));
	if (quick.lists.length) {
		if (quick.listsAny) items.push(cond('list', quick.lists));
		else for (const id of quick.lists) items.push(cond('list', [id]));
	}
	if (quick.notLists.length) items.push(cond('list', quick.notLists, true));
	if (quick.readState) {
		const who = quick.readPerson ? [quick.readPerson] : [];
		if (quick.readState === 'finished') items.push(cond('read_by', who));
		else if (quick.readState === 'reading') items.push(cond('reading_by', who));
		else items.push(cond('reader', who, true));
	}
	const adv = clean(advanced);
	if (adv.items.length) {
		if (adv.op === 'and' && !adv.negate) items.push(...adv.items);
		else items.push(adv);
	}
	return { op: 'and', items };
}

/** Split a saved tree back into URL parameters (quick filters where possible). */
export function decompose(tree: Group | null | undefined): Record<string, string[]> {
	const out: Record<string, string[]> = {};
	const rest: Node[] = [];
	const add = (k: string, v: Value[]) => (out[k] = [...(out[k] ?? []), ...v.map(String)]);
	const single = (k: string, n: Condition) =>
		!out[k] && (n.values ?? []).length === 1 ? (add(k, n.values!), true) : false;
	const g = tree ?? emptyGroup();
	if (g.op !== 'and' || g.negate) return g.items.length ? { f: [JSON.stringify(g)] } : {};
	let anyLists = false;
	for (const n of g.items) {
		if (isGroup(n)) {
			rest.push(n);
			continue;
		}
		const vals = n.values ?? [];
		const pos = !n.negate;
		let taken = false;
		if (n.field === 'q' && pos && vals.length === 1) taken = single('q', n);
		else if (n.field === 'format' && pos && vals.length && !out.format)
			taken = (add('format', vals), true);
		else if (n.field === 'creator' && pos && vals.length && !out.author)
			taken = (add('author', vals), true);
		else if (n.field === 'genre' && pos && vals.length && !out.genre)
			taken = (add('genre', vals), true);
		else if (n.field === 'subject' && pos && vals.length && !out.subject)
			taken = (add('subject', vals), true);
		else if (n.field === 'series' && pos && vals.length && !out.series)
			taken = (add('series', vals), true);
		else if (n.field === 'room' && pos) taken = single('room', n);
		else if (n.field === 'shelf' && pos) taken = single('shelf', n);
		else if (n.field === 'unplaced' && pos && !out.unplaced) taken = (add('unplaced', ['1']), true);
		else if (
			['read_by', 'reading_by', 'reader'].includes(n.field) &&
			vals.length <= 1 &&
			n.negate === (n.field === 'reader') &&
			!out.rs
		) {
			add('rs', [
				n.field === 'read_by' ? 'finished' : n.field === 'reading_by' ? 'reading' : 'unread'
			]);
			if (vals.length) add('rp', vals);
			taken = true;
		} else if (n.field === 'list' && vals.length) {
			if (n.negate && !out.xlist) taken = (add('xlist', vals), true);
			else if (pos && vals.length === 1 && !anyLists) taken = (add('list', vals), true);
			else if (pos && vals.length > 1 && !out.list) {
				add('list', vals);
				anyLists = true;
				taken = true;
			}
		}
		if (!taken) rest.push(n);
	}
	if (anyLists) out.listop = ['or'];
	if (rest.length) out.f = [JSON.stringify({ op: 'and', items: rest })];
	return out;
}

/** Stable text of a tree, to compare the current filter with a saved view. */
export function treeKey(g: Group | null | undefined): string {
	const norm = (n: Node): unknown =>
		isGroup(n)
			? { op: n.op, negate: !!n.negate, items: n.items.map(norm) }
			: {
					field: n.field,
					negate: !!n.negate,
					values: [...(n.values ?? [])].map(String).sort()
				};
	return JSON.stringify(norm(clean(g ?? emptyGroup())));
}
