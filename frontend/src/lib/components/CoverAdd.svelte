<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import FolderOpen from '@lucide/svelte/icons/folder-open';
	import ImagePlus from '@lucide/svelte/icons/image-plus';
	import Images from '@lucide/svelte/icons/images';
	import { DropdownMenu } from 'bits-ui';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Cover from './Cover.svelte';
	import CoverCrop from './CoverCrop.svelte';

	/** The missing cover of a book: a click adds one from the camera, the gallery or a file. */
	let {
		libraryId,
		edition,
		title,
		onsaved
	}: {
		libraryId: string;
		edition: Schemas['EditionOut'];
		title: string;
		onsaved: () => void | Promise<void>;
	} = $props();

	let crop = $state<CoverCrop>();
	let camera = $state<HTMLInputElement>();
	let gallery = $state<HTMLInputElement>();
	let files = $state<HTMLInputElement>();

	// Our menu is for Android. An iPhone asks "library, camera or file" by itself for
	// any image input, and a computer has only files.
	const apple =
		/iPhone|iPad|iPod/.test(navigator.userAgent) ||
		(navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1);
	const ownMenu = !apple && matchMedia('(pointer: coarse)').matches;

	// the title is written on the empty cover, so it belongs to the button's name too
	const label = $derived(`${m.cover_add()}: ${title}`);

	async function chosen(input: HTMLInputElement, photo: boolean) {
		const file = input.files?.[0];
		input.value = '';
		const problem = await crop?.choose(file, photo);
		if (problem) toast(problem, { tone: 'error' });
	}

	async function save(coverId: string) {
		await api(
			client.PATCH('/api/v1/libraries/{library_id}/editions/{entity_id}', {
				params: { path: { library_id: libraryId, entity_id: edition.id } },
				body: { cover_id: coverId, version: edition.version }
			})
		);
		await onsaved();
		toast(m.cover_saved());
	}
</script>

{#snippet picture()}
	<Cover {libraryId} coverId={null} {title} size="full" />
	<span
		class="absolute bottom-2 left-2 flex size-9 items-center justify-center rounded-full bg-surface/90 text-primary-deep shadow-pop"
	>
		<ImagePlus size={18} aria-hidden="true" />
	</span>
{/snippet}

{#if ownMenu}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger
			class="relative block w-full cursor-pointer rounded-cover text-left"
			aria-label={label}
		>
			{@render picture()}
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content class="menu" sideOffset={4} align="start">
				<DropdownMenu.Item class="menu-item min-h-11" onSelect={() => camera?.click()}>
					<Camera size={18} aria-hidden="true" />{m.cover_take_photo()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item min-h-11" onSelect={() => gallery?.click()}>
					<Images size={18} aria-hidden="true" />{m.cover_from_gallery()}
				</DropdownMenu.Item>
				<DropdownMenu.Item class="menu-item min-h-11" onSelect={() => files?.click()}>
					<FolderOpen size={18} aria-hidden="true" />{m.cover_from_files()}
				</DropdownMenu.Item>
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>
{:else}
	<button
		type="button"
		class="relative block w-full cursor-pointer rounded-cover text-left"
		aria-label={label}
		title={m.cover_add()}
		onclick={() => gallery?.click()}
	>
		{@render picture()}
	</button>
{/if}

<input
	bind:this={camera}
	type="file"
	hidden
	accept="image/*"
	capture="environment"
	aria-label={m.cover_take_photo()}
	onchange={(e) => chosen(e.currentTarget, true)}
/>
<input
	bind:this={gallery}
	type="file"
	hidden
	accept="image/*"
	aria-label={m.cover_from_gallery()}
	onchange={(e) => chosen(e.currentTarget, false)}
/>
<!-- a type besides images makes Android offer the file browser, not only the photo picker -->
<input
	bind:this={files}
	type="file"
	hidden
	accept="image/*,application/octet-stream"
	aria-label={m.cover_from_files()}
	onchange={(e) => chosen(e.currentTarget, false)}
/>

<CoverCrop bind:this={crop} {libraryId} onuse={save} />
