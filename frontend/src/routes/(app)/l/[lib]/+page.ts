import { api, client } from '#lib/api/client.ts';
import { getLists } from '#lib/lists.ts';
import { getLocations } from '#lib/locations.ts';
import { getPeople } from '#lib/people.ts';
import type { PageLoad } from './$types';

/**
 * The choices of the filter bar, loaded before the page shows, so that the
 * bar does not grow and shift while the books load. Filter changes keep the
 * path and do not run this again.
 */
export const load: PageLoad = async ({ params }) => {
	const [locations, lists, people, views] = await Promise.all([
		getLocations(params.lib).catch(() => null),
		getLists(params.lib).catch(() => []),
		getPeople(params.lib).catch(() => []),
		api(
			client.GET('/api/v1/libraries/{library_id}/views', {
				params: { path: { library_id: params.lib }, query: { limit: 500 } }
			})
		)
			.then((r) => r.items)
			.catch(() => [])
	]);
	return { locations, lists, people, views };
};
