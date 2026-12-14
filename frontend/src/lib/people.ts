import { api, client, type Schemas } from './api/client.ts';

export type Person = Schemas['PersonOut'];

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
	return out.sort(
		(a, b) =>
			Number(a.kind !== 'household') - Number(b.kind !== 'household') ||
			a.name.localeCompare(b.name)
	);
}
