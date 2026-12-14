<script lang="ts">
	import { api, client, mediaUrl } from '#lib/api/client.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { clamp, toPhotoFrame, type Bounds, type SpineBox } from '#lib/photos.ts';

	/** The part of a shelf photo around a proposed spine, with the spine outlined. */
	let {
		libraryId,
		box,
		title
	}: {
		libraryId: string;
		box: SpineBox & { shelf_id?: string | null };
		title: string;
	} = $props();

	let photo = $state<(Bounds & { media_id: string }) | null>(null);
	let size = $state<[number, number] | null>(null);
	let failed = $state(false);

	$effect(() => {
		const id = box.photo_id;
		photo = null;
		failed = false;
		api(
			client.GET('/api/v1/libraries/{library_id}/shelf-photos/{entity_id}', {
				params: { path: { library_id: libraryId, entity_id: id } }
			})
		)
			.then((p) => (photo = { media_id: p.media_id, shelf_bounds: p.shelf_bounds ?? {} }))
			.catch(() => (failed = true));
	});

	const frame = $derived(photo ? toPhotoFrame(box, photo) : null);
	const crop = $derived.by(() => {
		if (!frame) return null;
		const x0 = clamp(frame.x - 2 * frame.w);
		const x1 = clamp(frame.x + 3 * frame.w);
		const y0 = clamp(frame.y - 0.04);
		const y1 = clamp(frame.y + frame.h + 0.04);
		return { x: x0, y: y0, w: Math.max(0.01, x1 - x0), h: Math.max(0.01, y1 - y0) };
	});
</script>

{#if photo && frame && crop && !failed}
	<figure class="mt-3">
		<div
			class="relative h-44 max-w-full overflow-hidden rounded-md border border-outline-variant bg-surface-container"
			style="aspect-ratio: {size ? (crop.w * size[0]) / (crop.h * size[1]) : 1};"
		>
			<img
				src={mediaUrl(libraryId, photo.media_id, '1600')}
				alt={m.spine_on_photo({ title })}
				class="absolute max-w-none"
				style="width: {100 / crop.w}%; left: {(-crop.x / crop.w) * 100}%; top: {(-crop.y / crop.h) *
					100}%;"
				onload={(e) => {
					const img = e.currentTarget as HTMLImageElement;
					size = [img.naturalWidth, img.naturalHeight];
				}}
				onerror={() => (failed = true)}
			/>
			<span
				class="absolute rounded-sm border-2 border-accent shadow-[0_0_0_9999px] shadow-on-surface/35"
				style="left: {((frame.x - crop.x) / crop.w) * 100}%; top: {((frame.y - crop.y) / crop.h) *
					100}%; width: {(frame.w / crop.w) * 100}%; height: {(frame.h / crop.h) * 100}%;"
			></span>
		</div>
		<figcaption class="mt-1 text-body-sm text-on-surface-variant">
			{m.spine_on_photo_caption()}
		</figcaption>
	</figure>
{/if}
