import { api, client } from '#lib/api/client.ts';
import { current, LAST_LIBRARY_KEY } from '#lib/library.svelte.ts';
import type { LayoutLoad } from './$types';

export const load: LayoutLoad = async ({ depends, parent }) => {
	await parent();
	depends('app:libraries');
	const libraries = await api(client.GET('/api/v1/libraries'));
	current.libraries = libraries;
	// Pages outside a library (account, about) keep the last used one for navigation.
	const id = current.library?.id ?? localStorage.getItem(LAST_LIBRARY_KEY);
	current.library = libraries.find((l) => l.id === id) ?? null;
	return {};
};
