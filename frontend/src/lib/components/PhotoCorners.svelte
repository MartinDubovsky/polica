<script lang="ts">
	import { api, client, mediaUrl } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { clamp, pointIn, type Photo, type Point } from '#lib/photos.ts';
	import Alert from './Alert.svelte';

	let {
		libraryId,
		photo,
		onsaved,
		oncancel
	}: {
		libraryId: string;
		photo: Photo;
		onsaved: (photo: Photo) => void;
		oncancel: () => void;
	} = $props();

	const INSET: Point[] = [
		[0.08, 0.06],
		[0.92, 0.06],
		[0.92, 0.94],
		[0.08, 0.94]
	];
	// svelte-ignore state_referenced_locally
	let corners = $state<Point[]>(
		(photo.corners as Point[] | null)?.map((c) => [c[0], c[1]] as Point) ?? INSET.map((c) => [...c])
	);
	// svelte-ignore state_referenced_locally
	let enhanced = $state(photo.enhanced);
	let busy = $state(false);
	let error = $state('');
	let area = $state<HTMLElement>();
	let dragging = $state<number | null>(null);

	const names = [
		m.corner_top_left,
		m.corner_top_right,
		m.corner_bottom_right,
		m.corner_bottom_left
	];
	const pct = (v: number) => `${(v * 100).toFixed(2)}`;
	const polygon = $derived(corners.map(([x, y]) => `${pct(x)},${pct(y)}`).join(' '));

	function move(e: PointerEvent) {
		if (dragging === null || !area) return;
		corners[dragging] = pointIn(area, e);
	}
	function key(i: number, e: KeyboardEvent) {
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
		const [x, y] = corners[i]!;
		corners[i] = [clamp(x + delta[0]), clamp(y + delta[1])];
	}

	async function save(whole = false) {
		busy = true;
		error = '';
		try {
			const out = await api(
				client.POST('/api/v1/libraries/{library_id}/shelf-photos/{photo_id}/straighten', {
					params: { path: { library_id: libraryId, photo_id: photo.id } },
					body: {
						corners: whole ? null : corners.map(([x, y]) => [x, y] as [number, number]),
						enhanced,
						version: photo.version
					}
				})
			);
			onsaved(out);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<div class="flex flex-col gap-3">
	{#if error}<Alert>{error}</Alert>{/if}
	<p class="text-body-md text-on-surface-variant">{m.straighten_hint()}</p>
	<div
		bind:this={area}
		class="relative mx-auto w-fit touch-none select-none"
		onpointermove={move}
		onpointerup={() => (dragging = null)}
		onpointercancel={() => (dragging = null)}
		role="presentation"
	>
		<img
			src={mediaUrl(libraryId, photo.original_id, '1600')}
			alt={m.photo_original()}
			draggable="false"
			class="block max-h-[58dvh] max-w-full rounded-md"
		/>
		<svg
			class="pointer-events-none absolute inset-0 size-full"
			viewBox="0 0 100 100"
			preserveAspectRatio="none"
			aria-hidden="true"
		>
			<path
				d="M0,0 H100 V100 H0 Z M{polygon.replaceAll(' ', ' L')} Z"
				fill-rule="evenodd"
				class="fill-on-surface/45"
			/>
			<polygon
				points={polygon}
				class="fill-none stroke-accent"
				stroke-width="2"
				vector-effect="non-scaling-stroke"
			/>
		</svg>
		{#each corners as [x, y], i (i)}
			<button
				type="button"
				class="absolute size-9 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none rounded-full border-[3px] border-accent bg-surface/40 shadow-pop focus-visible:outline-3 focus-visible:outline-primary-deep {dragging ===
				i
					? 'cursor-grabbing'
					: ''}"
				style="left: {x * 100}%; top: {y * 100}%"
				aria-label={names[i]!()}
				aria-describedby="corner-keys"
				onpointerdown={(e) => {
					e.currentTarget.setPointerCapture(e.pointerId);
					dragging = i;
				}}
				onpointermove={move}
				onpointerup={() => (dragging = null)}
				onkeydown={(e) => key(i, e)}
			></button>
		{/each}
	</div>
	<p id="corner-keys" class="text-body-sm text-on-surface-variant">{m.corner_keys()}</p>
	<label class="flex items-center gap-2 text-body-lg">
		<input type="checkbox" class="size-4 accent-primary-deep" bind:checked={enhanced} />
		{m.photo_enhance()}
	</label>
	<div class="flex flex-wrap justify-end gap-2">
		<button type="button" class="btn-ghost" onclick={oncancel}>{m.cancel()}</button>
		<button type="button" class="btn-outline" disabled={busy} onclick={() => save(true)}>
			{m.photo_whole()}
		</button>
		<button type="button" class="btn-primary" disabled={busy} onclick={() => save()}>
			{m.straighten()}
		</button>
	</div>
</div>
