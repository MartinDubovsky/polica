<script lang="ts">
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import { api, client } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { clamp, pointIn, type Point } from '#lib/photos.ts';
	import Alert from './Alert.svelte';
	import Modal from './Modal.svelte';

	/**
	 * Cuts a book cover out of a photo and uploads it. The four corners are marked
	 * before upload, so a cover photographed at an angle is straightened by the server.
	 */
	let {
		libraryId,
		open = $bindable(false),
		onuse
	}: {
		libraryId: string;
		open?: boolean;
		/** the uploaded cover; the dialog waits for it and shows its error */
		onuse: (mediaId: string) => void | Promise<void>;
	} = $props();

	const FULL: Point[] = [
		[0, 0],
		[1, 0],
		[1, 1],
		[0, 1]
	];
	const INSET: Point[] = [
		[0.12, 0.08],
		[0.88, 0.08],
		[0.88, 0.92],
		[0.12, 0.92]
	];
	const names = [
		m.corner_top_left,
		m.corner_top_right,
		m.corner_bottom_right,
		m.corner_bottom_left
	];

	let pending = $state<{ blob: Blob; url: string } | null>(null);
	let corners = $state<Point[]>(FULL.map((c) => [...c] as Point));
	let dragging = $state<number | null>(null);
	let area = $state<HTMLElement>();
	let busy = $state(false);
	let error = $state('');

	const pct = (v: number) => (v * 100).toFixed(2);
	const polygon = $derived(corners.map(([x, y]) => `${pct(x)},${pct(y)}`).join(' '));

	/** Phone photos are large: send at most 2400 px (enough for a cover), upright. */
	async function shrink(file: File): Promise<Blob> {
		if (file.size < 1_500_000) return file;
		try {
			const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
			const s = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
			const canvas = document.createElement('canvas');
			canvas.width = Math.round(bmp.width * s);
			canvas.height = Math.round(bmp.height * s);
			canvas.getContext('2d')!.drawImage(bmp, 0, 0, canvas.width, canvas.height);
			bmp.close();
			return await new Promise<Blob>((ok) =>
				canvas.toBlob((b) => ok(b ?? file), 'image/jpeg', 0.9)
			);
		} catch {
			return file;
		}
	}

	/** Opens the dialog with this image; returns a message when it is not one. */
	export async function choose(
		file: File | null | undefined,
		photo: boolean
	): Promise<string | null> {
		error = '';
		if (!file) return null;
		if (!file.type.startsWith('image/')) return m.cover_not_image();
		const blob = await shrink(file);
		if (pending) URL.revokeObjectURL(pending.url);
		pending = { blob, url: URL.createObjectURL(blob) };
		// a camera photo has the table around the book; an image usually is the cover
		corners = (photo ? INSET : FULL).map((c) => [...c] as Point);
		open = true;
		return null;
	}

	function close() {
		open = false;
		if (pending) URL.revokeObjectURL(pending.url);
		pending = null;
	}

	async function use(whole: boolean) {
		if (!pending) return;
		busy = true;
		error = '';
		try {
			const form = new FormData();
			form.append('file', pending.blob, 'cover.jpg');
			const marked = corners.some((c, i) => c[0] !== FULL[i]![0] || c[1] !== FULL[i]![1]);
			if (!whole && marked) form.append('corners', JSON.stringify(corners));
			const media = await api(
				client.POST('/api/v1/libraries/{library_id}/media', {
					params: { path: { library_id: libraryId }, query: { kind: 'cover' } },
					body: form as never,
					bodySerializer: (b) => b as unknown as FormData
				})
			);
			await onuse(media.id);
			close();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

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
</script>

<Modal
	bind:open={() => open, (v) => (v ? (open = true) : close())}
	title={m.cover_crop_title()}
	description={m.cover_crop_hint()}
	wide
>
	<div class="flex flex-col gap-3">
		{#if error}<Alert>{error}</Alert>{/if}
		{#if pending}
			<div
				bind:this={area}
				class="relative mx-auto w-fit touch-none select-none"
				onpointermove={move}
				onpointerup={() => (dragging = null)}
				onpointercancel={() => (dragging = null)}
				role="presentation"
			>
				<img
					src={pending.url}
					alt=""
					draggable="false"
					class="block max-h-[56dvh] max-w-full rounded-md"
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
						aria-describedby="cover-corner-keys"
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
			<p id="cover-corner-keys" class="text-body-sm text-on-surface-variant">
				{m.corner_keys()}
			</p>
		{/if}
	</div>
	{#snippet footer()}
		<button type="button" class="btn-ghost mr-auto" onclick={close}>{m.cancel()}</button>
		<button type="button" class="btn-outline" disabled={busy} onclick={() => use(true)}>
			{m.cover_whole()}
		</button>
		<button type="button" class="btn-primary" disabled={busy} onclick={() => use(false)}>
			{#if busy}<LoaderCircle size={18} class="animate-spin" aria-hidden="true" />{/if}
			{m.cover_use()}
		</button>
	{/snippet}
</Modal>
