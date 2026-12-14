import { api, client, type Schemas } from './api/client.ts';

export type WorkList = Schemas['ListOut'];

/** All lists the user can see in a library (shared and their own), by name. */
export async function getLists(libraryId: string): Promise<WorkList[]> {
	const out: WorkList[] = [];
	let after: string | undefined;
	for (;;) {
		const page = await api(
			client.GET('/api/v1/libraries/{library_id}/lists', {
				params: { path: { library_id: libraryId }, query: { limit: 500, after } }
			})
		);
		out.push(...page.items);
		if (!page.next_after) break;
		after = page.next_after;
	}
	return out.sort((a, b) => a.name.localeCompare(b.name));
}

/** Add works to a list and/or remove them; returns the updated list. */
export function changeListWorks(
	libraryId: string,
	listId: string,
	change: { add?: string[]; remove?: string[] }
): Promise<WorkList> {
	return api(
		client.POST('/api/v1/libraries/{library_id}/lists/{list_id}/works', {
			params: { path: { library_id: libraryId, list_id: listId } },
			body: { add: change.add ?? [], remove: change.remove ?? [] }
		})
	);
}
