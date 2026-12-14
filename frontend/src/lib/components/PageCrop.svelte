<script lang="ts">
	import { mediaUrl } from '#lib/api/client.ts';
	import type { Attachment } from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';

	/** A photo of a page, cut to the marked area (at most 7rem high); opens the whole photo. */
	let { libraryId, attachment }: { libraryId: string; attachment: Attachment } = $props();

	let size = $state<[number, number] | null>(null);
	const [cx = 0, cy = 0, cw = 1, ch = 1] = $derived(attachment.crop ?? []);
	// width : height of the marked area; a page until the photo has loaded
	const ratio = $derived(size ? (cw * size[0]) / (ch * size[1]) : 0.75);
</script>

<a
	href={mediaUrl(libraryId, attachment.media_id, 'full')}
	target="_blank"
	rel="noopener"
	class="relative block max-w-full overflow-hidden rounded-md border border-outline-variant bg-surface-container focus-visible:outline-3 focus-visible:outline-primary-deep"
	style="aspect-ratio: {ratio}; width: min(100%, {7 * ratio}rem);"
	aria-label={m.page_photo_open()}
>
	<!-- the photo is 1/cw of the box wide; translate % is of the photo itself -->
	<img
		src={mediaUrl(libraryId, attachment.media_id, '1600')}
		alt={m.page_photo()}
		loading="lazy"
		class="absolute top-0 left-0 max-w-none"
		style="width: {100 / cw}%; transform: translate({-cx * 100}%, {-cy * 100}%);"
		onload={(e) => {
			const img = e.currentTarget as HTMLImageElement;
			size = [img.naturalWidth, img.naturalHeight];
		}}
	/>
</a>
