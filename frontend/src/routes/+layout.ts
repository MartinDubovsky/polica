import { redirect } from '@sveltejs/kit';
import { api, client } from '#lib/api/client.ts';
import { boot, initTheme, loadSession, session } from '#lib/session.svelte.ts';
import type { LayoutLoad } from './$types';

// A single-page app: everything renders in the browser, the backend serves index.html.
export const ssr = false;
export const prerender = false;

const PUBLIC = ['/login', '/setup', '/invite/'];

export const load: LayoutLoad = async ({ url, untrack }) => {
	// The session is read once per page load; later navigations use the cached state.
	if (!boot.started) {
		initTheme();
		boot.needsSetup = (await api(client.GET('/api/v1/setup'))).needs_setup;
		if (!boot.needsSetup) await loadSession();
		boot.started = true;
	}
	// Signed in, the outcome does not depend on the address: without this every
	// navigation (another book, another tab) would rerun this load and with it the
	// layouts below, two more round trips before the page. Signing out reruns all.
	const signedIn = !boot.needsSetup && session.user !== null;
	const pathname = signedIn ? untrack(() => url.pathname) : url.pathname;
	const isPublic = PUBLIC.some((p) => pathname.startsWith(p));
	if (boot.needsSetup) {
		if (pathname !== '/setup') redirect(307, '/setup');
		return { user: null };
	}
	const user = session.user;
	if (!user && !isPublic) {
		const next = pathname + url.search;
		redirect(307, next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`);
	}
	return { user };
};
