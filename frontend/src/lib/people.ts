import { api, client, type Schemas } from './api/client.ts';

export type Person = Schemas['PersonOut'];

let known: { libraryId: string; people: Person[] } | null = null;
/** The people loaded last, so that names show at once; null when not loaded yet. */
export const knownPeople = (libraryId: string): Person[] | null =>
	known?.libraryId === libraryId ? known.people : null;

/** All people of a library (household first, then contacts), by name. */
export async function getPeople(libraryId: string): Promise<Person[]> {
	const out: Person[] = [];
	let after: string | undefined;
	for (;;) {
		const page = await api(
			client.GET('/api/v1/libraries/{library_id}/people', {
				params: { path: { library_id: libraryId }, query: { limit: 500, after } }
			})
		);
		out.push(...page.items);
		if (!page.next_after) break;
		after = page.next_after;
	}
	out.sort(
		(a, b) =>
			Number(a.kind !== 'household') - Number(b.kind !== 'household') ||
			a.name.localeCompare(b.name)
	);
	known = { libraryId, people: out };
	return out;
}
