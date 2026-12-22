<script lang="ts">
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Download from '@lucide/svelte/icons/download';
	import Headphones from '@lucide/svelte/icons/headphones';
	import Trash from '@lucide/svelte/icons/trash';
	import { duration, fileUrl, isAudio, readUrl, type BookFile } from '#lib/files.ts';
	import { formatBytes } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { player } from '#lib/player.svelte.ts';

	/** The files of one digital copy; the many tracks of an audiobook are folded. */
	let {
		libraryId,
		files,
		onremove
	}: { libraryId: string; files: BookFile[]; onremove: (f: BookFile) => void } = $props();

	const total = $derived(files.reduce((n, f) => n + f.size_bytes, 0));
	const length = $derived(files.reduce((n, f) => n + (f.duration_seconds ?? 0), 0));
	const folded = $derived(files.length > 3);
</script>

{#snippet list()}
	<ul class="flex flex-col">
		{#each files as f (f.id)}
			<li class="flex min-h-10 items-center gap-3">
				<span class="badge w-12 justify-center bg-primary-tint text-on-primary-tint uppercase">
					{f.format}
				</span>
				<span class="min-w-0 flex-1">
					<span class="block truncate text-body-md text-on-surface">
						{f.title ?? f.original_name ?? m.entity_file()}
					</span>
				</span>
				<span class="shrink-0 text-body-sm text-on-surface-variant tabular-nums">
					{isAudio(f)
						? (duration(f.duration_seconds) ?? formatBytes(f.size_bytes))
						: formatBytes(f.size_bytes)}
				</span>
				<span class="flex shrink-0">
					{#if !isAudio(f)}
						<a
							class="btn-icon text-primary-deep"
							href={readUrl(libraryId, f.id)}
							aria-label="{m.reader_read()}: {f.title ?? f.original_name ?? ''}"
							title={m.reader_read()}
						>
							<BookOpen size={18} />
						</a>
					{:else}
						<button
							class="btn-icon text-primary-deep"
							aria-label="{m.player_listen()}: {f.title ?? f.original_name ?? ''}"
							title={m.player_listen()}
							onclick={() => player.open(libraryId, f.id, true)}
						>
							<Headphones size={18} />
						</button>
					{/if}
					<a
						class="btn-icon"
						href={fileUrl(libraryId, f.id)}
						download
						data-sveltekit-reload
						aria-label="{m.file_download()}: {f.title ?? f.original_name ?? ''}"
						title={m.file_download()}
					>
						<Download size={16} />
					</a>
					{#if canEdit()}
						<button
							class="btn-icon"
							aria-label="{m.file_delete()}: {f.title ?? f.original_name ?? ''}"
							title={m.file_delete()}
							onclick={() => onremove(f)}
						>
							<Trash size={16} />
						</button>
					{/if}
				</span>
			</li>
		{/each}
	</ul>
{/snippet}

{#if folded}
	<details class="w-full">
		<summary class="cursor-pointer py-1.5 text-body-md text-on-surface tabular-nums">
			{[m.files_count({ count: files.length }), duration(length), formatBytes(total)]
				.filter(Boolean)
				.join(' · ')}
		</summary>
		{@render list()}
	</details>
{:else}
	<div class="w-full">{@render list()}</div>
{/if}
