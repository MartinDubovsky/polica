<script lang="ts">
	import { formatNumber } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	export type BarRow = { label: string; count: number; href?: string };

	/** Ranked horizontal bars: name on the left, the number at the right, one hue. */
	let { rows }: { rows: BarRow[] } = $props();

	const max = $derived(Math.max(1, ...rows.map((r) => r.count)));
</script>

{#if rows.length === 0}
	<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
{:else}
	<ul class="space-y-2.5">
		{#each rows as row, i (i)}
			<li>
				<div class="flex items-baseline justify-between gap-3 text-body-sm">
					<span class="min-w-0 truncate text-on-surface">
						{#if row.href}
							<a href={row.href} class="hover:underline">{row.label}</a>
						{:else}
							{row.label}
						{/if}
					</span>
					<span class="shrink-0 text-on-surface-variant tabular-nums">
						{formatNumber(row.count)}
					</span>
				</div>
				<div
					class="chart-swatch mt-1 h-2 rounded-r-[4px] bg-chart-1"
					style="width: {Math.max(1, (row.count / max) * 100)}%"
					aria-hidden="true"
				></div>
			</li>
		{/each}
	</ul>
{/if}
