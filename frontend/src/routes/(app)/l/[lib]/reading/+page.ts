import { api, client } from '#lib/api/client.ts';
import type { PageLoad } from './$types';

/** The books being read are there from the start, so nothing jumps under them. */
export const load: PageLoad = async ({ params }) => ({
	books: await api(
		client.GET('/api/v1/libraries/{library_id}/in-progress', {
			params: { path: { library_id: params.lib } }
		})
	).catch(() => [])
});
