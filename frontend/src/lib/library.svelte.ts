/** The library being viewed and the user's role in it. */
import { api, client, type Schemas } from './api/client.ts';
import { atLeast } from './i18n.ts';

export type Library = Schemas['LibraryOut'];

export const LAST_LIBRARY_KEY = 'polica.library';

export const current = $state<{ library: Library | null; libraries: Library[] }>({
	library: null,
	libraries: []
});

/** What waits in the current library (badges in the navigation): proposals for approval,
 * files for a decision. */
export const pending = $state({ proposals: 0, files: 0 });

export async function refreshPending(): Promise<void> {
	const id = current.library?.id;
	if (!id) return;
	const params = { path: { library_id: id } };
	const [proposals, files] = await Promise.all([
		api(client.GET('/api/v1/libraries/{library_id}/proposals/count', { params })).then(
			(r) => r.pending,
			() => 0
		),
		canEdit()
			? api(client.GET('/api/v1/libraries/{library_id}/file-imports/waiting', { params })).then(
					(r) => r.waiting,
					() => 0
				)
			: 0
	]);
	pending.proposals = proposals;
	pending.files = files;
}

export const canEdit = () => atLeast(current.library?.role, 'editor');
export const canManage = () => atLeast(current.library?.role, 'manager');
export const libPath = (path = '') => `/l/${current.library?.id ?? ''}${path}`;
