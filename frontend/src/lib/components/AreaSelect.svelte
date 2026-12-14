<script lang="ts">
	import { mediaUrl } from '#lib/api/client.ts';
	import type { Crop } from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { clamp, pointIn, type Point } from '#lib/photos.ts';

	/**
	 * Mark a part of a page photo (a paragraph to read with OCR). Drag over the photo
	 * to draw the area, then move its two corners with the pointer or the arrow keys.
	 * ``crop`` is [x, y, w, h] in fractions of the photo; null means the whole page.
	 */
	let {
		libraryId,
		mediaId,
		crop = $bindable(null)
	}: {
		libraryId: string;
		mediaId: string;
		crop?: Crop | null;
	} = $props();

	let area = $state<HTMLElement>();
	// the two opposite corners of the area while it is being drawn or moved
	let drag = $state<{ handle: 0 | 1; a: Point; b: Point } | null>(null);

	const corners = $derived.by((): [Point, Point] | null => {
		if (!crop) return null;
		const [x = 0, y = 0, w = 1, h = 1] = crop;
		return [
			[x, y],
			[x + w, y + h]
		];
	});

	function setFrom(a: Point, b: Point) {
		const x = Math.min(a[0], b[0]);
		const y = Math.min(a[1], b[1]);
		const w = Math.abs(a[0] - b[0]);
		const h = Math.abs(a[1] - b[1]);
		crop = w < 0.01 || h < 0.01 ? null : ([x, y, w, h].map((v) => +v.toFixed(4)) as Crop);
	}

	function start(e: PointerEvent) {
		if (!area || e.button > 0) return;
		const p = pointIn(area, e);
		area.setPointerCapture(e.pointerId);
		drag = { handle: 1, a: p, b: p };
	}
	function startHandle(handle: 0 | 1, e: PointerEvent) {
		if (!corners) return;
		e.stopPropagation();
		(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
		drag = { handle, a: corners[0], b: corners[1] };
	}
	function move(e: PointerEvent) {
		if (!drag || !area) return;
		const p = pointIn(area, e);
		if (drag.handle === 0) drag.a = p;
		else drag.b = p;
		setFrom(drag.a, drag.b);
	}
	function end() {
		drag = null;
	}
	function key(handle: 0 | 1, e: KeyboardEvent) {
		if (!corners) return;
		const step = e.shiftKey ? 0.05 : 0.005;
		const d: Record<string, Point> = {
			ArrowLeft: [-step, 0],
			ArrowRight: [step, 0],
			ArrowUp: [0, -step],
			ArrowDown: [0, step]
		};
		const delta = d[e.key];
		if (!delta) return;
		e.preventDefault();
		const next: [Point, Point] = [corners[0], corners[1]];
		const [x, y] = next[handle];
		next[handle] = [clamp(x + delta[0]), clamp(y + delta[1])];
		setFrom(next[0], next[1]);
	}
	function markAll() {
		crop = [0.05, 0.05, 0.9, 0.9];
	}
</script>

<div class="flex flex-col gap-2">
	<div
		bind:this={area}
		class="relative mx-auto w-fit cursor-crosshair touch-none select-none"
		onpointerdown={start}
		onpointermove={move}
		onpointerup={end}
		onpointercancel={end}
		role="presentation"
	>
		<img
			src={mediaUrl(libraryId, mediaId, '1600')}
			alt={m.page_photo()}
			draggable="false"
			class="block max-h-[50dvh] max-w-full rounded-md"
		/>
		{#if corners}
			{@const [[x0, y0], [x1, y1]] = corners}
			<span
				class="pointer-events-none absolute rounded-sm border-2 border-accent shadow-[0_0_0_9999px] shadow-on-surface/40"
				style="left: {x0 * 100}%; top: {y0 * 100}%; width: {(x1 - x0) * 100}%; height: {(y1 - y0) *
					100}%;"
			></span>
			{#each corners as [x, y], i (i)}
				<button
					type="button"
					class="absolute size-8 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none rounded-full border-[3px] border-accent bg-surface/50 shadow-pop focus-visible:outline-3 focus-visible:outline-primary-deep"
					style="left: {x * 100}%; top: {y * 100}%"
					aria-label={i === 0 ? m.area_corner_start() : m.area_corner_end()}
					aria-describedby="area-keys"
					onpointerdown={(e) => startHandle(i as 0 | 1, e)}
					onpointermove={move}
					onpointerup={end}
					onkeydown={(e) => key(i as 0 | 1, e)}
				></button>
			{/each}
		{/if}
	</div>
	<div class="flex flex-wrap items-center justify-between gap-2">
		<p id="area-keys" class="text-body-sm text-on-surface-variant">
			{crop ? m.area_keys() : m.area_hint()}
		</p>
		{#if crop}
			<button
				type="button"
				class="btn-ghost min-h-8 px-2 text-label-md"
				onclick={() => (crop = null)}
			>
				{m.area_clear()}
			</button>
		{:else}
			<button type="button" class="btn-ghost min-h-8 px-2 text-label-md" onclick={markAll}>
				{m.area_mark()}
			</button>
		{/if}
	</div>
</div>
