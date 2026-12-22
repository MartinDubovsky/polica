<script lang="ts">
	import Minus from '@lucide/svelte/icons/minus';
	import Plus from '@lucide/svelte/icons/plus';
	import { m } from '#lib/paraglide/messages.js';
	import {
		LINES,
		reader,
		setReader,
		SIZE,
		type ReaderSettings
	} from '#lib/reader/settings.svelte.ts';
	import Segmented from '#lib/components/Segmented.svelte';

	/** How the book looks: paper, letters, spacing, pages or one long column. */
	let {
		fixed,
		pdf,
		onzoom
	}: { fixed: boolean; pdf: boolean; onzoom?: ((step: 1 | -1) => void) | undefined } = $props();

	const papers: { value: ReaderSettings['paper']; label: string; class: string }[] = [
		{ value: 'auto', label: m.reader_paper_auto(), class: '' },
		{ value: 'light', label: m.reader_paper_light(), class: '' },
		{ value: 'sepia', label: m.reader_paper_sepia(), class: '' },
		{ value: 'dark', label: m.reader_paper_dark(), class: '' },
		{ value: 'black', label: m.reader_paper_black(), class: '' }
	];
	const line = $derived(
		LINES.reduce((a, b) => (Math.abs(b - reader.line) < Math.abs(a - reader.line) ? b : a))
	);
	const resize = (d: number) =>
		setReader({ size: Math.min(SIZE.max, Math.max(SIZE.min, reader.size + d * SIZE.step)) });
</script>

<div class="flex flex-col gap-5 px-5 pb-6">
	<div class="flex justify-between gap-1" role="group" aria-label={m.reader_paper()}>
		{#each papers as p (p.value)}
			<button
				type="button"
				class="flex min-w-0 flex-1 flex-col items-center gap-1.5 rounded-md py-1.5 text-body-sm text-on-surface-variant"
				aria-pressed={reader.paper === p.value}
				onclick={() => setReader({ paper: p.value })}
			>
				<!-- a sample of the paper, in its own colours -->
				<span
					class="flex size-11 items-center justify-center rounded-full border-2 bg-surface font-headline text-title-md text-on-surface {reader.paper ===
					p.value
						? 'border-primary-deep'
						: 'border-outline-variant'}"
					data-theme={p.value === 'auto' ? undefined : p.value}
				>
					{p.value === 'auto' ? 'A/a' : 'Aa'}
				</span>
				<span class={reader.paper === p.value ? 'font-semibold text-on-surface' : ''}>
					{p.label}
				</span>
			</button>
		{/each}
	</div>

	{#if !fixed}
		<div class="flex items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_size()}</span>
			<div class="flex items-center gap-1">
				<button
					class="btn-outline w-14 px-0"
					aria-label={m.reader_smaller()}
					disabled={reader.size <= SIZE.min}
					onclick={() => resize(-1)}
				>
					<span class="text-body-md">A</span>
				</button>
				<span class="w-14 text-center text-body-md tabular-nums" aria-live="polite">
					{reader.size} %
				</span>
				<button
					class="btn-outline w-14 px-0"
					aria-label={m.reader_larger()}
					disabled={reader.size >= SIZE.max}
					onclick={() => resize(1)}
				>
					<span class="text-headline-md">A</span>
				</button>
			</div>
		</div>
		<div class="flex flex-wrap items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_font()}</span>
			<Segmented
				label={m.reader_font()}
				value={reader.font}
				options={[
					{ value: 'book', label: m.reader_font_book() },
					{ value: 'serif', label: m.reader_font_serif() },
					{ value: 'sans', label: m.reader_font_sans() }
				]}
				onchange={(font) => setReader({ font })}
			/>
		</div>
		<div class="flex flex-wrap items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_lines()}</span>
			<Segmented
				label={m.reader_lines()}
				value={String(line)}
				options={LINES.map((value, i) => ({
					value: String(value),
					label: [m.reader_lines_tight(), m.reader_lines_normal(), m.reader_lines_loose()][i]!
				}))}
				onchange={(v) => setReader({ line: Number(v) })}
			/>
		</div>
		<div class="flex flex-wrap items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_margins()}</span>
			<Segmented
				label={m.reader_margins()}
				value={reader.margin}
				options={[
					{ value: 'narrow', label: m.reader_margins_narrow() },
					{ value: 'normal', label: m.reader_margins_normal() },
					{ value: 'wide', label: m.reader_margins_wide() }
				]}
				onchange={(margin) => setReader({ margin })}
			/>
		</div>
	{/if}
	{#if onzoom}
		<div class="flex items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_zoom()}</span>
			<div class="flex gap-1">
				<button
					class="btn-outline w-14 px-0"
					aria-label={m.reader_zoom_out()}
					onclick={() => onzoom(-1)}
				>
					<Minus size={18} />
				</button>
				<button
					class="btn-outline w-14 px-0"
					aria-label={m.reader_zoom_in()}
					onclick={() => onzoom(1)}
				>
					<Plus size={18} />
				</button>
			</div>
		</div>
	{/if}
	{#if pdf || !fixed}
		<div class="flex flex-wrap items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_flow()}</span>
			<Segmented
				label={m.reader_flow()}
				value={pdf ? reader.pdfFlow : reader.flow}
				options={[
					{ value: 'paginated', label: m.reader_flow_pages() },
					{ value: 'scrolled', label: m.reader_flow_scroll() }
				]}
				onchange={(v) => setReader(pdf ? { pdfFlow: v } : { flow: v })}
			/>
		</div>
	{/if}
	{#if !fixed}
		<label class="flex min-h-10 items-center justify-between gap-3">
			<span class="text-label-lg">{m.reader_justify()}</span>
			<input
				type="checkbox"
				class="size-5 accent-primary-deep"
				checked={reader.justify}
				onchange={(e) => setReader({ justify: e.currentTarget.checked })}
			/>
		</label>
	{/if}
</div>
