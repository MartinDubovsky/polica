<script lang="ts">
	import { formatNumber } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	export type ColumnSeries = { label: string; color: number; values: number[] };

	/**
	 * Columns over ordered categories (years, months…), stacked when there are more
	 * series. Values show on hover (or tap) and in the table under the chart; two or
	 * more series get a legend. ``color`` is the chart slot 1–8 of a series.
	 */
	let {
		categories,
		axis = categories,
		series,
		label,
		height = 180
	}: {
		categories: string[];
		axis?: string[];
		series: ColumnSeries[];
		label: string;
		height?: number;
	} = $props();

	const LEFT = 36;
	const BOTTOM = 22;
	const TOP = 8;
	let width = $state(0);
	let active = $state<number | null>(null);

	const totals = $derived(
		categories.map((_, i) => series.reduce((s, x) => s + (x.values[i] ?? 0), 0))
	);
	// a clean top: 1, 2, 5 × 10ⁿ so the middle tick is a round number too
	const top = $derived.by(() => {
		const max = Math.max(1, ...totals);
		const p = 10 ** Math.floor(Math.log10(max));
		return ([1, 2, 5, 10].map((k) => k * p).find((v) => v >= max) ?? 10 * p) as number;
	});
	const ticks = $derived(Number.isInteger(top / 2) ? [0, top / 2, top] : [0, top]);
	const plotW = $derived(Math.max(0, width - LEFT));
	const plotH = $derived(height - BOTTOM - TOP);
	const band = $derived(categories.length ? plotW / categories.length : 0);
	const barW = $derived(Math.max(2, Math.min(24, band * 0.7)));
	const y = (v: number) => TOP + plotH - (v / top) * plotH;
	// show every k-th axis label so they never collide
	const every = $derived(Math.max(1, Math.ceil(categories.length / Math.max(1, plotW / 44))));

	/** A column segment; the top one of a stack gets a 4px rounded end. */
	function segment(x: number, y0: number, y1: number, rounded: boolean): string {
		const h = y0 - y1;
		const r = rounded ? Math.min(4, h, barW / 2) : 0;
		return `M${x},${y0}V${y1 + r}${r ? `Q${x},${y1} ${x + r},${y1}` : ''}H${x + barW - r}${
			r ? `Q${x + barW},${y1} ${x + barW},${y1 + r}` : ''
		}V${y0}Z`;
	}

	type Seg = { d: string; color: number };
	const columns = $derived(
		categories.map((_, i) => {
			const x = LEFT + i * band + (band - barW) / 2;
			const segs: Seg[] = [];
			let acc = 0;
			const visible = series.filter((s) => (s.values[i] ?? 0) > 0);
			visible.forEach((s, k) => {
				const v = s.values[i] ?? 0;
				// a 2px surface gap between stacked segments
				const y0 = y(acc) - (k > 0 ? 2 : 0);
				acc += v;
				const y1 = y(acc);
				if (y0 - y1 > 0.5)
					segs.push({ d: segment(x, y0, y1, k === visible.length - 1), color: s.color });
			});
			return segs;
		})
	);
</script>

{#if series.length > 1}
	<ul class="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-body-sm text-on-surface-variant">
		{#each series as s (s.label)}
			<li class="flex items-center gap-1.5">
				<span
					class="chart-swatch size-2.5 rounded-full"
					style="background: var(--c-chart-{s.color})"
					aria-hidden="true"
				></span>{s.label}
			</li>
		{/each}
	</ul>
{/if}

<div class="relative" bind:clientWidth={width}>
	{#if width > 0}
		<svg {width} {height} role="img" aria-label={label} class="block overflow-visible">
			{#each ticks as t (t)}
				<line
					x1={LEFT}
					x2={width}
					y1={y(t)}
					y2={y(t)}
					stroke="var(--c-chart-grid)"
					stroke-width="1"
				/>
				<text
					x={LEFT - 6}
					y={y(t)}
					text-anchor="end"
					dominant-baseline="middle"
					class="fill-on-surface-variant text-label-sm tabular-nums"
				>
					{formatNumber(t)}
				</text>
			{/each}
			{#each columns as segs, i (i)}
				{#each segs as s, k (k)}
					<path d={s.d} fill="var(--c-chart-{s.color})" />
				{/each}
				{#if i % every === 0}
					<text
						x={LEFT + i * band + band / 2}
						y={height - 6}
						text-anchor="middle"
						class="fill-on-surface-variant text-label-sm"
					>
						{axis[i]}
					</text>
				{/if}
				<!-- hover target: the whole band, taller than the mark -->
				<rect
					x={LEFT + i * band}
					y={TOP}
					width={band}
					height={plotH}
					fill={active === i ? 'var(--c-chart-grid)' : 'transparent'}
					fill-opacity="0.5"
					role="presentation"
					onpointerenter={() => (active = i)}
					onpointerleave={() => (active = null)}
					onpointerdown={() => (active = i)}
				/>
			{/each}
		</svg>
		{#if active !== null}
			{@const i = active}
			<div
				class="pointer-events-none absolute z-10 min-w-28 rounded-lg border border-outline-variant bg-surface px-3 py-2 text-body-sm text-on-surface shadow-pop"
				style="left: {Math.min(
					Math.max(LEFT + i * band + band / 2, 70),
					width - 70
				)}px; top: 0; transform: translate(-50%, -100%);"
			>
				<p class="font-semibold">{categories[i]}</p>
				{#each series as s (s.label)}
					{#if series.length === 1 || (s.values[i] ?? 0) > 0 || !totals[i]}
						<p class="flex items-center gap-1.5 tabular-nums">
							{#if series.length > 1}
								<span
									class="size-2 rounded-full"
									style="background: var(--c-chart-{s.color})"
									aria-hidden="true"
								></span>{s.label}:
							{/if}
							{formatNumber(s.values[i] ?? 0)}
						</p>
					{/if}
				{/each}
			</div>
		{/if}
	{/if}
</div>

<details class="mt-2 text-body-sm print:hidden">
	<summary class="cursor-pointer text-on-surface-variant hover:text-on-surface">
		{m.stats_show_table()}
	</summary>
	<div class="mt-2 overflow-x-auto">
		<table class="w-full text-left tabular-nums">
			<thead class="text-on-surface-variant">
				<tr>
					<th class="py-1 pr-3 font-normal"></th>
					{#each series as s (s.label)}
						<th class="py-1 pr-3 text-right font-normal">{s.label}</th>
					{/each}
				</tr>
			</thead>
			<tbody>
				{#each categories as c, i (i)}
					{#if totals[i]}
						<tr class="border-t border-outline-variant">
							<th class="py-1 pr-3 font-normal">{c}</th>
							{#each series as s (s.label)}
								<td class="py-1 pr-3 text-right">{formatNumber(s.values[i] ?? 0)}</td>
							{/each}
						</tr>
					{/if}
				{/each}
			</tbody>
		</table>
	</div>
</details>
