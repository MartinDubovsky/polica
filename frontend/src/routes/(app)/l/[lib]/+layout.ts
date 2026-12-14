import { error } from '@sveltejs/kit';
import { ApiError, api, client } from '#lib/api/client.ts';
import { current, LAST_LIBRARY_KEY } from '#lib/library.svelte.ts';
import { m } from '#lib/paraglide/messages.js';
import type { LayoutLoad } from './$types';

export const load: LayoutLoad = async ({ params, depends, parent }) => {
	await parent();
	depends('app:library');
	try {
		const library = await api(
			client.GET('/api/v1/libraries/{library_id}', { params: { path: { library_id: params.lib } } })
		);
		current.library = library;
		localStorage.setItem(LAST_LIBRARY_KEY, library.id);
		return { library };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422)) {
			error(404, m.error_not_found());
		}
		throw e;
	}
};
