import { error } from '@sveltejs/kit';
import { ApiError, api, client } from '#lib/api/client.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, depends, parent }) => {
	await parent();
	depends('app:work');
	try {
		const detail = await api(
			client.GET('/api/v1/libraries/{library_id}/works/{work_id}/detail', {
				params: { path: { library_id: params.lib, work_id: params.work } }
			})
		);
		return { detail };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422))
			error(404, m.error_not_found());
		throw e;
	}
};
