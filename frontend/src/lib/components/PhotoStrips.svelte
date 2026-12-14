<script lang="ts">
	import { api, client, mediaUrl } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { clamp, evenLines, pointIn, type Photo } from '#lib/photos.ts';
	import Alert from './Alert.svelte';

	let {
		libraryId,
		photo,
		shelves,
		onsaved,
		oncancel
	}: {
		libraryId: string;
		photo: Photo;
		/** Shelves of the bookcase from top to bottom. */
		shelves: { id: string; name: string }[];
		onsaved: (photo: Photo) => void;
		oncancel: () => void;
	} = $props();

	const MIN_GAP = 0.02;

	/** Boundaries between shelves: shelf i lies between lines i and i + 1. */
	function initial(): number[] {
		const bounds = shelves.map((s) => photo.shelf_bounds[s.id]);
		if (bounds.length && bounds.every((b) => b && b.length === 2)) {
			return [...bounds.map((b) => b![0]!), bounds.at(-1)![1]!];
		}
		return evenLines(shelves.length);
	}
	// svelte-ignore state_referenced_locally
	let lines = $state<number[]>(initial());
	let busy = $state(false);
	let error = $state('');
	let area = $state<HTMLElement>();
	let dragging = $state<number | null>(null);

	function set(i: number, y: number) {
		const lo = i === 0 ? 0 : lines[i - 1]! + MIN_GAP;
		const hi = i === lines.length - 1 ? 1 : lines[i + 1]! - MIN_GAP;
		lines[i] = clamp(y, lo, hi);
	}
	function move(e: PointerEvent) {
		if (dragging === null || !area) return;
		set(dragging, pointIn(area, e)[1]);
	}
	function key(i: number, e: KeyboardEvent) {
		const step = e.shiftKey ? 0.05 : 0.005;
		const d = e.key === 'ArrowUp' ? -step : e.key === 'ArrowDown' ? step : 0;
		if (!d) return;
		e.preventDefault();
		set(i, lines[i]! + d);
	}
	const label = (i: number) =>
		i === 0
			? m.strip_top({ shelf: shelves[0]!.name })
			: i === lines.length - 1
				? m.strip_bottom({ shelf: shelves.at(-1)!.name })
				: m.strip_between({ above: shelves[i - 1]!.name, below: shelves[i]!.name });

	async function save() {
		busy = true;
		error = '';
		const round = (v: number) => Math.round(v * 10000) / 10000;
		try {
			const out = await api(
				client.PATCH('/api/v1/libraries/{library_id}/shelf-photos/{entity_id}', {
					params: { path: { library_id: libraryId, entity_id: photo.id } },
					body: {
						version: photo.version,
						shelf_bounds: Object.fromEntries(
							shelves.map((s, i) => [s.id, [round(lines[i]!), round(lines[i + 1]!)]])
						)
					}
				})
			);
			// the generic route returns the record without the image size
			onsaved({ ...photo, version: out.version, shelf_bounds: out.shelf_bounds ?? {} });
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<div class="flex flex-col gap-3">
	{#if error}<Alert>{error}</Alert>{/if}
	<p class="text-body-md text-on-surface-variant">{m.strips_hint()}</p>
	<div
		bind:this={area}
		class="relative mx-auto w-fit touch-none select-none"
		onpointermove={move}
		onpointerup={() => (dragging = null)}
		onpointercancel={() => (dragging = null)}
		role="presentation"
	>
		<img
			src={mediaUrl(libraryId, photo.media_id, '1600')}
			alt={m.photo_straightened()}
			draggable="false"
			class="block max-h-[58dvh] max-w-full rounded-md"
		/>
		{#each shelves as s, i (s.id)}
			<div
				class="pointer-events-none absolute inset-x-0 flex items-center justify-center {i % 2
					? 'bg-primary/15'
					: 'bg-accent/15'}"
				style="top: {lines[i]! * 100}%; height: {(lines[i + 1]! - lines[i]!) * 100}%"
			>
				<span class="rounded-sm bg-surface/85 px-1.5 text-label-md text-on-surface">{s.name}</span>
			</div>
		{/each}
		{#each lines as y, i (i)}
			<div
				class="absolute inset-x-0 h-0 border-t-2 border-dashed border-accent"
				style="top: {y * 100}%"
			>
				<button
					type="button"
					role="slider"
					aria-orientation="vertical"
					aria-valuemin={0}
					aria-valuemax={100}
					aria-valuenow={Math.round(y * 100)}
					aria-label={label(i)}
					aria-describedby="strip-keys"
					class="absolute right-1 h-6 w-10 -translate-y-1/2 cursor-ns-resize touch-none rounded-full border-2 border-accent bg-surface shadow-pop focus-visible:outline-3 focus-visible:outline-primary-deep"
					onpointerdown={(e) => {
						e.currentTarget.setPointerCapture(e.pointerId);
						dragging = i;
					}}
					onpointermove={move}
					onpointerup={() => (dragging = null)}
					onkeydown={(e) => key(i, e)}
				>
					<span class="sr-only">{label(i)}</span>
				</button>
			</div>
		{/each}
	</div>
	<p id="strip-keys" class="text-body-sm text-on-surface-variant">{m.strip_keys()}</p>
	<div class="flex flex-wrap justify-end gap-2">
		<button type="button" class="btn-ghost" onclick={oncancel}>{m.cancel()}</button>
		<button type="button" class="btn-outline" onclick={() => (lines = evenLines(shelves.length))}>
			{m.strips_even()}
		</button>
		<button type="button" class="btn-primary" disabled={busy} onclick={save}>{m.save()}</button>
	</div>
</div>
