<script lang="ts">
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { actionLabel, entityLabel, errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const entity = $derived(page.url.searchParams.get('entity'));

	type Entry = Schemas['HistoryOut'];
	let entries = $state<Entry[] | null>(null);
	let members = $state<Record<string, string>>({});
	let more = $state(true);
	let error = $state('');
	const LIMIT = 200;

	async function load(before?: string) {
		try {
			const rows = await api(
				client.GET('/api/v1/libraries/{library_id}/history', {
					params: {
						path: { library_id: lib.id },
						query: { limit: LIMIT, before, entity_id: entity ?? undefined }
					}
				})
			);
			entries = before ? [...(entries ?? []), ...rows] : rows;
			more = rows.length === LIMIT;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		void entity;
		entries = null;
		untrack(() => load());
		api(
			client.GET('/api/v1/libraries/{library_id}/members', {
				params: { path: { library_id: lib.id } }
			})
		)
			.then((ms) => (members = Object.fromEntries(ms.map((x) => [x.user_id, x.display_name]))))
			.catch(() => {});
	});

	// one operation = one group (e.g. adding a book creates work, edition and copy)
	const groups = $derived.by(() => {
		const out: { id: string; entries: Entry[] }[] = [];
		for (const e of entries ?? []) {
			const last = out[out.length - 1];
			if (last && last.id === e.group_id) last.entries.push(e);
			else out.push({ id: e.group_id, entries: [e] });
		}
		return out;
	});

	const label = (e: Entry) => {
		const snap = (e.after ?? e.before ?? {}) as Record<string, unknown>;
		const name = snap.title ?? snap.name ?? snap.isbn13;
		return typeof name === 'string' ? name : '';
	};

	const changedFields = (e: Entry) => {
		if (e.action !== 'update' || !e.before || !e.after) return [];
		return Object.keys(e.after).filter(
			(k) => JSON.stringify(e.before![k]) !== JSON.stringify(e.after![k])
		);
	};

	async function revert(groupId: string) {
		try {
			await api(
				client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
					params: { path: { library_id: lib.id, group_id: groupId } }
				})
			);
			toast(m.undone());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	const tone: Record<string, string> = {
		create: 'bg-success-container text-on-success-container',
		update: 'bg-primary-tint text-on-primary-tint',
		delete: 'bg-error-container text-on-error-container',
		restore: 'bg-violet-container text-on-violet-container'
	};
</script>

<svelte:head><title>{m.nav_history()} · Polica</title></svelte:head>

<div class="page max-w-4xl">
	<h1 class="mb-1 text-display-sm text-on-surface md:text-display-lg">{m.nav_history()}</h1>
	<p class="mb-5 text-body-md text-on-surface-variant">{m.history_intro()}</p>
	{#if entity}
		<a class="chip mb-4" data-state="on" href="/l/{lib.id}/history">{m.history_one_record()} ✕</a>
	{/if}

	{#if error}
		<Alert>{error}</Alert>
	{:else if entries === null}
		<Spinner />
	{:else if groups.length === 0}
		<EmptyState title={m.history_empty()} />
	{:else}
		<ol class="flex flex-col gap-3">
			{#each groups as g (g.id)}
				{@const first = g.entries[0]!}
				{@const reverted = g.entries.every((e) => e.reverted_by)}
				<li class="card p-4 {reverted ? 'opacity-60' : ''}">
					<div
						class="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant"
					>
						<time datetime={first.at}>{formatDateTime(first.at)}</time>
						<span>·</span>
						<span>
							{first.actor_user_id
								? (members[first.actor_user_id] ?? m.former_member())
								: m.system()}
						</span>
						{#if first.source === 'mcp'}<span
								class="badge bg-violet-container text-on-violet-container"
							>
								Claude
							</span>{/if}
						{#if first.revert_of}<span class="badge bg-surface-container text-on-surface">
								{m.history_is_undo()}
							</span>{/if}
						{#if reverted}<span class="badge bg-surface-container text-on-surface">
								{m.history_reverted()}
							</span>{/if}
						{#if canEdit() && !reverted && !first.revert_of}
							<button
								class="btn-ghost ml-auto min-h-8 px-2 text-label-md"
								onclick={() => revert(g.id)}
							>
								<Undo2 size={15} aria-hidden="true" />{m.undo()}
							</button>
						{/if}
					</div>
					<ul class="flex flex-col gap-1">
						{#each g.entries as e (e.id)}
							<li class="flex flex-wrap items-center gap-2 text-body-md">
								<span class="badge {tone[e.action] ?? ''}">{actionLabel(e.action)}</span>
								<span class="text-on-surface-variant">{entityLabel(e.entity_type)}</span>
								{#if e.entity_type === 'work' && e.action !== 'delete'}
									<a class="text-on-surface hover:underline" href="/l/{lib.id}/works/{e.entity_id}">
										{label(e)}
									</a>
								{:else}
									<span class="text-on-surface">{label(e)}</span>
								{/if}
								{#if changedFields(e).length}
									<span class="text-body-sm text-on-surface-variant">
										({changedFields(e).join(', ')})
									</span>
								{/if}
							</li>
						{/each}
					</ul>
				</li>
			{/each}
		</ol>
		{#if more}
			<div class="mt-4 flex justify-center">
				<button class="btn-outline" onclick={() => load(entries![entries!.length - 1]!.at)}>
					{m.load_more()}
				</button>
			</div>
		{/if}
	{/if}
</div>
