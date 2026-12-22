<script lang="ts">
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Highlighter from '@lucide/svelte/icons/highlighter';
	import Lock from '@lucide/svelte/icons/lock';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Quote from '@lucide/svelte/icons/quote';
	import StickyNote from '@lucide/svelte/icons/sticky-note';
	import Trash from '@lucide/svelte/icons/trash';
	import type { Snippet } from 'svelte';
	import { readUrl } from '#lib/files.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { kindLabel, type Attachment, type Note } from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';
	import PageCrop from './PageCrop.svelte';

	/** One note, quote or highlight with its photos of pages. */
	let {
		libraryId,
		note,
		personName,
		ontag,
		onedit,
		ondelete,
		heading
	}: {
		libraryId: string;
		note: Note;
		personName?: string | null;
		ontag?: (tag: string) => void;
		onedit?: () => void;
		ondelete?: () => void;
		heading?: Snippet;
	} = $props();

	const Icon = $derived(
		note.kind === 'quote' ? Quote : note.kind === 'highlight' ? Highlighter : StickyNote
	);
	// personal notes are their owner's; shared ones need an editor
	const editable = $derived(Boolean(note.personal) || canEdit());
	const anchor = $derived(
		note.anchor as { file_id: string; locator: string; color: string } | null
	);
	const attachments = $derived((note.attachments ?? []) as Attachment[]);
</script>

<article class="flex flex-col gap-2 px-4 py-3">
	{#if heading}{@render heading()}{/if}
	<div class="flex items-start gap-3">
		<span class="mt-1 text-primary-deep" title={kindLabel(note.kind ?? 'note')}>
			<Icon size={16} aria-hidden="true" />
			<span class="sr-only">{kindLabel(note.kind ?? 'note')}</span>
		</span>
		<div class="min-w-0 flex-1">
			{#if note.text}
				{#if note.kind === 'quote'}
					<blockquote
						class="border-l-2 border-accent pl-3 font-headline text-body-lg whitespace-pre-line text-on-surface"
					>
						{note.text}
					</blockquote>
				{:else if note.kind === 'highlight'}
					<p class="text-body-lg whitespace-pre-line text-on-surface">
						<mark
							class="rounded-sm px-0.5 text-on-surface"
							style:background="color-mix(in srgb, var(--c-mark-{anchor?.color ?? 'yellow'}) 45%,
							transparent)"
						>
							{note.text}
						</mark>
					</p>
				{:else}
					<p class="text-body-md whitespace-pre-line text-on-surface">{note.text}</p>
				{/if}
			{/if}
			{#if note.comment}
				<p class="mt-1.5 text-body-md whitespace-pre-line text-on-surface">{note.comment}</p>
			{/if}
			{#if attachments.length}
				<div class="mt-2 flex flex-wrap gap-2">
					{#each attachments as a, i (a.media_id + i)}
						<PageCrop {libraryId} attachment={a} />
					{/each}
				</div>
			{/if}
			<div
				class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant"
			>
				{#if note.page}<span>{m.note_page_short({ page: note.page })}</span>{/if}
				{#if anchor}
					<a
						class="inline-flex items-center gap-1 text-primary-deep hover:underline"
						href={readUrl(libraryId, anchor.file_id, anchor.locator)}
					>
						<BookOpen size={13} aria-hidden="true" />{m.reader_open_mark()}
					</a>
				{/if}
				{#if personName}<span>{personName}</span>{/if}
				{#if note.personal}
					<span class="inline-flex items-center gap-1">
						<Lock size={13} aria-hidden="true" />{m.note_personal_badge()}
					</span>
				{/if}
				{#each note.tags ?? [] as tag (tag)}
					{#if ontag}
						<button
							type="button"
							class="rounded-sm text-primary-deep hover:underline"
							onclick={() => ontag(tag)}
						>
							#{tag}
						</button>
					{:else}
						<span>#{tag}</span>
					{/if}
				{/each}
			</div>
		</div>
		{#if editable && (onedit || ondelete)}
			<div class="flex items-center gap-1">
				{#if onedit}
					<button class="btn-icon size-8" aria-label={m.note_edit()} onclick={onedit}>
						<Pencil size={15} />
					</button>
				{/if}
				{#if ondelete}
					<button class="btn-icon size-8" aria-label={m.note_delete()} onclick={ondelete}>
						<Trash size={15} />
					</button>
				{/if}
			</div>
		{/if}
	</div>
</article>
