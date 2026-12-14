<script lang="ts">
	import { mediaUrl } from '../api/client.ts';
	import Flower from './Flower.svelte';

	let {
		libraryId,
		coverId,
		title,
		size = '400',
		eager = false,
		class: klass = ''
	}: {
		libraryId: string;
		coverId: string | null | undefined;
		title: string;
		size?: '200' | '400' | 'full';
		/** load at once (the print view), not when scrolled into view */
		eager?: boolean;
		class?: string;
	} = $props();

	let failed = $state(false);
	// A calm tint picked from the title, so placeholders are not all identical.
	const tints = [
		'bg-primary-tint',
		'bg-surface-container',
		'bg-violet-container',
		'bg-success-container',
		'bg-warning-container'
	];
	const tint = $derived(tints[[...title].reduce((a, c) => a + c.charCodeAt(0), 0) % tints.length]);
</script>

<div class="@container relative aspect-[2/3] overflow-hidden rounded-cover shadow-cover {klass}">
	{#if coverId && !failed}
		<img
			src={mediaUrl(libraryId, coverId, size)}
			alt=""
			loading={eager ? 'eager' : 'lazy'}
			decoding="async"
			class="size-full object-cover"
			onerror={() => (failed = true)}
		/>
	{:else}
		<div
			class="flex size-full flex-col justify-between p-3 @max-[5rem]:items-center @max-[5rem]:justify-center @max-[5rem]:p-1 {tint}"
		>
			<span
				class="line-clamp-4 font-headline text-title-md break-words text-on-surface @max-[5rem]:hidden"
			>
				{title}
			</span>
			<Flower size={20} tone="soft" class="self-end @max-[5rem]:self-center" />
		</div>
	{/if}
</div>
