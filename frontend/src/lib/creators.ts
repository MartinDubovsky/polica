import { api, client } from './api/client.ts';

/** Find a creator by name (diacritics-insensitive) or create it; returns its id. */
export async function resolveCreator(libraryId: string, name: string): Promise<string> {
	const path = { library_id: libraryId };
	const found = await api(
		client.GET('/api/v1/libraries/{library_id}/creators/lookup', {
			params: { path, query: { name } }
		})
	);
	if (found) return found.id;
	const created = await api(
		client.POST('/api/v1/libraries/{library_id}/creators', { params: { path }, body: { name } })
	);
	return created.id;
}
