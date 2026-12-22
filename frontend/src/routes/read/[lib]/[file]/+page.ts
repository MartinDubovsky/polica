import { error, redirect } from '@sveltejs/kit';
import { ApiError, api, client } from '#lib/api/client.ts';
import { isAudio } from '#lib/files.ts';
import { current } from '#lib/library.svelte.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, parent }) => {
	await parent();
	const path = { library_id: params.lib };
	try {
		const [library, book] = await Promise.all([
			api(client.GET('/api/v1/libraries/{library_id}', { params: { path } })),
			api(
				client.GET('/api/v1/libraries/{library_id}/files/{file_id}/open', {
					params: { path: { ...path, file_id: params.file } }
				})
			)
		]);
		// audiobooks play in the app itself
		if (isAudio(book.file)) redirect(307, `/l/${library.id}/works/${book.work.id}`);
		current.library = library;
		return { library, book };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422))
			error(404, m.error_not_found());
		throw e;
	}
};
