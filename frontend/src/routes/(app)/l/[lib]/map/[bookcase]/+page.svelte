<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Camera from '@lucide/svelte/icons/camera';
	import Crop from '@lucide/svelte/icons/crop';
	import Image from '@lucide/svelte/icons/image';
	import Library from '@lucide/svelte/icons/library-big';
	import Rows from '@lucide/svelte/icons/rows-3';
	import Send from '@lucide/svelte/icons/send';
	import Check from '@lucide/svelte/icons/check';
	import Trash from '@lucide/svelte/icons/trash';
	import { untrack } from 'svelte';
	import { invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, mediaUrl } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Flower from '#lib/components/Flower.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import PhotoCorners from '#lib/components/PhotoCorners.svelte';
	import PhotoStrips from '#lib/components/PhotoStrips.svelte';
	import { books, errorMessage, formatDate, photoStatusLabel } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { uploadPhoto, type Photo } from '#lib/photos.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const view = $derived(data.view);
	const highlighted = $derived(page.url.searchParams.get('item'));
	const reload = () => invalidate('app:bookcase');

	const items = $derived(view.shelves.flatMap((s) => s.items));
	const total = $derived(items.length);
	const target = $derived(items.find((i) => i.item_id === highlighted) ?? null);

	// ------------------------------------------------------------ shown photo
	let chosenPhoto = $state<string | null>(null);
	const shown = $derived(
		view.photos.find((p) => p.id === (chosenPhoto ?? target?.spine_box?.photo_id)) ??
			view.photos.find((p) => p.id === view.display_photo_id) ??
			view.photos[0] ??
			null
	);
	let mode = $state<'schema' | 'photo'>('schema');
	// open the photo when the highlighted copy was found on one
	$effect(() => {
		if (target?.spine_box && untrack(() => view.photos.length)) mode = 'photo';
	});
	const boxes = $derived(
		shown ? items.filter((i) => i.spine_box && i.spine_box.photo_id === shown.id) : []
	);

	$effect(() => {
		if (!highlighted) return;
		void mode;
		requestAnimationFrame(() =>
			document
				.getElementById(`copy-${highlighted}`)
				?.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' })
		);
	});

	// ------------------------------------------------------------ spines
	const TONES = [
		'bg-primary text-on-primary',
		'bg-primary-tint text-on-primary-tint',
		'bg-violet-container text-on-violet-container',
		'bg-success-container text-on-success-container',
		'bg-warning-container text-on-warning-container',
		'bg-surface-container text-on-surface',
		'bg-primary-deep text-on-primary-deep',
		'bg-secondary text-on-secondary'
	];
	const hash = (s: string) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7);
	const spineWidth = (pages: number | null) =>
		pages ? Math.round(Math.min(52, Math.max(16, pages / 9))) : 26;
	const spineHeight = (title: string) => 112 + (hash(title) % 5) * 8;
	const workHref = (workId: string | null) => (workId ? `/l/${lib.id}/works/${workId}` : null);

	// ------------------------------------------------------------ photo actions
	const STATUS_TONE: Record<string, string> = {
		queued: 'bg-warning-container text-on-warning-container',
		done: 'bg-success-container text-on-success-container',
		problem: 'bg-error-container text-on-error-container',
		none: 'bg-surface-container text-on-surface'
	};
	const shelfName = (id: string | null) => view.shelves.find((s) => s.id === id)?.name;
	const queued = $derived(view.photos.filter((p) => p.status === 'queued').length);

	let editor = $state<{ open: boolean; kind: 'corners' | 'strips'; photo: Photo | null }>({
		open: false,
		kind: 'corners',
		photo: null
	});
	const openEditor = (kind: 'corners' | 'strips', photo: Photo) =>
		(editor = { open: true, kind, photo });
	async function saved(photo: Photo) {
		// reload first: until then the page holds the photo's old version
		await reload();
		editor.open = false;
		chosenPhoto = photo.id;
		mode = 'photo';
		toast(m.saved());
	}

	async function setStatus(photo: Photo, status: 'queued' | 'done') {
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/shelf-photos/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: photo.id } },
					body: { version: photo.version, status, status_note: null }
				})
			);
			await reload();
			toast(status === 'queued' ? m.photo_queued_toast() : m.saved());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function remove(photo: Photo) {
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/shelf-photos/{entity_id}', {
					params: {
						path: { library_id: lib.id, entity_id: photo.id },
						query: { version: photo.version }
					}
				})
			);
			if (chosenPhoto === photo.id) chosenPhoto = null;
			await reload();
			toast(m.moved_to_trash({ count: 1 }));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// ------------------------------------------------------------ upload
	let upload = $state({ open: false, shelf: '', queue: true, busy: false, error: '' });
	let fileInput = $state<HTMLInputElement>();
	async function send(e: SubmitEvent) {
		e.preventDefault();
		const file = fileInput?.files?.[0];
		if (!file) return;
		upload.busy = true;
		upload.error = '';
		try {
			const photo = await uploadPhoto(lib.id, file, view.id, upload.shelf || null, upload.queue);
			upload.open = false;
			await reload();
			chosenPhoto = photo.id;
			openEditor('corners', photo);
		} catch (err) {
			upload.error = errorMessage(err);
		} finally {
			upload.busy = false;
		}
	}
</script>

<svelte:head><title>{view.name} · Polica</title></svelte:head>

<div class="page">
	<a
		class="btn-ghost mb-3 -ml-2 min-h-9 px-2 text-label-lg"
		href="/l/{lib.id}/map#bookcase-{view.id}"
	>
		<ArrowLeft size={18} aria-hidden="true" />{m.map_title()}
	</a>

	<div class="mb-5 flex flex-wrap items-end justify-between gap-4">
		<div>
			<p class="text-label-lg text-on-surface-variant">{view.room}</p>
			<h1 class="text-display-sm text-on-surface md:text-display-lg">{view.name}</h1>
			<p class="mt-1 text-body-md text-on-surface-variant">{books(total)}</p>
		</div>
		<div class="flex flex-wrap items-center gap-2">
			<div
				class="flex rounded-md border border-outline-variant p-0.5"
				role="group"
				aria-label={m.bookcase_display()}
			>
				<button
					class="btn-ghost min-h-9 px-3"
					aria-pressed={mode === 'schema'}
					class:bg-primary-tint={mode === 'schema'}
					onclick={() => (mode = 'schema')}
				>
					<Library size={17} aria-hidden="true" />{m.bookcase_schema()}
				</button>
				<button
					class="btn-ghost min-h-9 px-3"
					aria-pressed={mode === 'photo'}
					class:bg-primary-tint={mode === 'photo'}
					disabled={!shown}
					onclick={() => (mode = 'photo')}
				>
					<Image size={17} aria-hidden="true" />{m.bookcase_photo()}
				</button>
			</div>
			{#if canEdit()}
				<button
					class="btn-primary"
					onclick={() => (upload = { open: true, shelf: '', queue: true, busy: false, error: '' })}
				>
					<Camera size={18} aria-hidden="true" />{m.photo_add()}
				</button>
			{/if}
		</div>
	</div>

	{#if highlighted && !target}
		<div class="mb-4"><Alert tone="info">{m.copy_not_here()}</Alert></div>
	{/if}
	{#if queued > 0}
		<div class="mb-4">
			<Alert tone="info">{m.photos_waiting_hint({ count: queued })}</Alert>
		</div>
	{/if}

	{#if mode === 'schema' || !shown}
		<!-- the bookcase drawn from the catalogue: spines in their order -->
		<div
			class="rounded-lg border-x-8 border-t-8 border-b-[14px] border-secondary bg-surface-container-low p-2 shadow-card"
		>
			{#each view.shelves as s (s.id)}
				<section class="mb-2 last:mb-0" aria-labelledby="shelf-{s.id}">
					<div class="flex items-baseline gap-2 px-1 pb-1">
						<h2 id="shelf-{s.id}" class="text-label-lg text-on-surface">
							<a class="hover:underline" href="/l/{lib.id}?shelf={s.id}">{s.name}</a>
						</h2>
						<span class="text-body-sm text-on-surface-variant">{books(s.items.length)}</span>
					</div>
					<ol
						class="flex min-h-36 items-end gap-0.5 overflow-x-auto border-b-[6px] border-secondary bg-surface px-2 pt-6"
						aria-label={s.name}
					>
						{#each s.items as it (it.item_id)}
							{@const here = it.item_id === highlighted}
							{@const href = workHref(it.work_id)}
							<li
								id="copy-{it.item_id}"
								class="relative shrink-0 transition-transform duration-200 {here
									? '-translate-y-2'
									: ''}"
							>
								{#if here}
									<span class="absolute -top-6 left-1/2 -translate-x-1/2">
										<Flower size={18} />
									</span>
								{/if}
								<svelte:element
									this={href ? 'a' : 'span'}
									{href}
									title={[it.title, it.authors.join(', ')].filter(Boolean).join(' · ')}
									aria-current={here ? 'location' : undefined}
									class="flex items-center justify-center overflow-hidden rounded-t-[3px] rounded-b-[1px] px-0.5 py-1.5 shadow-cover transition-transform duration-150 hover:-translate-y-1 {TONES[
										hash(it.title) % TONES.length
									]} {here ? 'ring-3 ring-accent' : ''}"
									style="width: {spineWidth(it.page_count)}px; height: {spineHeight(it.title)}px"
								>
									<span class="line-clamp-1 max-h-full text-label-sm [writing-mode:vertical-rl]">
										{it.title}
									</span>
								</svelte:element>
							</li>
						{:else}
							<li class="self-center p-2 text-body-sm text-on-surface-variant">
								{m.shelf_empty()}
							</li>
						{/each}
					</ol>
				</section>
			{:else}
				<p class="p-3 text-body-md text-on-surface-variant">{m.bookcase_empty()}</p>
			{/each}
		</div>
	{:else}
		<!-- the photo with shelf strips and the spines Claude found -->
		<figure class="card overflow-hidden p-2">
			<div class="relative mx-auto w-fit overflow-hidden rounded-md">
				<img
					src={mediaUrl(lib.id, shown.media_id, '1600')}
					alt={m.photo_of({ name: shelfName(shown.shelf_id) ?? view.name })}
					class="block max-h-[75dvh] max-w-full rounded-md"
				/>
				{#each Object.entries(shown.shelf_bounds) as [id, b] (id)}
					<span
						class="pointer-events-none absolute inset-x-0 border-t border-dashed border-surface/80"
						style="top: {b[0]! * 100}%"
					>
						<span
							class="absolute left-1 top-0.5 rounded-sm bg-surface/85 px-1 text-label-sm text-on-surface"
						>
							{shelfName(id)}
						</span>
					</span>
				{/each}
				{#each boxes as it (it.item_id)}
					{@const b = it.spine_box!}
					{@const here = it.item_id === highlighted}
					<svelte:element
						this={workHref(it.work_id) ? 'a' : 'span'}
						id="copy-{it.item_id}"
						href={workHref(it.work_id)}
						title={it.title}
						aria-label={it.title}
						aria-current={here ? 'location' : undefined}
						class="absolute rounded-sm border-2 transition-colors duration-150 {here
							? 'z-10 border-accent shadow-[0_0_0_9999px] shadow-on-surface/40'
							: highlighted
								? 'border-transparent hover:border-primary'
								: 'border-primary/70 hover:border-accent hover:bg-accent/15'}"
						style="left: {b.x * 100}%; top: {b.y * 100}%; width: {b.w * 100}%; height: {b.h * 100}%"
					></svelte:element>
				{/each}
			</div>
			<figcaption class="mt-2 px-1 text-body-sm text-on-surface-variant">
				{shown.shelf_id ? shelfName(shown.shelf_id) : m.photo_whole_bookcase()} · {formatDate(
					shown.created_at
				)}
				{#if boxes.length}· {m.photo_spines_found({ count: boxes.length })}{/if}
			</figcaption>
		</figure>
	{/if}

	<!-- photos of this bookcase -->
	<section class="mt-8" aria-labelledby="photos-title">
		<h2 id="photos-title" class="mb-3 text-headline-md">{m.photos_title()}</h2>
		{#if view.photos.length === 0}
			<div class="card">
				<EmptyState title={m.photos_empty()} text={m.photos_empty_text()}>
					{#if canEdit()}
						<button
							class="btn-primary"
							onclick={() =>
								(upload = { open: true, shelf: '', queue: true, busy: false, error: '' })}
						>
							<Camera size={18} aria-hidden="true" />{m.photo_add()}
						</button>
					{/if}
				</EmptyState>
			</div>
		{:else}
			<ul class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
				{#each view.photos as p (p.id)}
					<li
						class="card flex flex-col overflow-hidden {shown?.id === p.id && mode === 'photo'
							? 'ring-2 ring-primary'
							: ''}"
					>
						<button
							class="block aspect-[4/3] overflow-hidden bg-surface-container"
							aria-label={m.photo_show()}
							onclick={() => {
								chosenPhoto = p.id;
								mode = 'photo';
								window.scrollTo({ top: 0, behavior: 'smooth' });
							}}
						>
							<img
								src={mediaUrl(lib.id, p.media_id, '400')}
								alt=""
								loading="lazy"
								class="size-full object-cover transition-transform duration-200 hover:scale-[1.02]"
							/>
						</button>
						<div class="flex flex-1 flex-col gap-2 p-3">
							<div class="flex flex-wrap items-center gap-2">
								<span class="badge {STATUS_TONE[p.status] ?? ''}">
									{photoStatusLabel(p.status)}
								</span>
								<span class="text-body-sm text-on-surface-variant">
									{p.shelf_id ? shelfName(p.shelf_id) : m.photo_whole_bookcase()} · {formatDate(
										p.created_at
									)}
								</span>
							</div>
							{#if p.status_note}<p class="text-body-sm text-on-surface">{p.status_note}</p>{/if}
							{#if p.change_set_id}
								<a
									class="text-body-sm text-primary-deep hover:underline"
									href="/l/{lib.id}/proposals/{p.change_set_id}"
								>
									{m.photo_proposals()}
								</a>
							{/if}
							{#if canEdit()}
								<div class="mt-auto flex flex-wrap gap-1 pt-1">
									<button
										class="btn-ghost min-h-8 px-2 text-label-md"
										onclick={() => openEditor('corners', p)}
									>
										<Crop size={15} aria-hidden="true" />{m.straighten()}
									</button>
									{#if !p.shelf_id && view.shelves.length > 0}
										<button
											class="btn-ghost min-h-8 px-2 text-label-md"
											onclick={() => openEditor('strips', p)}
										>
											<Rows size={15} aria-hidden="true" />{m.strips_mark()}
										</button>
									{/if}
									{#if p.status === 'queued'}
										<button
											class="btn-ghost min-h-8 px-2 text-label-md"
											onclick={() => setStatus(p, 'done')}
										>
											<Check size={15} aria-hidden="true" />{m.photo_mark_done()}
										</button>
									{:else}
										<button
											class="btn-ghost min-h-8 px-2 text-label-md"
											onclick={() => setStatus(p, 'queued')}
										>
											<Send size={15} aria-hidden="true" />{m.photo_send_to_claude()}
										</button>
									{/if}
									<button
										class="btn-icon ml-auto size-8"
										aria-label={m.photo_delete()}
										onclick={() => remove(p)}
									>
										<Trash size={15} />
									</button>
								</div>
							{/if}
						</div>
					</li>
				{/each}
			</ul>
		{/if}
	</section>
</div>

<Modal bind:open={upload.open} title={m.photo_add()} description={m.photo_add_text()}>
	<form id="photo-upload" class="flex flex-col gap-4" onsubmit={send}>
		{#if upload.error}<Alert>{upload.error}</Alert>{/if}
		<div>
			<label class="label" for="photo-file">{m.photo_file()}</label>
			<input
				id="photo-file"
				bind:this={fileInput}
				class="input py-2"
				type="file"
				accept="image/*"
				capture="environment"
				required
			/>
		</div>
		<div>
			<label class="label" for="photo-shelf">{m.photo_shows()}</label>
			<select id="photo-shelf" class="input" bind:value={upload.shelf}>
				<option value="">{m.photo_whole_bookcase()}</option>
				{#each view.shelves as s (s.id)}<option value={s.id}>{s.name}</option>{/each}
			</select>
		</div>
		<label class="flex items-start gap-2 text-body-lg">
			<input type="checkbox" class="mt-1 size-4 accent-primary-deep" bind:checked={upload.queue} />
			<span>
				{m.photo_queue()}
				<span class="block text-body-sm text-on-surface-variant">{m.photo_queue_hint()}</span>
			</span>
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (upload.open = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="photo-upload" disabled={upload.busy}>
			{m.photo_upload()}
		</button>
	{/snippet}
</Modal>

<Modal
	bind:open={editor.open}
	title={editor.kind === 'corners' ? m.straighten_title() : m.strips_title()}
	wide
>
	{#if editor.photo}
		{#key editor.photo.id + editor.kind}
			{#if editor.kind === 'corners'}
				<PhotoCorners
					libraryId={lib.id}
					photo={editor.photo}
					onsaved={saved}
					oncancel={() => (editor.open = false)}
				/>
			{:else}
				<PhotoStrips
					libraryId={lib.id}
					photo={editor.photo}
					shelves={view.shelves}
					onsaved={saved}
					oncancel={() => (editor.open = false)}
				/>
			{/if}
		{/key}
	{/if}
</Modal>
