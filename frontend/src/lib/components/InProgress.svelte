<script lang="ts">
	import type { Schemas } from '#lib/api/client.ts';
	import { readUrl } from '#lib/files.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Cover from './Cover.svelte';

	/** Books the user is in the middle of, one tap away from the open page. */
	let { libraryId, books }: { libraryId: string; books: Schemas['CurrentOut'][] } = $props();
</script>

{#if books.length}
	<section class="mb-3 md:mb-4" aria-label={m.reader_in_progress()}>
		<ul class="chip-row md:flex-nowrap md:overflow-x-auto">
			{#each books as b (b.file_id)}
				{@const percent = Math.round(b.fraction * 100)}
				<li>
					<a
						class="flex w-64 items-center gap-3 rounded-lg border border-outline-variant bg-surface p-2 hover:bg-surface-container-low"
						href={readUrl(libraryId, b.file_id)}
					>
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
									<span class="block h-full rounded-full bg-primary-deep" style:width="{percent}%"
									></span>
								</span>
								{percent} %
							</span>
						</span>
					</a>
				</li>
			{/each}
		</ul>
	</section>
{/if}
