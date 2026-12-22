<script lang="ts">
	import DoorOpen from '@lucide/svelte/icons/door-open';
	import Camera from '@lucide/svelte/icons/camera';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash';
	import { page } from '$app/state';
	import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Flower from '#lib/components/Flower.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { books, errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { getLocations } from '#lib/locations.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const highlighted = $derived(page.url.searchParams.get('shelf'));

	let tree = $state<Schemas['LocationTree'] | null>(null);
	let loadError = $state('');

	async function load() {
		try {
			tree = await getLocations(lib.id);
		} catch (e) {
			loadError = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		void load();
	});

	// --- create / rename dialog
	type Kind = 'room' | 'bookcase' | 'shelf';
	let dialog = $state<{
		open: boolean;
		kind: Kind;
		id: string | null;
		parentId: string | null;
		version: number;
		name: string;
		position: number;
		shelves: number;
	}>({
		open: false,
		kind: 'room',
		id: null,
		parentId: null,
		version: 0,
		name: '',
		position: 0,
		shelves: 5
	});
	let dialogError = $state('');

	const titles: Record<Kind, [() => string, () => string]> = {
		room: [m.add_room, m.edit_room],
		bookcase: [m.add_bookcase, m.edit_bookcase],
		shelf: [m.add_shelf, m.edit_shelf]
	};

	function openCreate(kind: Kind, parentId: string | null, position: number, name = '') {
		dialogError = '';
		dialog = { open: true, kind, id: null, parentId, version: 0, name, position, shelves: 5 };
	}
	function openEdit(
		kind: Kind,
		node: { id: string; name: string; version: number; position: number }
	) {
		dialogError = '';
		dialog = {
			open: true,
			kind,
			id: node.id,
			parentId: null,
			version: node.version,
			name: node.name,
			position: node.position,
			shelves: 0
		};
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		dialogError = '';
		const path = { library_id: lib.id };
		const name = dialog.name.trim();
		try {
			if (dialog.id) {
				const ids = { ...path, entity_id: dialog.id };
				const body = { name, version: dialog.version };
				if (dialog.kind === 'room')
					await api(
						client.PATCH('/api/v1/libraries/{library_id}/rooms/{entity_id}', {
							params: { path: ids },
							body
						})
					);
				else if (dialog.kind === 'bookcase')
					await api(
						client.PATCH('/api/v1/libraries/{library_id}/bookcases/{entity_id}', {
							params: { path: ids },
							body
						})
					);
				else
					await api(
						client.PATCH('/api/v1/libraries/{library_id}/shelves/{entity_id}', {
							params: { path: ids },
							body
						})
					);
			} else if (dialog.kind === 'room') {
				await api(
					client.POST('/api/v1/libraries/{library_id}/rooms', {
						params: { path },
						body: { name, position: dialog.position }
					})
				);
			} else if (dialog.kind === 'bookcase') {
				const bc = await api(
					client.POST('/api/v1/libraries/{library_id}/bookcases', {
						params: { path },
						body: { name, room_id: dialog.parentId!, position: dialog.position }
					})
				);
				// shelves from the top, named "Shelf 1", "Shelf 2", …
				const count = Math.min(30, Math.max(0, Math.floor(dialog.shelves || 0)));
				for (let i = 0; i < count; i++) {
					await api(
						client.POST('/api/v1/libraries/{library_id}/shelves', {
							params: { path },
							body: { name: m.shelf_default({ n: i + 1 }), bookcase_id: bc.id, position: i }
						})
					);
				}
			} else {
				await api(
					client.POST('/api/v1/libraries/{library_id}/shelves', {
						params: { path },
						body: { name, bookcase_id: dialog.parentId!, position: dialog.position }
					})
				);
			}
			dialog.open = false;
			await load();
		} catch (err) {
			dialogError = errorMessage(err);
		}
	}

	async function remove(kind: Kind, id: string, version: number) {
		const ids = { library_id: lib.id, entity_id: id };
		const query = { version };
		try {
			if (kind === 'room')
				await api(
					client.DELETE('/api/v1/libraries/{library_id}/rooms/{entity_id}', {
						params: { path: ids, query }
					})
				);
			else if (kind === 'bookcase')
				// its photos go to the trash with it
				await api(
					client.DELETE('/api/v1/libraries/{library_id}/bookcases/{entity_id}', {
						params: { path: ids, query: { ...query, cascade: true } }
					})
				);
			else
				await api(
					client.DELETE('/api/v1/libraries/{library_id}/shelves/{entity_id}', {
						params: { path: ids, query }
					})
				);
			await load();
			toast(m.moved_to_trash({ count: 1 }));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	const maxCount = $derived(
		Math.max(
			1,
			...(tree?.rooms ?? []).flatMap((r) =>
				r.bookcases.flatMap((b) => b.shelves.map((s) => s.item_count))
			)
		)
	);

	$effect(() => {
		if (tree && highlighted) {
			document
				.getElementById(`shelf-${highlighted}`)
				?.scrollIntoView({ block: 'center', behavior: 'smooth' });
		}
	});
</script>

<svelte:head><title>{m.map_title()} · Polica</title></svelte:head>

{#snippet unplacedMeta()}
	<a class="text-primary-deep hover:underline" href="/l/{lib.id}?unplaced=1">
		{m.unplaced_count({ count: tree?.unplaced_items ?? 0 })}
	</a>
{/snippet}

<div class="page">
	<PageHead title={m.map_title()} meta={tree && tree.unplaced_items > 0 ? unplacedMeta : undefined}>
		{#if canEdit() && tree && tree.rooms.length > 0}
			<button
				class="btn-outline btn-head"
				onclick={() => openCreate('room', null, tree?.rooms.length ?? 0)}
			>
				<Plus size={18} aria-hidden="true" /><span class="btn-head-text">{m.add_room()}</span>
			</button>
		{/if}
	</PageHead>
	{#if tree && tree.queued_photos > 0}
		<p class="mb-3 text-body-sm text-on-surface-variant">
			{m.photos_waiting_hint({ count: tree.queued_photos })}
		</p>
	{/if}

	{#if loadError}
		<Alert>{loadError}</Alert>
	{:else if !tree}
		<Spinner />
	{:else if tree.rooms.length === 0}
		<EmptyState title={m.map_empty()} text={m.map_empty_text()}>
			{#if canEdit()}
				<button class="btn-primary" onclick={() => openCreate('room', null, 0)}>
					{m.add_room()}
				</button>
			{/if}
		</EmptyState>
	{:else}
		<div class="flex flex-col gap-5">
			{#each tree.rooms as room (room.id)}
				<section class="md:card md:p-4" aria-labelledby="room-{room.id}">
					<div class="mb-2 flex items-center gap-2 md:mb-3">
						<DoorOpen size={20} class="shrink-0 text-primary-deep" aria-hidden="true" />
						<h2 id="room-{room.id}" class="min-w-0 truncate text-headline-md">
							<a class="hover:underline" href="/l/{lib.id}?room={room.id}">{room.name}</a>
						</h2>
						{#if canEdit()}
							<span class="ml-auto flex shrink-0 items-center gap-1">
								<button
									class="btn-ghost btn-head"
									onclick={() =>
										openCreate(
											'bookcase',
											room.id,
											room.bookcases.length,
											m.bookcase_default({ n: room.bookcases.length + 1 })
										)}
								>
									<Plus size={18} aria-hidden="true" /><span class="btn-head-text">
										{m.add_bookcase()}
									</span>
								</button>
								<MoreMenu
									items={[
										{ label: m.edit_room(), icon: Pencil, run: () => openEdit('room', room) },
										{
											label: m.delete_room(),
											icon: Trash,
											danger: true,
											run: () => remove('room', room.id, room.version)
										}
									]}
								/>
							</span>
						{/if}
					</div>

					{#if room.bookcases.length === 0}
						<p class="text-body-md text-on-surface-variant">{m.room_empty()}</p>
					{:else}
						<div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3 3xl:grid-cols-4">
							{#each room.bookcases as bc (bc.id)}
								<div
									id="bookcase-{bc.id}"
									class="min-w-0 rounded-lg border border-outline-variant bg-surface-container-low p-3"
								>
									<div class="mb-2 flex items-center gap-2">
										<a
											class="flex min-w-0 flex-1 items-center gap-2 hover:underline"
											href="/l/{lib.id}/map/{bc.id}"
										>
											{#if bc.photo_media_id}
												<img
													src={mediaUrl(lib.id, bc.photo_media_id, '200')}
													alt=""
													loading="lazy"
													class="size-10 shrink-0 rounded-sm object-cover"
												/>
											{/if}
											<h3 class="truncate font-headline text-title-md">{bc.name}</h3>
										</a>
										{#if bc.queued_photos > 0}
											<span
												class="badge inline-flex shrink-0 items-center gap-1 bg-warning-container text-on-warning-container"
												title={m.photos_waiting_hint({ count: bc.queued_photos })}
											>
												<Camera size={13} aria-hidden="true" />{bc.queued_photos}
											</span>
										{/if}
										{#if canEdit()}
											<MoreMenu
												items={[
													{
														label: m.add_shelf(),
														icon: Plus,
														run: () =>
															openCreate(
																'shelf',
																bc.id,
																bc.shelves.length,
																m.shelf_default({ n: bc.shelves.length + 1 })
															)
													},
													{
														label: m.edit_bookcase(),
														icon: Pencil,
														run: () => openEdit('bookcase', bc)
													},
													{
														label: m.delete_bookcase(),
														icon: Trash,
														danger: true,
														run: () => remove('bookcase', bc.id, bc.version)
													}
												]}
											/>
										{/if}
									</div>
									<!-- the bookcase: shelves from top to bottom -->
									<div
										class="flex flex-col gap-1.5 rounded-md border-x-4 border-t-4 border-b-8 border-secondary bg-surface p-1.5"
									>
										{#each bc.shelves as s (s.id)}
											<div
												id="shelf-{s.id}"
												class="group flex items-center gap-1 rounded-sm border-b-2 border-secondary px-2 py-0.5 transition-colors duration-120 pointer-coarse:min-h-11 {highlighted ===
												s.id
													? 'bg-warning-container ring-2 ring-accent'
													: 'hover:bg-primary-tint'}"
											>
												<a
													class="flex min-h-9 min-w-0 flex-1 items-center gap-2"
													href="/l/{lib.id}?shelf={s.id}"
												>
													<span
														class="max-w-1/2 min-w-16 shrink-0 truncate text-label-md text-on-surface"
													>
														{s.name}
													</span>
													<span
														class="flex h-4 min-w-0 flex-1 items-end gap-px overflow-hidden"
														aria-hidden="true"
													>
														{#each Array.from( { length: Math.min(24, Math.ceil((s.item_count / maxCount) * 24)) } ) as _, i (i)}
															<span
																class="w-1.5 rounded-t-[2px] bg-primary"
																style="height: {60 + ((i * 37) % 40)}%"
															></span>
														{/each}
													</span>
													<span
														class="ml-auto shrink-0 text-body-sm text-on-surface-variant tabular-nums"
													>
														{books(s.item_count)}
													</span>
												</a>
												{#if highlighted === s.id}<Flower size={16} />{/if}
												{#if canEdit()}
													<MoreMenu
														class="size-7 pointer-coarse:size-11 pointer-fine:opacity-0 pointer-fine:group-focus-within:opacity-100 pointer-fine:group-hover:opacity-100 pointer-fine:data-[state=open]:opacity-100"
														items={[
															{
																label: m.edit_shelf(),
																icon: Pencil,
																run: () => openEdit('shelf', s)
															},
															{
																label: m.delete_shelf(),
																icon: Trash,
																danger: true,
																run: () => remove('shelf', s.id, s.version)
															}
														]}
													/>
												{/if}
											</div>
										{:else}
											<p class="p-2 text-body-sm text-on-surface-variant">{m.bookcase_empty()}</p>
										{/each}
									</div>
								</div>
							{/each}
						</div>
					{/if}
				</section>
			{/each}
		</div>
	{/if}
</div>

<Modal bind:open={dialog.open} title={titles[dialog.kind][dialog.id ? 1 : 0]()}>
	<form id="loc-form" onsubmit={save} class="flex flex-col gap-4">
		{#if dialogError}<Alert>{dialogError}</Alert>{/if}
		<div>
			<label class="label" for="loc-name">{m.field_name()}</label>
			<input id="loc-name" class="input" required maxlength="200" bind:value={dialog.name} />
		</div>
		{#if dialog.kind === 'bookcase' && !dialog.id}
			<div>
				<label class="label" for="loc-shelves">{m.shelf_count()}</label>
				<input
					id="loc-shelves"
					class="input w-28"
					type="number"
					min="0"
					max="30"
					inputmode="numeric"
					bind:value={dialog.shelves}
				/>
			</div>
		{/if}
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (dialog.open = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="loc-form">{m.save()}</button>
	{/snippet}
</Modal>
