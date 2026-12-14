import { error } from '@sveltejs/kit';
import { ApiError, api, client } from '#lib/api/client.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, depends, parent }) => {
	await parent();
	depends('app:bookcase');
	try {
		const view = await api(
			client.GET('/api/v1/libraries/{library_id}/bookcases/{bookcase_id}/view', {
				params: { path: { library_id: params.lib, bookcase_id: params.bookcase } }
			})
		);
		return { view };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422))
			error(404, m.error_not_found());
		throw e;
	}
};
