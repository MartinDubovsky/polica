<script lang="ts" generics="T extends string">
	import type { Component } from 'svelte';

	type Option = {
		value: T;
		label: string;
		icon?: Component<{ size?: number; 'aria-hidden'?: boolean | 'true' }>;
		/** Show only the icon; the label is still read out and shown as a tooltip. */
		iconOnly?: boolean;
		disabled?: boolean;
	};

	/**
	 * A row of mutually exclusive choices (tabs or a toggle group). The selected
	 * one sits on a thumb that slides between them. Outer and inner corners are
	 * concentric: both fully rounded, the padding is the gap between them.
	 */
	let {
		options,
		value,
		onchange,
		label,
		tabs = false,
		size = 'md',
		class: cls = ''
	}: {
		options: Option[];
		value: T;
		onchange: (value: T) => void;
		label: string;
		/** role="tablist" with tabs; otherwise a group of toggle buttons */
		tabs?: boolean;
		size?: 'sm' | 'md';
		class?: string;
	} = $props();

	let root: HTMLDivElement | undefined = $state();
	let thumb = $state<{ x: number; w: number } | null>(null);
	let animate = $state(false);

	function measure() {
		const el = root?.querySelector<HTMLElement>('[data-selected="true"]');
		thumb = el ? { x: el.offsetLeft, w: el.offsetWidth } : null;
	}

	$effect(() => {
		void value;
		void options.length;
		measure();
	});

	$effect(() => {
		if (!root) return;
		const ro = new ResizeObserver(() => measure());
		ro.observe(root);
		// the first position is placed without sliding in from the side
		const id = requestAnimationFrame(() => (animate = true));
		return () => {
			ro.disconnect();
			cancelAnimationFrame(id);
		};
	});

	function keydown(e: KeyboardEvent) {
		if (!tabs || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
		e.preventDefault();
		const enabled = options.filter((o) => !o.disabled);
		const i = enabled.findIndex((o) => o.value === value);
		const next =
			e.key === 'Home'
				? enabled[0]
				: e.key === 'End'
					? enabled[enabled.length - 1]
					: enabled[(i + (e.key === 'ArrowRight' ? 1 : -1) + enabled.length) % enabled.length];
		if (next) {
			onchange(next.value);
			requestAnimationFrame(() =>
				root?.querySelector<HTMLElement>('[data-selected="true"]')?.focus()
			);
		}
	}
</script>

<div
	bind:this={root}
	class="relative inline-flex shrink-0 items-center rounded-full border border-outline-variant bg-surface p-[3px] {cls}"
	role={tabs ? 'tablist' : 'group'}
	aria-label={label}
	tabindex="-1"
	onkeydown={keydown}
>
	{#if thumb}
		<span
			class="pointer-events-none absolute top-[3px] bottom-[3px] left-0 rounded-full bg-primary-tint {animate
				? 'transition-[transform,width] duration-250 ease-gentle'
				: ''}"
			style="width: {thumb.w}px; transform: translateX({thumb.x}px)"
			aria-hidden="true"
		></span>
	{/if}
	{#each options as o (o.value)}
		{@const selected = o.value === value}
		{@const Icon = o.icon}
		<button
			type="button"
			role={tabs ? 'tab' : undefined}
			aria-selected={tabs ? selected : undefined}
			aria-pressed={tabs ? undefined : selected}
			aria-label={o.iconOnly ? o.label : undefined}
			title={o.iconOnly ? o.label : undefined}
			tabindex={tabs && !selected ? -1 : 0}
			data-selected={selected}
			disabled={o.disabled}
			class="relative inline-flex items-center justify-center gap-1.5 rounded-full whitespace-nowrap transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50 {size ===
			'sm'
				? 'min-h-7 text-label-md pointer-coarse:min-h-9'
				: 'min-h-8 text-label-lg pointer-coarse:min-h-9'} {o.iconOnly
				? size === 'sm'
					? 'w-7 pointer-coarse:w-9'
					: 'w-8 pointer-coarse:w-9'
				: 'px-3'} {selected
				? 'text-on-primary-tint'
				: 'text-on-surface-variant hover:text-on-surface'}"
			onclick={() => !selected && onchange(o.value)}
		>
			{#if Icon}<Icon size={o.iconOnly ? 18 : 16} aria-hidden="true" />{/if}
			{#if !o.iconOnly}{o.label}{/if}
		</button>
	{/each}
</div>
