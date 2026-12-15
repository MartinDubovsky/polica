<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import ClockFading from '@lucide/svelte/icons/clock-fading';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import FileText from '@lucide/svelte/icons/file-text';
	import HandHelping from '@lucide/svelte/icons/hand-helping';
	import ListPlus from '@lucide/svelte/icons/list-plus';
	import Lock from '@lucide/svelte/icons/lock';
	import MapPin from '@lucide/svelte/icons/map-pin';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import ShoppingBag from '@lucide/svelte/icons/shopping-bag';
	import Trash from '@lucide/svelte/icons/trash';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { DropdownMenu } from 'bits-ui';
	import { goto, invalidate } from '$app/navigation';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Confirm from '#lib/components/Confirm.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EditionEdit from '#lib/components/detail/EditionEdit.svelte';
	import ItemEdit from '#lib/components/detail/ItemEdit.svelte';
	import NotesSection from '#lib/components/detail/NotesSection.svelte';
	import ReadingsSection from '#lib/components/detail/ReadingsSection.svelte';
	import WorkEdit from '#lib/components/detail/WorkEdit.svelte';
	import LoanEdit from '#lib/components/LoanEdit.svelte';
	import { formatDay, today } from '#lib/dates.ts';
	import { getPeople, type Person } from '#lib/people.ts';
	import FormatIcon from '#lib/components/FormatIcon.svelte';
	import {
		audienceLabel,
		conditionLabel,
		errorMessage,
		formatDate,
		formatLabel,
		formatNumber,
		ownershipLabel,
		workRoleLabel
	} from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { changeListWorks, getLists, type WorkList } from '#lib/lists.ts';
	import Modal from '#lib/components/Modal.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { bookcaseHref } from '#lib/photos.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const d = $derived(data.detail);
	const w = $derived(d.work);

	const creator = (id: string) => d.creators.find((c) => c.id === id)?.name ?? '?';
	const authors = $derived((w.contributors ?? []).filter((c) => c.role === 'author'));
	const others = $derived((w.contributors ?? []).filter((c) => c.role !== 'author'));
	const cover = $derived(d.editions.find((e) => e.cover_id)?.cover_id ?? null);
	const shelfPath = (id: string | null | undefined) => {
		const s = d.shelves.find((x) => x.shelf_id === id);
		return s ? `${s.room} › ${s.bookcase} › ${s.shelf}` : null;
	};
	const bookcaseOf = (id: string | null | undefined) =>
		d.shelves.find((x) => x.shelf_id === id)?.bookcase_id;
	const itemsOf = (editionId: string) => d.items.filter((i) => i.edition_id === editionId);

	const reload = () => invalidate('app:work');

	// dialogs
	let editWork = $state(false);
	let editionDialog = $state<{ open: boolean; edition: Schemas['EditionOut'] | null }>({
		open: false,
		edition: null
	});
	let itemDialog = $state<{
		open: boolean;
		editionId: string;
		digital: boolean;
		item: Schemas['ItemOut'] | null;
	}>({
		open: false,
		editionId: '',
		digital: false,
		item: null
	});
	let confirmDelete = $state(false);

	async function remove(
		path:
			| '/api/v1/libraries/{library_id}/editions/{entity_id}'
			| '/api/v1/libraries/{library_id}/items/{entity_id}',
		restorePath:
			| '/api/v1/libraries/{library_id}/editions/{entity_id}/restore'
			| '/api/v1/libraries/{library_id}/items/{entity_id}/restore',
		id: string,
		version: number
	) {
		const ids = { library_id: lib.id, entity_id: id };
		try {
			await api(client.DELETE(path, { params: { path: ids, query: { version, cascade: true } } }));
			await reload();
			toast(m.moved_to_trash({ count: 1 }), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(client.POST(restorePath, { params: { path: ids } }));
						await reload();
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function deleteWork() {
		const ids = { library_id: lib.id, entity_id: w.id };
		await api(
			client.DELETE('/api/v1/libraries/{library_id}/works/{entity_id}', {
				params: { path: ids, query: { version: w.version, cascade: true } }
			})
		);
		toast(m.book_trashed({ title: w.title }), {
			action: {
				label: m.undo(),
				run: async () => {
					await api(
						client.POST('/api/v1/libraries/{library_id}/works/{entity_id}/restore', {
							params: { path: ids }
						})
					);
					await goto(`/l/${lib.id}/works/${w.id}`);
				}
			}
		});
		await goto(`/l/${lib.id}`);
	}

	// wishes of the signed-in person for this book
	let me = $state<Schemas['PersonOut'] | null>(null);
	let wishes = $state<Schemas['WishOut'][]>([]);
	$effect(() => {
		const path = { library_id: lib.id };
		void w.id;
		Promise.all([
			api(client.GET('/api/v1/libraries/{library_id}/people/me', { params: { path } })),
			api(
				client.GET('/api/v1/libraries/{library_id}/wishes', {
					params: { path, query: { limit: 500 } }
				})
			)
		])
			.then(([p, page]) => {
				me = p;
				wishes = page.items.filter((x) => x.work_id === w.id && x.person_id === p?.id);
			})
			.catch(() => {});
	});
	const wish = (kind: 'read' | 'buy') => wishes.find((x) => x.kind === kind);

	async function toggleWish(kind: 'read' | 'buy') {
		if (!me) return;
		const path = { library_id: lib.id };
		try {
			const existing = wish(kind);
			if (existing) {
				await api(
					client.DELETE('/api/v1/libraries/{library_id}/wishes/{entity_id}', {
						params: { path: { ...path, entity_id: existing.id } }
					})
				);
				wishes = wishes.filter((x) => x.id !== existing.id);
			} else {
				const created = await api(
					client.POST('/api/v1/libraries/{library_id}/wishes', {
						params: { path },
						body: { person_id: me.id, work_id: w.id, kind }
					})
				);
				wishes = [...wishes, created];
				toast(kind === 'read' ? m.wish_read_added() : m.wish_buy_added());
			}
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// lists
	let allLists = $state<WorkList[]>([]);
	let newListOpen = $state(false);
	let newListName = $state('');
	const loadLists = () =>
		getLists(lib.id)
			.then((l) => (allLists = l))
			.catch(() => {});

	async function toggleList(l: WorkList, on: boolean) {
		try {
			await changeListWorks(lib.id, l.id, on ? { add: [w.id] } : { remove: [w.id] });
			toast(on ? m.list_added_to({ name: l.name }) : m.list_removed_from({ name: l.name }));
			await reload();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function createList(e: SubmitEvent) {
		e.preventDefault();
		try {
			const l = await api(
				client.POST('/api/v1/libraries/{library_id}/lists', {
					params: { path: { library_id: lib.id } },
					body: { name: newListName.trim(), personal: !canEdit(), work_ids: [w.id] }
				})
			);
			newListOpen = false;
			toast(m.list_added_to({ name: l.name }));
			await reload();
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}

	// people, readings and loans
	let people = $state<Person[]>([]);
	$effect(() => {
		void lib.id;
		getPeople(lib.id)
			.then((p) => (people = p))
			.catch(() => (people = []));
	});
	const personName = (id: string) => people.find((p) => p.id === id)?.name ?? '?';
	const todayIso = today();
	const openLoan = (itemId: string) =>
		d.loans.find((l) => l.item_id === itemId && !l.returned_on) ?? null;
	let loanDialog = $state<{
		open: boolean;
		itemId: string;
		loan: Schemas['LoanOut'] | null;
		direction: 'out' | 'in';
	}>({ open: false, itemId: '', loan: null, direction: 'out' });

	async function returnLoan(l: Schemas['LoanOut']) {
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/loans/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: l.id } },
					body: { returned_on: today(), version: l.version }
				})
			);
			await reload();
			toast(m.loan_returned_toast());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// readers' rating, table of contents and fill-in from Obálky knih
	const rated = $derived(
		d.editions
			.filter((e) => e.community_rating != null)
			.sort((a, b) => (b.community_rating_count ?? 0) - (a.community_rating_count ?? 0))[0] ?? null
	);
	const tocs = $derived(d.editions.filter((e) => e.toc_text || e.toc_url));
	const linkHost = (url: string) => {
		try {
			return new URL(url).hostname.replace(/^www\./, '');
		} catch {
			return url;
		}
	};
	let enrichEnabled = $state(false);
	let enriching = $state(false);
	$effect(() => {
		if (!canEdit()) return;
		api(
			client.GET('/api/v1/libraries/{library_id}/enrich/obalky-knih', {
				params: { path: { library_id: lib.id } }
			})
		)
			.then((s) => (enrichEnabled = s.enabled))
			.catch(() => (enrichEnabled = false));
	});
	async function enrich() {
		enriching = true;
		try {
			const res = (await api(
				client.POST('/api/v1/libraries/{library_id}/enrich/obalky-knih', {
					params: { path: { library_id: lib.id } },
					body: { work_ids: [w.id] }
				})
			)) as Schemas['EnrichOut'];
			await reload();
			const groupId = res.group_id;
			if (!groupId) {
				toast(res.found ? m.enrich_nothing_new() : m.enrich_not_found());
				return;
			}
			toast(m.enrich_done_one(), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
								params: { path: { library_id: lib.id, group_id: groupId } }
							})
						);
						await reload();
						toast(m.undone());
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			enriching = false;
		}
	}

	const duration = (s: number | null | undefined) =>
		s ? `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min` : null;
</script>

<svelte:head><title>{w.title} · Polica</title></svelte:head>

<div class="page">
	<a
		href="/l/{lib.id}"
		class="btn-ghost -ml-3 mb-4 px-3"
		onclick={(e) => {
			if (history.length > 1) {
				e.preventDefault();
				history.back();
			}
		}}
	>
		<ArrowLeft size={18} aria-hidden="true" />{m.back_to_library()}
	</a>

	<div class="grid gap-8 md:grid-cols-[220px_1fr]">
		<div class="mx-auto w-44 md:w-full">
			<Cover libraryId={lib.id} coverId={cover} title={w.title ?? ''} size="full" />
		</div>

		<div class="min-w-0">
			{#if d.series}
				<a
					href="/l/{lib.id}?series={d.series.id}&sort=year"
					class="text-label-md text-primary-deep hover:underline"
				>
					{d.series.name}{w.series_position != null
						? ` · ${m.series_part({ n: w.series_position })}`
						: ''}
				</a>
			{/if}
			<h1 class="text-display-sm text-on-surface md:text-display-lg">{w.title}</h1>
			{#if w.subtitle}<p class="mt-1 font-headline text-headline-md text-on-surface-variant">
					{w.subtitle}
				</p>{/if}
			<p class="mt-3 text-body-lg text-on-surface">
				{#each authors as a, i (a.creator_id)}{i > 0 ? ', ' : ''}<a
						class="hover:underline"
						href="/l/{lib.id}?author={a.creator_id}"
					>
						{creator(a.creator_id)}
					</a>{/each}
			</p>
			{#if others.length}
				<p class="mt-1 text-body-md text-on-surface-variant">
					{others
						.map((c) => `${workRoleLabel(c.role ?? '')}: ${creator(c.creator_id)}`)
						.join(' · ')}
				</p>
			{/if}

			<div class="mt-4 flex flex-wrap gap-2">
				{#if w.first_published_year}<span class="badge bg-surface-container text-on-surface">
						{w.first_published_year}
					</span>{/if}
				{#if w.audience}<span class="badge bg-violet-container text-on-violet-container">
						{audienceLabel(w.audience)}
					</span>{/if}
				{#each w.subjects ?? [] as s (s)}<a
						class="badge bg-primary-tint text-on-primary-tint hover:underline"
						href="/l/{lib.id}?subject={encodeURIComponent(s)}"
					>
						{s}
					</a>{/each}
			</div>

			<div class="mt-5 flex flex-wrap gap-2">
				{#if me}
					<button
						class="chip min-h-10 px-4"
						aria-pressed={!!wish('read')}
						onclick={() => toggleWish('read')}
					>
						<Bookmark size={16} aria-hidden="true" />{m.wish_read()}
					</button>
					<button
						class="chip min-h-10 px-4"
						aria-pressed={!!wish('buy')}
						onclick={() => toggleWish('buy')}
					>
						<ShoppingBag size={16} aria-hidden="true" />{m.wish_buy()}
					</button>
				{/if}
				{#if canEdit()}
					<button class="btn-outline" onclick={() => (editWork = true)}>
						<Pencil size={16} aria-hidden="true" />{m.edit()}
					</button>
				{/if}
				<DropdownMenu.Root onOpenChange={(o) => o && loadLists()}>
					<DropdownMenu.Trigger class="btn-ghost">
						<ListPlus size={16} aria-hidden="true" />{m.lists_add_to()}
					</DropdownMenu.Trigger>
					<DropdownMenu.Portal>
						<DropdownMenu.Content
							class="menu max-h-[min(20rem,var(--bits-floating-available-height,20rem))] overflow-y-auto"
							sideOffset={6}
							align="start"
						>
							{#each allLists as l (l.id)}
								<DropdownMenu.CheckboxItem
									checked={d.lists.some((x) => x.id === l.id)}
									onCheckedChange={(on) => toggleList(l, on)}
									class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								>
									{#snippet children({ checked })}
										<span
											class="inline-flex size-4 shrink-0 items-center justify-center rounded-[4px] border border-outline {checked
												? 'border-primary-deep bg-primary-deep text-on-primary-deep'
												: ''}"
										>
											{checked ? '✓' : ''}
										</span>
										<span class="truncate">{l.name}</span>
									{/snippet}
								</DropdownMenu.CheckboxItem>
							{/each}
							{#if allLists.length}<DropdownMenu.Separator
									class="my-1 h-px bg-outline-variant"
								/>{/if}
							<DropdownMenu.Item
								class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								onSelect={() => {
									newListName = '';
									newListOpen = true;
								}}
							>
								<Plus size={16} aria-hidden="true" />{m.list_new()}…
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Portal>
				</DropdownMenu.Root>
				{#if canEdit() && enrichEnabled}
					<button class="btn-ghost" disabled={enriching} onclick={enrich}>
						<RefreshCw size={16} aria-hidden="true" class={enriching ? 'animate-spin' : ''} />
						{m.enrich_obalky()}
					</button>
				{/if}
				<a class="btn-ghost" href="/l/{lib.id}/history?entity={w.id}">
					<ClockFading size={16} aria-hidden="true" />{m.nav_history()}
				</a>
				{#if canEdit()}
					<button class="btn-ghost text-error" onclick={() => (confirmDelete = true)}>
						<Trash size={16} aria-hidden="true" />{m.move_to_trash()}
					</button>
				{/if}
			</div>

			{#if d.lists.length}
				<p class="mt-4 flex flex-wrap items-center gap-2 text-body-md text-on-surface-variant">
					<span>{m.lists_on()}</span>
					{#each d.lists as l (l.id)}
						<a class="chip min-h-8" href="/l/{lib.id}?list={l.id}&sort=list">
							{#if l.personal}<Lock size={13} aria-label={m.personal()} />{/if}{l.name}
						</a>
					{/each}
				</p>
			{/if}

			{#if w.description}
				<p class="mt-6 max-w-prose text-body-lg whitespace-pre-line text-on-surface">
					{w.description}
				</p>
			{/if}
			{#if w.original_title}
				<p class="mt-3 text-body-md text-on-surface-variant">
					{m.field_original_title()}: {w.original_title}
				</p>
			{/if}
			{#if rated}
				<p class="mt-4 text-body-md text-on-surface-variant">
					{m.community_rating_label()}:
					<span class="font-medium text-on-surface">
						{formatNumber(rated.community_rating ?? 0)}&thinsp;/&thinsp;5
					</span>
					· {m.community_rating_count({ count: rated.community_rating_count ?? 0 })}
				</p>
			{/if}
			{#if (w.external_links ?? []).length}
				<p class="mt-3 flex flex-wrap gap-2">
					{#each w.external_links ?? [] as url (url)}
						<a class="chip min-h-8" href={url} target="_blank" rel="noopener noreferrer">
							<ExternalLink size={14} aria-hidden="true" />{linkHost(url)}
						</a>
					{/each}
				</p>
			{/if}
			{#each tocs as e (e.id)}
				<details class="mt-4 max-w-prose">
					<summary class="cursor-pointer text-label-lg text-on-surface">
						{m.toc_title()}{tocs.length > 1 && e.isbn13 ? ` · ${e.isbn13}` : ''}
					</summary>
					{#if e.toc_text}
						<p class="mt-2 text-body-md whitespace-pre-line text-on-surface">{e.toc_text}</p>
					{/if}
					{#if e.toc_url}
						<a
							class="btn-ghost mt-1 -ml-3 px-3"
							href={e.toc_url}
							target="_blank"
							rel="noopener noreferrer"
						>
							<FileText size={16} aria-hidden="true" />{m.toc_pdf()}
						</a>
					{/if}
				</details>
			{/each}

			<!-- on very wide screens the notes get a column of their own -->
			<div
				class="3xl:grid 3xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] 3xl:items-start 3xl:gap-x-10"
			>
				<div class="min-w-0 3xl:col-start-1">
					<ReadingsSection
						libraryId={lib.id}
						workId={w.id}
						readings={d.readings}
						{people}
						{me}
						onchange={reload}
					/>
				</div>
				<div class="min-w-0 3xl:col-start-2 3xl:row-span-2 3xl:row-start-1">
					<NotesSection
						libraryId={lib.id}
						workId={w.id}
						notes={d.notes}
						editions={d.editions}
						{people}
						{me}
						onchange={reload}
					/>
				</div>
				<div class="min-w-0 3xl:col-start-1">
					<!-- editions and copies -->
					<section class="mt-8" aria-labelledby="editions-h">
						<div class="mb-3 flex items-center justify-between">
							<h2 id="editions-h" class="text-headline-md">{m.editions_and_copies()}</h2>
							{#if canEdit()}
								<button
									class="btn-ghost"
									onclick={() => (editionDialog = { open: true, edition: null })}
								>
									<Plus size={16} aria-hidden="true" />{m.add_edition()}
								</button>
							{/if}
						</div>
						<div class="flex flex-col gap-3">
							{#each d.editions as e (e.id)}
								{@const digital = e.format === 'ebook' || e.format === 'audiobook'}
								<article class="card p-4">
									<div class="flex flex-wrap items-start justify-between gap-2">
										<div class="min-w-0">
											<div class="flex items-center gap-2 text-label-lg text-on-surface">
												<FormatIcon format={e.format ?? ''} size={18} />{formatLabel(
													e.format ?? ''
												)}
												{#if e.edition_statement}<span class="text-on-surface-variant">
														· {e.edition_statement}
													</span>{/if}
											</div>
											<div class="mt-1 text-body-md text-on-surface-variant">
												{[
													e.publisher,
													e.published_year,
													e.language?.toUpperCase(),
													e.page_count ? m.n_pages({ n: e.page_count }) : null,
													duration(e.duration_seconds),
													e.binding
												]
													.filter(Boolean)
													.join(' · ')}
											</div>
											{#if e.isbn13}<div
													class="mt-0.5 text-body-sm text-on-surface-variant tabular-nums"
												>
													ISBN {e.isbn13}
												</div>{/if}
										</div>
										{#if canEdit()}
											<div class="flex gap-1">
												<button
													class="btn-icon"
													aria-label={m.edit_edition()}
													onclick={() => (editionDialog = { open: true, edition: e })}
												>
													<Pencil size={16} />
												</button>
												<button
													class="btn-icon"
													aria-label={m.delete_edition()}
													onclick={() =>
														remove(
															'/api/v1/libraries/{library_id}/editions/{entity_id}',
															'/api/v1/libraries/{library_id}/editions/{entity_id}/restore',
															e.id,
															e.version
														)}
												>
													<Trash size={16} />
												</button>
											</div>
										{/if}
									</div>

									<ul
										class="mt-3 flex flex-col divide-y divide-outline-variant border-t border-outline-variant"
									>
										{#each itemsOf(e.id) as it (it.id)}
											<li class="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
												<span class="badge bg-surface-container text-on-surface">
													{ownershipLabel(it.ownership ?? 'owned')}
												</span>
												{#if shelfPath(it.shelf_id)}
													<a
														class="inline-flex items-center gap-1 text-body-md text-primary-deep hover:underline"
														href={bookcaseHref(lib.id, bookcaseOf(it.shelf_id)!, it.id)}
														title={m.where_is_it()}
													>
														<MapPin size={15} aria-hidden="true" />{shelfPath(it.shelf_id)}
													</a>
												{:else if !digital}
													<span class="text-body-md text-on-surface-variant">
														{m.no_location()}
													</span>
												{/if}
												{#if it.condition}<span class="text-body-sm text-on-surface-variant">
														{conditionLabel(it.condition)}
													</span>{/if}
												{#if it.signed}<span
														class="badge bg-warning-container text-on-warning-container"
													>
														{m.field_signed()}
													</span>{/if}
												{#if it.first_edition}<span
														class="badge bg-warning-container text-on-warning-container"
													>
														{m.field_first_edition()}
													</span>{/if}
												{#if it.acquired_on}<span class="text-body-sm text-on-surface-variant">
														{formatDate(it.acquired_on)}
													</span>{/if}
												{#if openLoan(it.id)}
													{@const ln = openLoan(it.id)!}
													<span
														class="badge {ln.due_on && ln.due_on < todayIso
															? 'bg-error-container text-on-error-container'
															: 'bg-warning-container text-on-warning-container'}"
													>
														{ln.direction === 'out'
															? m.loan_lent_to({ name: personName(ln.person_id) })
															: m.loan_borrowed_from({
																	name: personName(ln.person_id)
																})}{#if ln.due_on}&nbsp;·
															{m.loan_until({ date: formatDay(ln.due_on) })}{/if}
													</span>
												{/if}
												{#if it.note}<span class="w-full text-body-sm text-on-surface-variant">
														{it.note}
													</span>{/if}
												{#if canEdit()}
													<span class="ml-auto flex gap-1">
														{#if openLoan(it.id)}
															{@const ln = openLoan(it.id)!}
															<button
																class="btn-ghost min-h-8 px-2 text-label-md"
																onclick={() => returnLoan(ln)}
															>
																<Undo2 size={15} aria-hidden="true" />{m.loan_mark_returned()}
															</button>
															<button
																class="btn-icon size-8"
																aria-label={m.loan_edit()}
																onclick={() =>
																	(loanDialog = {
																		open: true,
																		itemId: it.id,
																		loan: ln,
																		direction: 'out'
																	})}
															>
																<HandHelping size={15} />
															</button>
														{:else if !digital}
															<button
																class="btn-ghost min-h-8 px-2 text-label-md"
																onclick={() =>
																	(loanDialog = {
																		open: true,
																		itemId: it.id,
																		loan: null,
																		direction: ['borrowed', 'library_loan'].includes(
																			it.ownership ?? ''
																		)
																			? 'in'
																			: 'out'
																	})}
															>
																<HandHelping size={15} aria-hidden="true" />{(it.ownership ??
																	'owned') === 'owned'
																	? m.loan_lend()
																	: m.loan_record()}
															</button>
														{/if}
														<button
															class="btn-icon size-8"
															aria-label={m.edit_copy()}
															onclick={() =>
																(itemDialog = { open: true, editionId: e.id, digital, item: it })}
														>
															<Pencil size={15} />
														</button>
														<button
															class="btn-icon size-8"
															aria-label={m.delete_copy()}
															onclick={() =>
																remove(
																	'/api/v1/libraries/{library_id}/items/{entity_id}',
																	'/api/v1/libraries/{library_id}/items/{entity_id}/restore',
																	it.id,
																	it.version
																)}
														>
															<Trash size={15} />
														</button>
													</span>
												{/if}
											</li>
										{:else}
											<li class="py-2.5 text-body-md text-on-surface-variant">{m.no_copies()}</li>
										{/each}
									</ul>
									{#if canEdit()}
										<button
											class="btn-ghost mt-1 -ml-2 min-h-8 px-2 text-label-md"
											onclick={() =>
												(itemDialog = { open: true, editionId: e.id, digital, item: null })}
										>
											<Plus size={15} aria-hidden="true" />{m.add_copy()}
										</button>
									{/if}
								</article>
							{:else}
								<p class="text-body-md text-on-surface-variant">{m.no_editions()}</p>
							{/each}
						</div>
					</section>
				</div>
			</div>
		</div>
	</div>
</div>

{#if canEdit()}
	<WorkEdit bind:open={editWork} libraryId={lib.id} detail={d} onsaved={reload} />
	<EditionEdit
		bind:open={editionDialog.open}
		libraryId={lib.id}
		workId={w.id}
		edition={editionDialog.edition}
		onsaved={reload}
	/>
	<LoanEdit
		bind:open={loanDialog.open}
		libraryId={lib.id}
		itemId={loanDialog.itemId}
		loan={loanDialog.loan}
		direction={loanDialog.direction}
		{people}
		onsaved={async () => {
			await reload();
			people = await getPeople(lib.id);
		}}
	/>
	<ItemEdit
		bind:open={itemDialog.open}
		libraryId={lib.id}
		editionId={itemDialog.editionId}
		digital={itemDialog.digital}
		item={itemDialog.item}
		onsaved={reload}
	/>
	<Confirm
		bind:open={confirmDelete}
		title={m.move_to_trash()}
		text={m.confirm_trash_book({ title: w.title ?? '' })}
		confirmLabel={m.move_to_trash()}
		danger
		onconfirm={deleteWork}
	/>
{/if}

<Modal bind:open={newListOpen} title={m.list_new()}>
	<form id="work-new-list" onsubmit={createList}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.name()}</span>
			<input class="input" required maxlength="200" bind:value={newListName} />
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (newListOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="work-new-list" disabled={!newListName.trim()}>
			{m.save()}
		</button>
	{/snippet}
</Modal>
