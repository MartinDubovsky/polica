<script lang="ts">
	import { untrack } from 'svelte';
	import { api, client, streamed, type Progress, type Schemas } from '#lib/api/client.ts';
	import { errorMessage, formatNumber } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Alert from './Alert.svelte';
	import Modal from './Modal.svelte';
	import ProgressBar from './ProgressBar.svelte';

	/**
	 * Fills in books: from Obálky knih (covers, readers' ratings, annotations and
	 * tables of contents) or genres (`kind="genres"`). `workIds` limits it to the chosen books, without them
	 * it runs over the whole library. Nothing the books already have is
	 * overwritten (only the rating is refreshed) and the run can be undone.
	 */
	let {
		open = $bindable(false),
		libraryId,
		kind = 'obalky',
		workIds = null,
		ondone
	}: {
		open?: boolean;
		libraryId: string;
		kind?: 'obalky' | 'genres';
		workIds?: string[] | null;
		ondone?: () => void;
	} = $props();

	type Result = Schemas['EnrichOut'] | Schemas['GenresOut'];
	let running = $state(false);
	let progress = $state<Progress | null>(null);
	let result = $state<Result | null>(null);
	let error = $state<string | null>(null);
	let undone = $state(false);

	// a fresh start each time the dialog opens (not while a run is going on)
	$effect(() => {
		if (open && !untrack(() => running)) {
			progress = null;
			result = null;
			error = null;
			undone = false;
		}
	});

	async function start() {
		running = true;
		error = null;
		progress = { done: 0, total: 0 };
		try {
			result = await streamed<Result>(
				`/api/v1/libraries/${libraryId}/enrich/${kind === 'genres' ? 'genres' : 'obalky-knih'}`,
				{ work_ids: workIds },
				(p) => (progress = p)
			);
			ondone?.();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			running = false;
		}
	}

	async function undo() {
		if (!result?.group_id) return;
		try {
			await api(
				client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
					params: { path: { library_id: libraryId, group_id: result.group_id } }
				})
			);
			undone = true;
			ondone?.();
			toast(m.undone());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	const lines = $derived(
		!result
			? []
			: 'missing' in result
				? [
						[m.genres_res_checked(), result.checked],
						[m.genres_res_updated(), result.updated],
						[m.genres_res_missing(), result.missing]
					]
				: [
						[m.enrich_res_checked(), result.checked],
						[m.enrich_res_found(), result.found],
						[m.enrich_res_updated(), result.updated],
						[m.enrich_res_covers(), result.covers],
						[m.enrich_res_ratings(), result.ratings],
						[m.enrich_res_descriptions(), result.descriptions],
						[m.enrich_res_tocs(), result.tocs]
					]
	);
</script>

<Modal
	bind:open
	title={kind === 'genres' ? m.genres_fill() : m.enrich_obalky()}
	description={kind === 'genres'
		? workIds
			? m.genres_fill_selected({ count: workIds.length })
			: m.genres_fill_library()
		: workIds
			? m.enrich_text_selected({ count: workIds.length })
			: m.enrich_text_library()}
>
	<div class="flex min-h-16 flex-col gap-4">
		<p class="text-body-md text-on-surface-variant">
			{kind === 'genres' ? m.genres_fill_rules() : m.enrich_rules()}
		</p>
		{#if progress && !result}
			<ProgressBar done={progress.done} total={progress.total} label={m.enrich_running()} />
		{/if}
		{#if error}<Alert tone="error">{error}</Alert>{/if}
		{#if result}
			<dl class="grid grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-body-md">
				{#each lines as [label, n] (label)}
					<dt class="text-on-surface-variant">{label}</dt>
					<dd class="text-right text-on-surface tabular-nums">{formatNumber(n as number)}</dd>
				{/each}
			</dl>
			{#if 'missing' in result && result.missing && !undone}
				<p class="text-body-sm text-on-surface-variant">{m.genres_claude_tip()}</p>
			{/if}
			{#if 'skipped' in result && result.skipped.length}
				<Alert tone="info">
					<p>{m.enrich_skipped()}</p>
					<ul class="mt-1 list-disc pl-5">
						{#each result.skipped as s (s.work_id)}
							<li><a class="underline" href="/l/{libraryId}/works/{s.work_id}">{s.title}</a></li>
						{/each}
					</ul>
				</Alert>
			{/if}
			{#if undone}<p class="text-body-md text-on-surface-variant">{m.undone()}</p>{/if}
		{/if}
	</div>
	{#snippet footer()}
		{#if result}
			{#if result.group_id && !undone}
				<button class="btn-ghost" onclick={undo}>{m.undo()}</button>
			{/if}
			<button class="btn-primary" onclick={() => (open = false)}>{m.close()}</button>
		{:else}
			<button class="btn-ghost" disabled={running} onclick={() => (open = false)}>
				{m.cancel()}
			</button>
			<button class="btn-primary" disabled={running} onclick={start}>
				{m.enrich_start()}
			</button>
		{/if}
	{/snippet}
</Modal>
