<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';

	/** How far a long operation is (an import), with "1 234 of 20 000" under the bar. */
	let { done, total, label }: { done: number; total: number; label: string } = $props();
	const share = $derived(total > 0 ? Math.min(1, done / total) : 0);
	const number = (n: number) => new Intl.NumberFormat(getLocale()).format(n);
</script>

<div class="flex flex-col gap-1.5">
	<div
		class="h-2 overflow-hidden rounded-full bg-surface-container"
		role="progressbar"
		aria-label={label}
		aria-valuemin={0}
		aria-valuemax={total}
		aria-valuenow={done}
		aria-valuetext={m.progress_of({ done: number(done), total: number(total) })}
	>
		<div
			class="h-full rounded-full bg-primary-deep transition-[width] duration-300 ease-out"
			style:width="{share * 100}%"
		></div>
	</div>
	<p class="flex justify-between text-body-sm text-on-surface-variant tabular-nums">
		<span>{label}</span>
		<span>{m.progress_of({ done: number(done), total: number(total) })}</span>
	</p>
</div>
