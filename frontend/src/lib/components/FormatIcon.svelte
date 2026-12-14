<script lang="ts">
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Headphones from '@lucide/svelte/icons/headphones';
	import Newspaper from '@lucide/svelte/icons/newspaper';
	import TabletSmartphone from '@lucide/svelte/icons/tablet-smartphone';
	import Image from '@lucide/svelte/icons/image';
	import { formatLabel } from '#lib/i18n.ts';

	let { format, size = 14 }: { format: string; size?: number } = $props();
	const Icon = $derived(
		format === 'ebook'
			? TabletSmartphone
			: format === 'audiobook'
				? Headphones
				: format === 'magazine'
					? Newspaper
					: format === 'comic'
						? Image
						: BookOpen
	);
</script>

<span title={formatLabel(format)} class="inline-flex">
	<Icon {size} aria-hidden="true" />
	<span class="sr-only">{formatLabel(format)}</span>
</span>
