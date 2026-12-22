<script lang="ts">
	import Headphones from '@lucide/svelte/icons/headphones';
	import type { Schemas } from '#lib/api/client.ts';
	import { isAudio, readUrl } from '#lib/files.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { player } from '#lib/player.svelte.ts';
	import Cover from './Cover.svelte';

	type Book = Schemas['CurrentOut'];
	/** Books the user is in the middle of, one tap away from the open page. */
	let { libraryId, books }: { libraryId: string; books: Book[] } = $props();
	const card =
		'flex w-64 items-center gap-3 rounded-lg border border-outline-variant bg-surface p-2 text-left hover:bg-surface-container-low';
</script>

{#snippet inside(b: Book)}
	{@const percent = Math.round(b.fraction * 100)}
	<Cover
		{libraryId}
		coverId={b.work.cover_id}
		title={b.work.title}
		size="200"
		class="w-10 shrink-0"
	/>
	<span class="min-w-0 flex-1">
		<span class="block truncate text-label-lg">{b.work.title}</span>
		<span class="block truncate text-body-sm text-on-surface-variant">
			{b.work.authors.join(', ')}
		</span>
		<span class="mt-1.5 flex items-center gap-2 text-body-sm tabular-nums">
			<span class="h-1 flex-1 overflow-hidden rounded-full bg-surface-container">
				<span class="block h-full rounded-full bg-primary-deep" style:width="{percent}%"></span>
			</span>
			{percent} %
			{#if isAudio(b)}<Headphones size={14} aria-hidden="true" />{/if}
		</span>
	</span>
{/snippet}

{#if books.length}
	<section class="mb-3 md:mb-4" aria-label={m.reader_in_progress()}>
		<ul class="chip-row md:flex-nowrap md:overflow-x-auto">
			{#each books as b (b.file_id)}
				<li>
					{#if isAudio(b)}
						<button class={card} onclick={() => player.open(libraryId, b.file_id)}>
							{@render inside(b)}
						</button>
					{:else}
						<a class={card} href={readUrl(libraryId, b.file_id)}>{@render inside(b)}</a>
					{/if}
				</li>
			{/each}
		</ul>
	</section>
{/if}
