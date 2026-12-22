<script lang="ts" module>
	import type { Component } from 'svelte';

	export type MenuEntry = {
		label: string;
		icon?: Component<{ size?: number; 'aria-hidden'?: boolean | 'true' }>;
		/** a link, or an action */
		href?: string;
		run?: () => void;
		danger?: boolean;
		disabled?: boolean;
	};
</script>

<script lang="ts">
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import { DropdownMenu } from 'bits-ui';
	import { goto } from '$app/navigation';
	import { m } from '#lib/paraglide/messages.js';

	/** The "…" button: rare actions of a page, a card or a row. Falsy entries are left out. */
	let {
		items,
		label = m.more_actions(),
		class: cls = ''
	}: {
		items: (MenuEntry | false | null | undefined)[];
		label?: string;
		class?: string;
	} = $props();

	const shown = $derived(items.filter((i): i is MenuEntry => !!i));
</script>

{#if shown.length}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger class="btn-icon shrink-0 {cls}" aria-label={label} title={label}>
			<Ellipsis size={20} />
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content class="menu" sideOffset={4} align="end">
				{#each shown as item (item.label)}
					{@const Icon = item.icon}
					<DropdownMenu.Item
						class="menu-item pointer-coarse:min-h-11 {item.danger ? 'text-error' : ''}"
						disabled={item.disabled}
						onSelect={() => (item.href ? void goto(item.href) : item.run?.())}
					>
						{#if Icon}<Icon size={18} aria-hidden="true" />{/if}
						{item.label}
					</DropdownMenu.Item>
				{/each}
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>
{/if}
