<script lang="ts">
	import Check from '@lucide/svelte/icons/check';

	/**
	 * Round selection tick for a book. The click event is passed on, so the
	 * caller can tell a plain click from a Shift+click (range).
	 */
	let {
		checked,
		label,
		visible = true,
		onclick,
		class: cls = ''
	}: {
		checked: boolean;
		label: string;
		/** false: only shown on hover/focus of the surrounding .group */
		visible?: boolean;
		onclick: (e: MouseEvent) => void;
		class?: string;
	} = $props();
</script>

<button
	type="button"
	role="checkbox"
	aria-checked={checked}
	aria-label={label}
	title={label}
	class="relative inline-flex size-5 shrink-0 items-center justify-center rounded-full border-[1.5px] transition-[background-color,border-color,opacity,transform] duration-150 ease-gentle before:absolute before:-inset-2.5 before:content-[''] active:scale-90 {checked
		? 'border-primary-deep bg-primary-deep text-on-primary-deep'
		: 'border-outline bg-surface text-transparent hover:border-primary-deep'} {visible || checked
		? 'opacity-100'
		: 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100 pointer-coarse:opacity-0'} {cls}"
	{onclick}
>
	<Check
		size={13}
		strokeWidth={3}
		class="transition-transform duration-200 ease-settle {checked ? 'scale-100' : 'scale-50'}"
		aria-hidden="true"
	/>
</button>
