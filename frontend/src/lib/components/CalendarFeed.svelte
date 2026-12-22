<script lang="ts">
	import CalendarSync from '@lucide/svelte/icons/calendar-sync';
	import Copy from '@lucide/svelte/icons/copy';
	import Download from '@lucide/svelte/icons/download';
	import { api, client } from '#lib/api/client.ts';
	import { errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Modal from './Modal.svelte';

	/** iCal subscription: a secret link per user, shown once; can be replaced or revoked. */
	let { libraryId }: { libraryId: string } = $props();

	let open = $state(false);
	let info = $state<{ active: boolean; created_at: string | null } | null>(null);
	let url = $state('');
	let busy = $state(false);
	const path = $derived({ library_id: libraryId });

	async function show() {
		open = true;
		url = '';
		info = await api(
			client.GET('/api/v1/libraries/{library_id}/calendar-feed', { params: { path } })
		).catch(() => null);
	}

	async function create() {
		busy = true;
		try {
			url = (
				await api(client.POST('/api/v1/libraries/{library_id}/calendar-feed', { params: { path } }))
			).url;
			info = { active: true, created_at: new Date().toISOString() };
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	async function revoke() {
		busy = true;
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/calendar-feed', { params: { path } })
			);
			url = '';
			info = { active: false, created_at: null };
			toast(m.feed_revoked());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	async function copy() {
		await navigator.clipboard.writeText(url);
		toast(m.copied());
	}
</script>

<button class="btn-ghost btn-head" onclick={show} aria-label={m.feed_title()}>
	<CalendarSync size={20} aria-hidden="true" /><span class="btn-head-text">{m.feed_title()}</span>
</button>

<Modal bind:open title={m.feed_title()} description={m.feed_text()}>
	<div class="flex flex-col gap-4">
		{#if url}
			<div class="flex gap-2">
				<input
					class="input font-mono text-body-sm"
					readonly
					value={url}
					aria-label={m.feed_link()}
				/>
				<button class="btn-icon shrink-0" aria-label={m.copy()} title={m.copy()} onclick={copy}>
					<Copy size={18} />
				</button>
			</div>
			<p class="text-body-sm text-on-surface-variant">{m.feed_once()}</p>
		{:else if info?.active}
			<p class="text-body-md text-on-surface">
				{m.feed_active({ date: formatDateTime(info.created_at) })}
			</p>
		{/if}
		<div class="flex flex-wrap gap-2">
			<button class="btn-primary" disabled={busy} onclick={create}>
				{info?.active ? m.feed_new_link() : m.feed_create()}
			</button>
			{#if info?.active}
				<button class="btn-ghost text-error" disabled={busy} onclick={revoke}>
					{m.feed_revoke()}
				</button>
			{/if}
		</div>
		<a
			class="inline-flex items-center gap-2 text-label-lg text-primary-deep hover:underline"
			href="/api/v1/libraries/{libraryId}/calendar.ics"
			download="polica.ics"
		>
			<Download size={16} aria-hidden="true" />{m.feed_download()}
		</a>
	</div>
</Modal>
