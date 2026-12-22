<script lang="ts">
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import FolderUp from '@lucide/svelte/icons/folder-up';
	import { ACCEPT, batches, droppedFiles } from '#lib/files.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import { addUploads } from '#lib/uploads.svelte.ts';

	/**
	 * Where ebook and audiobook files are chosen or dropped (anywhere on the
	 * page). The upload runs in the background.
	 */
	let {
		libraryId,
		workId = null,
		compact = false,
		onstart
	}: {
		libraryId: string;
		/** add to this book instead of matching */
		workId?: string | null;
		/** one row, on a page with other content */
		compact?: boolean;
		onstart?: () => void;
	} = $props();

	let over = $state(false);
	let input = $state<HTMLInputElement>();
	let folder = $state<HTMLInputElement>();
	// phones cannot choose a folder
	const folders =
		'webkitdirectory' in HTMLInputElement.prototype && !matchMedia('(pointer: coarse)').matches;

	function take(files: File[]) {
		const r = batches(files);
		if (r.ignored.length) {
			const names = r.ignored.slice(0, 3).join(', ') + (r.ignored.length > 3 ? '…' : '');
			toast(m.files_ignored({ names }), { tone: 'error' });
		}
		if (!r.batches.length) return;
		addUploads(libraryId, r.batches, workId);
		onstart?.();
	}
	function chosen(el: HTMLInputElement) {
		take([...(el.files ?? [])]);
		el.value = ''; // the same file can be chosen again
	}
	const hasFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes('Files');
</script>

<svelte:window
	ondragover={(e) => {
		if (!hasFiles(e)) return;
		e.preventDefault();
		over = true;
	}}
	ondragleave={(e) => {
		if (!e.relatedTarget) over = false;
	}}
	ondrop={async (e) => {
		if (!hasFiles(e) || !e.dataTransfer) return;
		e.preventDefault();
		over = false;
		take(await droppedFiles(e.dataTransfer));
	}}
/>

<div
	class="flex items-center gap-3 rounded-lg border-[1.5px] border-dashed transition-colors duration-150 {over
		? 'border-primary-deep bg-primary-tint'
		: 'border-outline-variant bg-surface-container-low'} {compact
		? 'flex-wrap px-4 py-3'
		: 'flex-col px-6 py-10 text-center max-sm:py-6'}"
>
	<CloudUpload
		size={compact ? 24 : 36}
		class="shrink-0 text-primary-deep max-sm:hidden"
		aria-hidden="true"
	/>
	<div class="min-w-0 {compact ? 'flex-1 basis-60' : ''}">
		<p class="text-title-md text-on-surface pointer-coarse:hidden">{m.files_drop_here()}</p>
		<p class="text-body-sm text-on-surface-variant">{m.files_drop_hint()}</p>
	</div>
	<div class="flex flex-wrap items-center gap-2 {compact ? '' : 'justify-center'}">
		<button class="btn-primary" onclick={() => input?.click()}>
			<CloudUpload size={18} aria-hidden="true" />{m.files_choose()}
		</button>
		{#if folders}
			<button class="btn-ghost" onclick={() => folder?.click()}>
				<FolderUp size={18} aria-hidden="true" />{m.files_choose_folder()}
			</button>
		{/if}
	</div>
	<input
		bind:this={input}
		type="file"
		multiple
		hidden
		accept={ACCEPT}
		aria-label={m.files_choose()}
		onchange={(e) => chosen(e.currentTarget)}
	/>
	<input
		bind:this={folder}
		type="file"
		hidden
		webkitdirectory
		aria-label={m.files_choose_folder()}
		onchange={(e) => chosen(e.currentTarget)}
	/>
</div>
