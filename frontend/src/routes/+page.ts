import { redirect } from '@sveltejs/kit';
import { api, client } from '#lib/api/client.ts';
import { LAST_LIBRARY_KEY } from '#lib/library.svelte.ts';
import type { PageLoad } from './$types';

/** Home: open the last used library, or offer to create the first one. */
export const load: PageLoad = async ({ parent }) => {
	await parent(); // the root layout decides about setup and login first
	const libraries = await api(client.GET('/api/v1/libraries'));
	if (libraries.length === 0) redirect(307, '/libraries/new');
	const last = localStorage.getItem(LAST_LIBRARY_KEY);
	const target = libraries.find((l) => l.id === last) ?? libraries[0]!;
	redirect(307, `/l/${target.id}`);
};
