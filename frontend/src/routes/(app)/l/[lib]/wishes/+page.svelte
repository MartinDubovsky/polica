<script lang="ts">
	import Trash from '@lucide/svelte/icons/trash';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Cover from '#lib/components/Cover.svelte';
	import Alert from '#lib/components/Alert.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Row = Schemas['WishView'];
	let rows = $state<Row[] | null>(null);
	let people = $state<Schemas['PersonOut'][]>([]);
	let error = $state('');
	let kind = $state<'read' | 'buy'>('read');
	let person = $state('');

	async function load() {
		const path = { library_id: lib.id };
		try {
			const [w, p] = await Promise.all([
				api(client.GET('/api/v1/libraries/{library_id}/wishes/overview', { params: { path } })),
				api(
					client.GET('/api/v1/libraries/{library_id}/people', {
						params: { path, query: { limit: 500 } }
					})
				)
			]);
			rows = w;
			people = p.items;
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		untrack(load);
	});

	const personName = (id: string) => people.find((p) => p.id === id)?.name ?? '';
	const shown = $derived(
		(rows ?? []).filter((r) => r.wish.kind === kind && (!person || r.wish.person_id === person))
	);

	async function setPriority(r: Row, priority: number) {
		const w = r.wish;
		try {
			const updated = await api(
				client.PATCH('/api/v1/libraries/{library_id}/wishes/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: w.id } },
					body: { priority, version: w.version }
				})
			);
			rows = rows!.map((x) => (x.wish.id === w.id ? { ...x, wish: updated } : x));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function remove(r: Row) {
		const w = r.wish;
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/wishes/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: w.id } }
				})
			);
			rows = rows!.filter((x) => x.wish.id !== w.id);
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	const priorities = [m.priority_0, m.priority_1, m.priority_2, m.priority_3];
</script>

<svelte:head><title>{m.nav_wishes()} · Polica</title></svelte:head>

<div class="page">
	<h1 class="mb-5 text-display-sm text-on-surface md:text-display-lg">{m.nav_wishes()}</h1>

	<div class="mb-5 flex flex-wrap items-center gap-2">
		<Segmented
			tabs
			label={m.nav_wishes()}
			options={[
				{ value: 'read', label: m.wishes_read() },
				{ value: 'buy', label: m.wishes_buy() }
			]}
			value={kind}
			onchange={(v) => (kind = v)}
		/>
		<select class="chip ml-auto pr-8" aria-label={m.person()} bind:value={person}>
			<option value="">{m.everyone()}</option>
			{#each people.filter((p) => p.kind === 'household') as p (p.id)}<option value={p.id}>
					{p.name}
				</option>{/each}
		</select>
	</div>

	{#if error}
		<Alert>{error}</Alert>
	{:else if rows === null}
		<Spinner />
	{:else if shown.length === 0}
		<EmptyState title={m.wishes_empty()} text={m.wishes_empty_text()} />
	{:else}
		<ul class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,24rem),1fr))] gap-3">
			{#each shown as r (r.wish.id)}
				{@const w = r.wish}
				<li class="card flex items-center gap-3 px-4 py-3 animate-fade">
					<a
						href="/l/{lib.id}/works/{r.work.id}"
						class="w-10 shrink-0"
						tabindex="-1"
						aria-hidden="true"
					>
						<Cover libraryId={lib.id} coverId={r.work.cover_id} title={r.work.title} size="200" />
					</a>
					<div class="min-w-0 flex-1">
						<a
							class="font-headline text-title-md hover:underline"
							href="/l/{lib.id}/works/{r.work.id}"
						>
							{r.work.title}
						</a>
						<div class="truncate text-body-sm text-on-surface-variant">
							{[r.work.authors.join(', '), personName(w.person_id), w.note]
								.filter(Boolean)
								.join(' · ')}
						</div>
					</div>
					{#if canEdit()}
						<select
							class="rounded-md border border-outline-variant bg-surface px-2 py-1 text-body-sm"
							aria-label={m.priority()}
							value={w.priority}
							onchange={(e) => setPriority(r, Number(e.currentTarget.value))}
						>
							{#each priorities as p, i (i)}<option value={i}>{p()}</option>{/each}
						</select>
						<button class="btn-icon size-8" aria-label={m.remove()} onclick={() => remove(r)}>
							<Trash size={15} />
						</button>
					{:else if w.priority > 0}
						<span class="badge bg-warning-container text-on-warning-container">
							{priorities[w.priority]!()}
						</span>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</div>
