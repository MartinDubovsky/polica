<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import ImageUp from '@lucide/svelte/icons/image-up';
	import { mediaUrl } from '#lib/api/client.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Alert from './Alert.svelte';
	import CoverCrop from './CoverCrop.svelte';
	import Flower from './Flower.svelte';

	/**
	 * A book cover from a photo or an image: the phone camera, a file, drag and
	 * drop or Ctrl+V. The cover is then cut out of the picture (CoverCrop).
	 */
	let {
		libraryId,
		coverId = $bindable(null),
		fallback = null,
		paste = true,
		big = false,
		onchange
	}: {
		libraryId: string;
		coverId?: string | null;
		/** shown while no image of ours is chosen (e.g. a cover from a book database) */
		fallback?: string | null;
		/** take images pasted anywhere on the page (only one cover input per screen) */
		paste?: boolean;
		/** the camera as the main action (adding a book by its cover) */
		big?: boolean;
		onchange?: (mediaId: string) => void;
	} = $props();

	let error = $state('');
	let over = $state(false);
	let cropOpen = $state(false);
	let crop = $state<CoverCrop>();

	async function choose(file: File | null | undefined, photo: boolean) {
		error = (await crop?.choose(file, photo)) ?? '';
	}

	function onpaste(e: ClipboardEvent) {
		if (!paste || cropOpen) return;
		const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith('image/'));
		if (!file) return; // text goes where it was pasted
		e.preventDefault();
		void choose(file, false);
	}

	const src = $derived(coverId ? mediaUrl(libraryId, coverId, '400') : fallback);
</script>

<svelte:window {onpaste} />

<div class="flex flex-col gap-2">
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div
		class="relative aspect-[2/3] w-full overflow-hidden rounded-cover transition-[box-shadow,transform] duration-200 ease-gentle {over
			? 'scale-[1.02] ring-2 ring-primary-deep ring-offset-2 ring-offset-surface'
			: ''}"
		ondragover={(e) => {
			if (!e.dataTransfer?.types.includes('Files')) return;
			e.preventDefault();
			over = true;
		}}
		ondragleave={() => (over = false)}
		ondrop={(e) => {
			e.preventDefault();
			over = false;
			void choose(e.dataTransfer?.files[0], false);
		}}
	>
		{#if src}
			<img {src} alt="" class="size-full object-cover shadow-cover animate-fade" />
		{:else}
			<div
				class="flex size-full flex-col items-center justify-center gap-3 border-2 border-dashed border-outline-variant bg-primary-tint/60 p-3 text-center"
			>
				<Flower size={big ? 48 : 36} tone="soft" />
				<span class="hidden text-body-sm text-on-surface-variant pointer-fine:block">
					{m.cover_drop_hint()}
				</span>
			</div>
		{/if}
		{#if over}
			<div
				class="absolute inset-0 flex items-center justify-center bg-primary-deep/70 p-3 text-center text-label-lg text-on-primary-deep animate-fade"
			>
				{m.cover_drop_here()}
			</div>
		{/if}
	</div>

	<div class="flex flex-wrap gap-2 {big ? 'justify-center' : 'flex-col'}">
		<!-- the camera straight away on phones; a file picker elsewhere -->
		<label
			class="{big
				? 'btn-primary'
				: 'btn-outline px-2 text-label-md'} hidden cursor-pointer pointer-coarse:inline-flex"
		>
			<Camera size={big ? 20 : 16} aria-hidden="true" />{m.cover_take_photo()}
			<input
				type="file"
				accept="image/*"
				capture="environment"
				class="sr-only"
				onchange={(e) => {
					void choose(e.currentTarget.files?.[0], true);
					e.currentTarget.value = '';
				}}
			/>
		</label>
		<label
			class="{big
				? 'btn-outline pointer-fine:btn-primary'
				: 'btn-outline px-2 text-label-md'} cursor-pointer"
		>
			<ImageUp size={big ? 20 : 16} aria-hidden="true" />{m.cover_choose()}
			<input
				type="file"
				accept="image/*"
				class="sr-only"
				onchange={(e) => {
					void choose(e.currentTarget.files?.[0], false);
					e.currentTarget.value = '';
				}}
			/>
		</label>
	</div>
	{#if error && !cropOpen}<Alert>{error}</Alert>{/if}
</div>

<CoverCrop
	bind:this={crop}
	bind:open={cropOpen}
	{libraryId}
	onuse={(id) => {
		coverId = id;
		onchange?.(id);
	}}
/>
