<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import Search from '@lucide/svelte/icons/search';
	import X from '@lucide/svelte/icons/x';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import NoteCard from '#lib/components/NoteCard.svelte';
	import NoteEdit from '#lib/components/NoteEdit.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { errorMessage, formatNumber } from '#lib/i18n.ts';
	import { KINDS, kindLabel, type Note, type NoteKind } from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { getPeople, type Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	const PAGE = 50;
	const params = $derived(page.url.searchParams);
	const q = $derived(params.get('q') ?? '');
	const kind = $derived((params.get('kind') ?? '') as NoteKind | '');
	const tag = $derived(params.get('tag') ?? '');
	const personId = $derived(params.get('person') ?? '');
	const onlyMine = $derived(params.get('personal') === '1');

	let rows = $state<Schemas['NoteView'][] | null>(null);
	let total = $state(0);
	let tags = $state<Schemas['TagCount'][]>([]);
	let people = $state<Person[]>([]);
	let error = $state('');
	let more = $state(false);
	let text = $state('');
	let dialog = $state<{ open: boolean; note: Note | null; workId: string }>({
		open: false,
		note: null,
		workId: ''
	});

	const query = $derived({
		q: q || undefined,
		kind: kind ? [kind] : undefined,
		tag: tag || undefined,
		person_id: personId || undefined,
		personal: onlyMine ? true : undefined
	});

	async function load(offset = 0) {
		try {
			const path = { library_id: lib.id };
			const r = await api(
				client.GET('/api/v1/libraries/{library_id}/notes/overview', {
					params: { path, query: { ...query, limit: PAGE, offset } }
				})
			);
			rows = offset ? [...(rows ?? []), ...r.items] : r.items;
			total = r.total;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function loadMore() {
		more = true;
		await load(rows?.length ?? 0);
		more = false;
	}

	async function refresh() {
		await load();
		tags = await api(
			client.GET('/api/v1/libraries/{library_id}/notes/tags', {
				params: { path: { library_id: lib.id } }
			})
		).catch(() => []);
	}

	$effect(() => {
		void lib.id;
		void query;
		rows = null;
		error = '';
		untrack(load);
	});
	$effect(() => {
		const id = lib.id;
		untrack(() => {
			getPeople(id).then((p) => (people = p));
			refresh();
		});
	});
	$effect(() => {
		text = q;
	});

	function setParam(k: string, v: string | null) {
		const url = new URL(page.url.href);
		if (v) url.searchParams.set(k, v);
		else url.searchParams.delete(k);
		void goto(url.pathname + url.search, { replace: true });
	}

	let timer: ReturnType<typeof setTimeout> | undefined;
	function typed(value: string) {
		text = value;
		clearTimeout(timer);
		timer = setTimeout(() => setParam('q', value.trim() || null), 250);
	}

	const exportHref = $derived.by(() => {
		const u = new URLSearchParams();
		if (q) u.set('q', q);
		if (kind) u.set('kind', kind);
		if (tag) u.set('tag', tag);
		if (personId) u.set('person_id', personId);
		if (onlyMine) u.set('personal', 'true');
		u.set('lang', getLocale());
		return `/api/v1/libraries/${lib.id}/notes/export.md?${u}`;
	});

	const name = (id: string | null | undefined) =>
		id ? (people.find((p) => p.id === id)?.name ?? null) : null;
	const filtered = $derived(Boolean(q || kind || tag || personId || onlyMine));

	async function remove(n: Note) {
		const path = { library_id: lib.id, entity_id: n.id };
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/notes/{entity_id}', {
					params: { path, query: { version: n.version } }
				})
			);
			await refresh();
			toast(m.note_deleted(), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/notes/{entity_id}/restore', {
								params: { path }
							})
						).catch((e) => toast(errorMessage(e), { tone: 'error' }));
						await refresh();
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
</script>

<svelte:head><title>{m.nav_notes()} · {lib.name} · Polica</title></svelte:head>

<div class="page">
	<div class="mb-2 flex flex-wrap items-end justify-between gap-3">
		<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_notes()}</h1>
		{#if total > 0}
			<a class="btn-outline min-h-9" href={exportHref} download="notes.md">
				<Download size={16} aria-hidden="true" />{m.notes_export()}
			</a>
		{/if}
	</div>
	<p class="mb-6 max-w-prose text-body-md text-on-surface-variant">{m.notes_intro()}</p>

	<div class="mb-5 flex flex-col gap-3">
		<label class="relative block max-w-xl">
			<span class="sr-only">{m.notes_search()}</span>
			<Search
				size={18}
				class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-on-surface-variant"
				aria-hidden="true"
			/>
			<input
				type="search"
				class="input pl-10"
				placeholder={m.notes_search()}
				value={text}
				oninput={(e) => typed(e.currentTarget.value)}
			/>
		</label>
		<div class="flex flex-wrap items-center gap-2">
			<div class="flex flex-wrap gap-2" role="group" aria-label={m.note_kind()}>
				{#each KINDS as k (k)}
					<button
						type="button"
						class="chip"
						aria-pressed={kind === k}
						onclick={() => setParam('kind', kind === k ? null : k)}
					>
						{kindLabel(k)}
					</button>
				{/each}
			</div>
			<select
				class="chip pr-8"
				aria-label={m.note_person()}
				value={personId}
				onchange={(e) => setParam('person', e.currentTarget.value || null)}
			>
				<option value="">{m.notes_anyone()}</option>
				{#each people as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
			</select>
			{#if tags.length}
				<select
					class="chip pr-8"
					aria-label={m.note_tags()}
					value={tag}
					onchange={(e) => setParam('tag', e.currentTarget.value || null)}
				>
					<option value="">{m.notes_any_tag()}</option>
					{#each tags as t (t.tag)}<option value={t.tag}>#{t.tag} ({t.count})</option>{/each}
				</select>
			{/if}
			<button
				type="button"
				class="chip"
				aria-pressed={onlyMine}
				onclick={() => setParam('personal', onlyMine ? null : '1')}
			>
				{m.notes_only_personal()}
			</button>
			{#if filtered}
				<button
					type="button"
					class="btn-ghost min-h-9 px-2"
					onclick={() => goto(page.url.pathname, { replace: true })}
				>
					<X size={16} aria-hidden="true" />{m.clear_filters()}
				</button>
			{/if}
		</div>
	</div>

	{#if error}
		<Alert>{error}</Alert>
	{:else if rows === null}
		<Spinner />
	{:else if rows.length === 0}
		<EmptyState
			title={filtered ? m.notes_not_found() : m.notes_empty()}
			text={filtered ? m.notes_not_found_text() : m.notes_empty_text()}
		/>
	{:else}
		<p class="mb-2 text-body-sm text-on-surface-variant" aria-live="polite">
			{m.notes_count({ n: formatNumber(total) })}
		</p>
		<ul class="grid grid-cols-[repeat(auto-fill,minmax(min(100%,30rem),1fr))] items-start gap-3">
			{#each rows as r (r.note.id)}
				<li
					class="overflow-hidden rounded-lg border border-outline-variant bg-surface shadow-card animate-fade"
				>
					<NoteCard
						libraryId={lib.id}
						note={r.note}
						personName={name(r.note.person_id)}
						ontag={(t) => setParam('tag', t)}
						onedit={() => (dialog = { open: true, note: r.note, workId: r.work.id })}
						ondelete={() => remove(r.note)}
					>
						{#snippet heading()}
							<a
								href="/l/{lib.id}/works/{r.work.id}"
								class="flex items-center gap-3 hover:underline"
							>
								<span class="w-8 shrink-0">
									<Cover
										libraryId={lib.id}
										coverId={r.work.cover_id}
										title={r.work.title}
										size="200"
									/>
								</span>
								<span class="min-w-0">
									<span class="block truncate font-headline text-title-md text-on-surface">
										{r.work.title}
									</span>
									{#if r.work.authors.length}
										<span class="block truncate text-body-sm text-on-surface-variant">
											{r.work.authors.join(', ')}
										</span>
									{/if}
								</span>
							</a>
						{/snippet}
					</NoteCard>
				</li>
			{/each}
		</ul>
		{#if rows.length < total}
			<div class="mt-4 flex justify-center">
				<button class="btn-outline" disabled={more} onclick={loadMore}>{m.load_more()}</button>
			</div>
		{/if}
	{/if}
</div>

<NoteEdit
	bind:open={dialog.open}
	libraryId={lib.id}
	workId={dialog.workId}
	note={dialog.note}
	{people}
	onsaved={refresh}
/>
