<script lang="ts">
	import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
	import Trash from '@lucide/svelte/icons/trash';
	import { untrack } from 'svelte';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import {
		entityLabel,
		errorMessage,
		formatBytes,
		formatDateTime,
		formatLabel
	} from '#lib/i18n.ts';
	import { formatDay } from '#lib/dates.ts';
	import { canEdit, canManage } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	// Collections shown in the trash, in this order.
	const KINDS = [
		['work', 'works'],
		['edition', 'editions'],
		['item', 'items'],
		['creator', 'creators'],
		['series', 'series'],
		['person', 'people'],
		['room', 'rooms'],
		['bookcase', 'bookcases'],
		['shelf', 'shelves'],
		['reading', 'readings'],
		['loan', 'loans'],
		['file', 'files']
	] as const;
	type Kind = (typeof KINDS)[number][0];

	type Row = {
		id: string;
		deleted_at: string | null;
		title?: string | null;
		name?: string | null;
		isbn13?: string | null;
		format?: string;
		work_ids?: string[];
		edition_id?: string;
		note?: string | null;
		work_id?: string;
		item_id?: string;
		started_on?: string | null;
		lent_on?: string;
		original_name?: string | null;
		size_bytes?: number;
	};
	let rows = $state<Record<string, Row[]> | null>(null);
	let error = $state('');
	let busy = $state<string | null>(null);

	async function load() {
		try {
			const lists = await Promise.all(
				KINDS.map(([, coll]) =>
					api(
						client.GET(
							`/api/v1/libraries/{library_id}/${coll}` as '/api/v1/libraries/{library_id}/works',
							{
								params: { path: { library_id: lib.id }, query: { deleted: true, limit: 500 } }
							}
						)
					).then((p) => p.items as Row[])
				)
			);
			rows = Object.fromEntries(KINDS.map(([kind], i) => [kind, lists[i]!]));
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		untrack(load);
	});

	// Editions and copies removed together with their book are restored with it, so they are
	// not listed on their own.
	const visible = $derived.by(() => {
		if (!rows) return [];
		const works = new Set(rows.work!.map((w) => w.id));
		const editions = rows.edition!.filter(
			(e) => !(e.work_ids ?? []).every((id) => works.has(id)) || !e.work_ids?.length
		);
		const editionIds = new Set(rows.edition!.map((e) => e.id));
		const items = rows.item!.filter((i) => !editionIds.has(i.edition_id ?? ''));
		// Readings and loans removed with their book or copy come back with it as well.
		const readings = rows.reading!.filter((r) => !works.has(r.work_id ?? ''));
		const itemIds = new Set(rows.item!.map((i) => i.id));
		const loans = rows.loan!.filter((l) => !itemIds.has(l.item_id ?? ''));
		const shown: Record<string, Row[]> = {
			...rows,
			edition: editions,
			item: items,
			reading: readings,
			loan: loans
		};
		// Files too, unless they can be deleted for good: they are what takes the space.
		if (!canManage()) shown.file = rows.file!.filter((f) => !itemIds.has(f.item_id ?? ''));
		return KINDS.map(([kind, coll]) => ({ kind, coll, rows: shown[kind]! })).filter(
			(g) => g.rows.length
		);
	});

	const label = (kind: Kind, r: Row) => {
		if (kind === 'edition')
			return [r.title, r.isbn13, r.format ? formatLabel(r.format) : null]
				.filter(Boolean)
				.join(' · ');
		if (kind === 'item') return r.note || entityLabel('item');
		if (kind === 'reading')
			return r.started_on ? formatDay(r.started_on, 'day') : entityLabel('reading');
		if (kind === 'loan') return [formatDay(r.lent_on!, 'day'), r.note].filter(Boolean).join(' · ');
		if (kind === 'file')
			return [r.original_name ?? r.title, formatBytes(r.size_bytes ?? 0)]
				.filter(Boolean)
				.join(' · ');
		return r.title ?? r.name ?? '';
	};

	let purging = $state<Row | null>(null);
	let purgeOpen = $state(false);
	async function purge() {
		if (!purging) return;
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/files/{file_id}/purge', {
					params: { path: { library_id: lib.id, file_id: purging.id } }
				})
			);
			toast(m.file_purged());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// Undoing the deletion brings back everything removed in the same step (e.g. a book with
	// its editions and copies); a plain restore is the fallback.
	async function restore(coll: string, r: Row) {
		busy = r.id;
		try {
			const path = { library_id: lib.id };
			const hist = await api(
				client.GET('/api/v1/libraries/{library_id}/history', {
					params: { path, query: { entity_id: r.id, limit: 1 } }
				})
			);
			const last = hist[0];
			let done = false;
			if (last && last.action === 'delete' && !last.reverted_by) {
				done = await api(
					client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
						params: { path: { ...path, group_id: last.group_id } }
					})
				).then(
					() => true,
					() => false
				);
			}
			if (!done) {
				await api(
					client.POST(
						`/api/v1/libraries/{library_id}/${coll}/{entity_id}/restore` as '/api/v1/libraries/{library_id}/works/{entity_id}/restore',
						{
							params: { path: { ...path, entity_id: r.id } }
						}
					)
				);
			}
			toast(m.restored());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			busy = null;
		}
	}
</script>

<svelte:head><title>{m.nav_trash()} · Polica</title></svelte:head>

<div class="page max-w-4xl">
	<PageHead title={m.nav_trash()} />

	{#if error}
		<Alert>{error}</Alert>
	{:else if rows === null}
		<Spinner />
	{:else if visible.length === 0}
		<EmptyState title={m.trash_empty()} text={m.trash_intro()} />
	{:else}
		{#each visible as g (g.kind)}
			<section class="mb-4 md:mb-6">
				<h2 class="mb-2 font-headline text-title-md text-on-surface">
					{entityLabel(g.kind)} <span class="text-on-surface-variant">({g.rows.length})</span>
				</h2>
				<ul class="card divide-y divide-outline-variant">
					{#each g.rows as r (r.id)}
						<li class="flex items-center gap-3 px-4 py-3">
							<div class="min-w-0 flex-1">
								<div class="truncate text-body-lg text-on-surface">{label(g.kind, r)}</div>
								<div class="text-body-sm text-on-surface-variant">
									{m.deleted_at({ date: formatDateTime(r.deleted_at!) })}
								</div>
							</div>
							{#if g.kind === 'file' && canManage()}
								<button
									class="btn-icon"
									aria-label={m.file_purge()}
									title={m.file_purge()}
									onclick={() => {
										purging = r;
										purgeOpen = true;
									}}
								>
									<Trash size={16} />
								</button>
							{/if}
							{#if canEdit()}
								<button
									class="btn-outline min-h-9 px-3"
									disabled={busy === r.id}
									onclick={() => restore(g.coll, r)}
								>
									<RotateCcw size={15} aria-hidden="true" />{m.restore()}
								</button>
							{/if}
						</li>
					{/each}
				</ul>
			</section>
		{/each}
	{/if}
</div>

<Confirm
	bind:open={purgeOpen}
	title={m.file_purge()}
	text={m.file_purge_text({ name: purging?.original_name ?? '' })}
	confirmLabel={m.file_purge()}
	danger
	onconfirm={purge}
/>
