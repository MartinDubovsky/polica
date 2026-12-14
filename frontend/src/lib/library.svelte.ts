/** The library being viewed and the user's role in it. */
import type { Schemas } from './api/client.ts';
import { atLeast } from './i18n.ts';

export type Library = Schemas['LibraryOut'];

export const LAST_LIBRARY_KEY = 'polica.library';

export const current = $state<{ library: Library | null; libraries: Library[] }>({
	library: null,
	libraries: []
});

export const canEdit = () => atLeast(current.library?.role, 'editor');
export const canManage = () => atLeast(current.library?.role, 'manager');
export const libPath = (path = '') => `/l/${current.library?.id ?? ''}${path}`;
