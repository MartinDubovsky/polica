/** The library being viewed and the user's role in it. */
import { api, client, type Schemas } from './api/client.ts';
import { atLeast } from './i18n.ts';

export type Library = Schemas['LibraryOut'];

export const LAST_LIBRARY_KEY = 'polica.library';

export const current = $state<{ library: Library | null; libraries: Library[] }>({
	library: null,
	libraries: []
});

/** Proposals waiting for approval in the current library (badge in the navigation). */
export const pending = $state({ proposals: 0 });

export async function refreshPending(): Promise<void> {
	const id = current.library?.id;
	if (!id) return;
	try {
		const r = await api(
			client.GET('/api/v1/libraries/{library_id}/proposals/count', {
				params: { path: { library_id: id } }
			})
		);
		pending.proposals = r.pending;
	} catch {
		pending.proposals = 0;
	}
}

export const canEdit = () => atLeast(current.library?.role, 'editor');
export const canManage = () => atLeast(current.library?.role, 'manager');
export const libPath = (path = '') => `/l/${current.library?.id ?? ''}${path}`;
