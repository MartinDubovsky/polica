<script lang="ts">
	import FileWarning from '@lucide/svelte/icons/file-warning';
	import Settings from '@lucide/svelte/icons/settings';
	import Trash from '@lucide/svelte/icons/trash';
	import X from '@lucide/svelte/icons/x';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import FileDrop from '#lib/components/FileDrop.svelte';
	import FileReview from '#lib/components/FileReview.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { canRetry, duration, filesLabel, reasonLabel, type FileImport } from '#lib/files.ts';
	import { errorMessage, formatBytes, formatDateTime } from '#lib/i18n.ts';
	import { canEdit, canManage, refreshPending } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import { cancelUpload, finished, retryUpload, uploads } from '#lib/uploads.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	let inbox = $state<Schemas['ImportsOut'] | null>(null);
	let error = $state('');

	async function load() {
		if (!canEdit()) return;
		try {
			inbox = await api(
				client.GET('/api/v1/libraries/{library_id}/file-imports', {
					params: { path: { library_id: lib.id } }
				})
			);
			error = '';
			void refreshPending();
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		void finished.count;
		untrack(load);
	});

	const rows = $derived(inbox?.imports ?? []);
	const mine = $derived(uploads.filter((u) => u.libraryId === lib.id));
	const working = $derived(rows.filter((r) => r.status === 'pending' || r.status === 'processing'));
	const waiting = $derived(
		rows.filter((r) => r.status === 'review' || r.status === 'duplicate' || r.status === 'failed')
	);
	const done = $derived(rows.filter((r) => r.status === 'done' && r.work));

	// while files are being read, look again often; otherwise for the drop-in folder's sake
	$effect(() => {
		void inbox;
		const timer = setTimeout(
			() => {
				if (document.visibilityState === 'visible') void load();
				else addEventListener('visibilitychange', () => void load(), { once: true });
			},
			working.length ? 1500 : 30_000
		);
		return () => clearTimeout(timer);
	});

	let reviewing = $state<FileImport | null>(null);
	let reviewOpen = $state(false);

	async function discard(row: FileImport) {
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/file-imports/{import_id}', {
					params: { path: { library_id: lib.id, import_id: row.id } }
				})
			);
			toast(m.files_discarded());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	async function retry(row: FileImport) {
		try {
			await api(
				client.POST('/api/v1/libraries/{library_id}/file-imports/{import_id}/retry', {
					params: { path: { library_id: lib.id, import_id: row.id } }
				})
			);
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	const nameOf = (r: FileImport) => r.found.title || r.label;
</script>

<svelte:head><title>{m.nav_files()} · Polica</title></svelte:head>

{#snippet progress(share: number | null, label: string)}
	<div
		class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-container"
		role="progressbar"
		aria-label={label}
		aria-valuemin={0}
		aria-valuemax={100}
		aria-valuenow={share === null ? undefined : Math.round(share * 100)}
	>
		<div
			class="h-full rounded-full bg-primary-deep transition-[width] duration-300 ease-out {share ===
			null
				? 'w-full animate-pulse opacity-50'
				: ''}"
			style:width={share === null ? undefined : `${share * 100}%`}
		></div>
	</div>
{/snippet}

<div class="page max-w-4xl">
	<PageHead title={m.nav_files()}>
		{#if canManage()}
			<MoreMenu
				items={[
					{ label: m.nav_library_settings(), icon: Settings, href: `/l/${lib.id}/settings#files` }
				]}
			/>
		{/if}
	</PageHead>

	{#if !canEdit()}
		<Alert>{m.error_forbidden()}</Alert>
	{:else if error && !inbox}
		<Alert>{error}</Alert>
	{:else if !inbox}
		<Spinner />
	{:else}
		{@const empty = !mine.length && !working.length && !waiting.length && !done.length}
		{#if !inbox.available}
			<Alert tone="warning">{m.files_unavailable()}</Alert>
		{:else}
			<FileDrop libraryId={lib.id} compact={!empty} />
		{/if}

		{#if mine.length || working.length}
			<ul class="card mt-4 divide-y divide-outline-variant">
				{#each mine as u (u.key)}
					<li class="flex items-center gap-3 px-4 py-3">
						<div class="min-w-0 flex-1">
							<div class="flex items-baseline justify-between gap-3">
								<span class="truncate text-body-lg text-on-surface">{u.label}</span>
								<span class="shrink-0 text-body-sm text-on-surface-variant tabular-nums">
									{u.state === 'sending'
										? `${formatBytes(u.sent)} / ${formatBytes(u.size)}`
										: formatBytes(u.size)}
								</span>
							</div>
							{#if u.state === 'failed'}
								<p class="text-body-md text-error" role="alert">{errorMessage(u.error)}</p>
							{:else if u.state === 'sending'}
								{@render progress(u.size ? u.sent / u.size : 0, m.files_uploading())}
							{:else}
								<p class="text-body-sm text-on-surface-variant">{m.files_queued()}</p>
							{/if}
						</div>
						{#if u.state === 'failed'}
							<button class="btn-soft" onclick={() => retryUpload(u.key)}>{m.files_retry()}</button>
						{/if}
						<button
							class="btn-icon shrink-0"
							aria-label={m.files_cancel_upload()}
							title={m.files_cancel_upload()}
							onclick={() => cancelUpload(u.key)}
						>
							<X size={18} />
						</button>
					</li>
				{/each}
				{#each working as r (r.id)}
					<li class="px-4 py-3">
						<div class="flex items-baseline justify-between gap-3">
							<span class="truncate text-body-lg text-on-surface">{r.label}</span>
							<span class="shrink-0 text-body-sm text-on-surface-variant">{m.files_reading()}</span>
						</div>
						{@render progress(null, m.files_reading())}
					</li>
				{/each}
			</ul>
		{/if}

		{#if waiting.length}
			<h2 class="mt-5 mb-2 font-headline text-title-md text-on-surface">
				{m.files_to_check()} <span class="text-on-surface-variant">({waiting.length})</span>
			</h2>
			<ul class="card divide-y divide-outline-variant">
				{#each waiting as r (r.id)}
					<li class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
						<div class="flex min-w-0 flex-1 basis-72 items-center gap-3">
							{#if r.found.cover}
								<img
									src="/api/v1/libraries/{lib.id}/file-imports/{r.id}/cover"
									alt=""
									loading="lazy"
									class="h-15 w-10 shrink-0 rounded-cover object-cover shadow-cover"
								/>
							{:else}
								<span
									class="flex h-15 w-10 shrink-0 items-center justify-center rounded-cover bg-surface-container text-on-surface-variant"
								>
									<FileWarning size={20} aria-hidden="true" />
								</span>
							{/if}
							<div class="min-w-0">
								<div class="truncate text-body-lg text-on-surface">{nameOf(r)}</div>
								<div class="truncate text-body-sm text-on-surface-variant tabular-nums">
									{[
										r.found.authors?.join(', '),
										filesLabel(r.files),
										duration(r.found.duration),
										r.source === 'dropin' ? m.files_from_dropin() : null
									]
										.filter(Boolean)
										.join(' · ')}
								</div>
								<div
									class="text-body-md {r.status === 'failed' ? 'text-error' : 'text-on-surface'}"
								>
									{reasonLabel(r.reason)}
									{#if r.reason === 'same_file' && r.candidates[0]}
										<a
											class="text-primary-deep underline"
											href="/l/{lib.id}/works/{r.candidates[0].id}?tab=editions"
										>
											{r.candidates[0].title}
										</a>
									{/if}
								</div>
							</div>
						</div>
						<div class="ml-auto flex items-center gap-1">
							{#if r.status === 'failed'}
								{#if canRetry(r.reason)}
									<button class="btn-soft" onclick={() => retry(r)}>{m.files_retry()}</button>
								{/if}
							{:else}
								<button
									class={r.reason === 'same_file' ? 'btn-ghost' : 'btn-soft'}
									onclick={() => {
										reviewing = r;
										reviewOpen = true;
									}}
								>
									{m.files_check()}
								</button>
							{/if}
							<button
								class="btn-icon"
								aria-label="{m.files_discard()}: {nameOf(r)}"
								title={m.files_discard()}
								onclick={() => discard(r)}
							>
								<Trash size={18} />
							</button>
						</div>
					</li>
				{/each}
			</ul>
		{/if}

		{#if done.length}
			<h2 class="mt-5 mb-2 font-headline text-title-md text-on-surface">{m.files_done()}</h2>
			<ul class="card divide-y divide-outline-variant">
				{#each done as r (r.id)}
					{@const w = r.work!}
					<li>
						<a
							class="flex items-center gap-3 px-4 py-2.5 transition-colors duration-120 hover:bg-surface-container-low"
							href="/l/{lib.id}/works/{w.id}?tab=editions"
						>
							<div class="w-9 shrink-0">
								<Cover libraryId={lib.id} coverId={w.cover_id} title={w.title} size="200" />
							</div>
							<div class="min-w-0 flex-1">
								<div class="truncate text-body-lg text-on-surface">{w.title}</div>
								<div class="truncate text-body-sm text-on-surface-variant tabular-nums">
									{[w.authors.join(', '), filesLabel(r.files), duration(r.found.duration)]
										.filter(Boolean)
										.join(' · ')}
								</div>
							</div>
							<span class="shrink-0 text-body-sm text-on-surface-variant max-sm:hidden">
								{formatDateTime(r.updated_at)}
							</span>
						</a>
					</li>
				{/each}
			</ul>
		{/if}

		{#if empty}
			<EmptyState title={m.files_empty()} text={m.files_empty_text()} />
		{/if}
	{/if}
</div>

{#if reviewing}
	{#key reviewing.id}
		<FileReview
			bind:open={reviewOpen}
			libraryId={lib.id}
			row={reviewing}
			ondone={(r) => {
				toast(m.files_added({ title: r.work?.title ?? r.label }));
				void load();
			}}
			ondiscard={discard}
		/>
	{/key}
{/if}
