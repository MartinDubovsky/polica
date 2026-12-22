import { error } from '@sveltejs/kit';
import { ApiError, api, client } from '#lib/api/client.ts';
import { cachedWork, keepWork } from '#lib/browseNav.ts';
import { getPeople, knownPeople } from '#lib/people.ts';
import { m } from '#lib/paraglide/messages.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ params, depends, parent }) => {
	await parent();
	depends('app:work');
	// names of readers and borrowers are part of the first screen
	const people = knownPeople(params.lib) ?? getPeople(params.lib).catch(() => []);
	try {
		// stepping through a list: the book was fetched ahead, show it at once
		// (an edit on the page forgets it first, so a reload asks the server)
		const early = cachedWork(params.lib, params.work);
		if (early) return { detail: await early, people: await people };
		const detail = await api(
			client.GET('/api/v1/libraries/{library_id}/works/{work_id}/detail', {
				params: { path: { library_id: params.lib, work_id: params.work } }
			})
		);
		keepWork(params.lib, params.work, detail);
		return { detail, people: await people };
	} catch (e) {
		if (e instanceof ApiError && (e.status === 404 || e.status === 422))
			error(404, m.error_not_found());
		throw e;
	}
};
