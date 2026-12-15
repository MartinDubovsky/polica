<script lang="ts">
	/**
	 * Tells the user that the server runs a newer build than this open page and
	 * offers a reload. SvelteKit compares `_app/version.json` with the loaded build
	 * when the tab gets focus or becomes visible, and on its poll interval.
	 */
	import { updated } from '$app/state';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import X from '@lucide/svelte/icons/x';
	import { api, client } from '#lib/api/client.ts';
	import * as m from '#lib/paraglide/messages.js';

	let later = $state(false);
	let version = $state('');

	$effect(() => {
		if (!updated.current) return;
		api(client.GET('/api/v1/version'))
			.then((v) => (version = v.version === 'dev' ? '' : v.version))
			.catch(() => {});
	});
</script>

{#if updated.current && !later}
	<div
		class="pointer-events-auto flex max-w-md items-center gap-3 rounded-md bg-primary-tint py-1 pr-1 pl-4 text-body-md text-on-primary-tint shadow-pop animate-enter"
		role="status"
	>
		<RefreshCw class="size-5 shrink-0" aria-hidden="true" />
		<span class="py-2">
			{version ? m.update_available_version({ version }) : m.update_available()}
		</span>
		<button
			class="shrink-0 rounded-inset bg-primary-deep px-3 py-2 text-label-lg text-on-primary-deep transition-colors duration-150 hover:bg-primary-deep/90"
			onclick={() => location.reload()}
		>
			{m.update_reload()}
		</button>
		<button
			class="shrink-0 rounded-inset p-2 transition-colors duration-150 hover:bg-on-primary-tint/10"
			aria-label={m.update_later()}
			title={m.update_later()}
			onclick={() => (later = true)}
		>
			<X class="size-4" aria-hidden="true" />
		</button>
	</div>
{/if}
