<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import FileSpreadsheet from '@lucide/svelte/icons/file-spreadsheet';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import MapPinOff from '@lucide/svelte/icons/map-pin-off';
	import Undo from '@lucide/svelte/icons/undo-2';
	import Copy from '@lucide/svelte/icons/copy';
	import { api, client, streamed, type Progress, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import ProgressBar from '#lib/components/ProgressBar.svelte';
	import { errorMessage, FORMATS, formatLabel } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Preview = Schemas['CsvPreviewOut'];
	type Outcome = Schemas['CsvImportOut'];
	type Target = Preview['suggested'][string];
	type Options = {
		encoding: 'auto' | 'utf-8' | 'cp1250' | 'cp1252';
		delimiter: 'auto' | ',' | ';' | '\t' | '|';
		mapping: Record<string, Target>;
		default_format: (typeof FORMATS)[number];
		create_items: boolean;
		duplicates: 'skip' | 'import';
	};

	const TARGETS: [Target, () => string][] = [
		['title', m.field_title],
		['subtitle', m.field_subtitle],
		['authors', m.field_authors],
		['series', m.field_series],
		['series_position', m.field_series_position],
		['first_published_year', m.field_first_published],
		['original_title', m.field_original_title],
		['description', m.field_description],
		['subjects', m.csv_target_subjects],
		['isbn', () => 'ISBN'],
		['publisher', m.field_publisher],
		['published_year', m.field_published_year],
		['language', m.field_language],
		['page_count', m.field_pages],
		['format', m.field_format],
		['shelf', m.field_shelf],
		['acquired_on', m.field_acquired_on],
		['note', m.csv_target_note]
	];
	const targetLabel = (t: string) => TARGETS.find(([k]) => k === t)?.[1]() ?? t;
	// backend field names in row errors → the target they come from
	const FIELD_TARGET: Record<string, Target> = {
		isbn13: 'isbn',
		series_name: 'series',
		subjects: 'subjects',
		page_count: 'page_count',
		first_published_year: 'first_published_year',
		published_year: 'published_year',
		acquired_on: 'acquired_on',
		shelf_id: 'shelf'
	};
	const fieldLabel = (f: string) => targetLabel(FIELD_TARGET[f] ?? f);

	const STEPS = [m.csv_step_file, m.csv_step_columns, m.csv_step_check, m.csv_step_done];

	let file = $state<File | null>(null);
	let preview = $state<Preview | null>(null);
	let check = $state<Outcome | null>(null);
	let done = $state<Outcome | null>(null);
	let busy = $state(false);
	let error = $state('');
	let undone = $state(false);
	let options = $state<Options>({
		encoding: 'auto',
		delimiter: 'auto',
		mapping: {},
		default_format: 'print_book',
		create_items: true,
		duplicates: 'skip'
	});

	const step = $derived(done ? 3 : check ? 2 : preview ? 1 : 0);
	const hasTitle = $derived(Object.values(options.mapping).includes('title'));
	const mapped = $derived(new Set(Object.values(options.mapping)));

	function form(extra: Record<string, string> = {}): FormData {
		const f = new FormData();
		f.append('file', file!);
		f.append('options', JSON.stringify(options));
		for (const [k, v] of Object.entries(extra)) f.append(k, v);
		return f;
	}

	async function loadPreview(keepMapping = false) {
		if (!file) return;
		busy = true;
		error = '';
		try {
			const p = await api(
				client.POST('/api/v1/libraries/{library_id}/import/csv/preview', {
					params: { path: { library_id: lib.id } },
					body: form() as never,
					bodySerializer: (b) => b as unknown as FormData
				})
			);
			if (!keepMapping || p.columns.length !== preview?.columns.length) {
				options.mapping = { ...p.suggested };
			}
			preview = p;
		} catch (e) {
			error = errorMessage(e);
			preview = null;
		} finally {
			busy = false;
		}
	}

	// a big file takes a while: the server reports how many rows are done
	let progress = $state<Progress | null>(null);
	let running = $state<'check' | 'import' | null>(null);

	async function run(dryRun: boolean) {
		busy = true;
		error = '';
		progress = null;
		running = dryRun ? 'check' : 'import';
		try {
			const r = await streamed<Schemas['CsvImportOut']>(
				`/api/v1/libraries/${lib.id}/import/csv`,
				form({ dry_run: String(dryRun) }),
				(p) => (progress = p)
			);
			if (dryRun) check = r;
			else done = r;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
			running = null;
			progress = null;
		}
	}

	async function undo() {
		if (!done?.group_id) return;
		try {
			await api(
				client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
					params: { path: { library_id: lib.id, group_id: done.group_id } }
				})
			);
			undone = true;
			toast(m.csv_undone());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	function restart() {
		file = null;
		preview = check = done = null;
		undone = false;
		error = '';
		options.mapping = {};
	}

	function pick(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		file = input.files?.[0] ?? null;
		check = done = null;
		options.encoding = 'auto';
		options.delimiter = 'auto';
		void loadPreview();
	}

	function setTarget(column: number, target: string) {
		const next = { ...options.mapping };
		// one column per field: the field moves to this column
		for (const [c, t] of Object.entries(next)) if (t === target) delete next[c];
		if (target) next[String(column)] = target as Target;
		else delete next[String(column)];
		options.mapping = next;
		check = null;
	}

	const sample = (column: number) =>
		(preview?.rows ?? [])
			.map((r) => r[column] ?? '')
			.filter(Boolean)
			.slice(0, 3);

	const errorText = (e: Schemas['CsvRowError']) =>
		e.code === 'no_title'
			? m.csv_error_no_title()
			: e.fields.length
				? m.csv_error_invalid({ fields: e.fields.map(fieldLabel).join(', ') })
				: m.csv_error_invalid_any();
</script>

<svelte:head><title>{m.csv_title()} · Polica</title></svelte:head>

{#snippet summary(r: Outcome, final: boolean)}
	<ul class="flex flex-col gap-2 text-body-lg">
		<li class="flex items-center gap-2">
			<CircleCheck size={20} class="text-success" aria-hidden="true" />
			{final ? m.csv_created({ count: r.created }) : m.csv_will_create({ count: r.created })}
		</li>
		{#if r.duplicates}
			<li class="flex items-center gap-2">
				<Copy size={20} class="text-on-surface-variant" aria-hidden="true" />
				{m.csv_duplicates_count({ count: r.duplicates })}
			</li>
		{/if}
		{#if r.unplaced}
			<li class="flex items-center gap-2">
				<MapPinOff size={20} class="text-on-surface-variant" aria-hidden="true" />
				{m.csv_unplaced_count({ count: r.unplaced })}
			</li>
		{/if}
		{#if r.error_count}
			<li class="flex items-center gap-2">
				<CircleAlert size={20} class="text-error" aria-hidden="true" />
				{m.csv_error_count({ count: r.error_count })}
			</li>
		{/if}
	</ul>
	{#if r.errors.length}
		<ul class="mt-3 max-h-72 overflow-auto rounded-md bg-surface-container-low p-3 text-body-sm">
			{#each r.errors as e (e.row)}
				<li class="py-0.5">
					<span class="font-semibold">{m.csv_error_row({ row: e.row })}</span>
					{#if e.title}· {e.title}{/if} – {errorText(e)}
				</li>
			{/each}
			{#if r.error_count > r.errors.length}
				<li class="py-0.5 text-on-surface-variant">
					{m.csv_more_errors({ count: r.error_count - r.errors.length })}
				</li>
			{/if}
		</ul>
	{/if}
{/snippet}

<div class="page max-w-4xl">
	<a
		class="mb-3 inline-flex items-center gap-1 text-label-lg text-on-surface-variant hover:text-on-surface"
		href="/l/{lib.id}/add"
	>
		<ArrowLeft size={16} aria-hidden="true" />{m.add_book()}
	</a>
	<h1 class="mb-2 text-display-sm text-on-surface md:text-display-lg">{m.csv_title()}</h1>
	<p class="mb-5 max-w-prose text-body-md text-on-surface-variant">{m.csv_intro()}</p>

	{#if !canEdit()}
		<Alert>{m.error_forbidden()}</Alert>
	{:else}
		<ol class="mb-6 flex flex-wrap gap-x-5 gap-y-2 text-label-lg" aria-label={m.csv_title()}>
			{#each STEPS as label, i (i)}
				<li
					class="flex items-center gap-2 {i === step
						? 'text-on-surface'
						: 'text-on-surface-variant'}"
					aria-current={i === step ? 'step' : undefined}
				>
					<span
						class="grid size-6 place-items-center rounded-full text-label-md {i < step
							? 'bg-primary-deep text-on-primary-deep'
							: i === step
								? 'bg-primary-tint text-on-primary-tint ring-2 ring-primary'
								: 'bg-surface-container text-on-surface-variant'}"
					>
						{i + 1}
					</span>{label()}
				</li>
			{/each}
		</ol>

		{#if error}<div class="mb-4"><Alert>{error}</Alert></div>{/if}

		{#if done}
			<section class="card p-5">
				{@render summary(done, true)}
				<div class="mt-5 flex flex-wrap gap-2">
					<a class="btn-primary" href="/l/{lib.id}">{m.csv_show_books()}</a>
					{#if done.group_id && !undone}
						<button class="btn-outline" onclick={undo}>
							<Undo size={16} aria-hidden="true" />{m.csv_undo()}
						</button>
					{/if}
					<button class="btn-ghost" onclick={restart}>{m.csv_another()}</button>
				</div>
			</section>
		{:else if check}
			<section class="card p-5">
				{@render summary(check, false)}
				<div class="mt-5 flex flex-wrap gap-2">
					<button class="btn-outline" onclick={() => (check = null)} disabled={busy}>
						<ArrowLeft size={16} aria-hidden="true" />{m.back()}
					</button>
					{#if check.created}
						<button class="btn-primary" onclick={() => run(false)} disabled={busy}>
							{#if busy}<LoaderCircle
									size={16}
									class="animate-spin motion-reduce:animate-none"
									aria-hidden="true"
								/>{m.csv_importing()}{:else}{m.csv_import_button({
									count: check.created
								})}{/if}
						</button>
					{:else}
						<p class="self-center text-body-md text-on-surface-variant">{m.csv_nothing()}</p>
					{/if}
				</div>
				{#if running === 'import' && progress}
					<div class="mt-4 max-w-md">
						<ProgressBar done={progress.done} total={progress.total} label={m.csv_importing()} />
					</div>
				{/if}
			</section>
		{:else}
			<section class="card mb-5 p-5">
				<label class="label" for="csv-file">{m.csv_file()}</label>
				<div class="flex flex-wrap items-center gap-3">
					<input
						id="csv-file"
						type="file"
						accept=".csv,.tsv,.txt,text/csv,text/plain,text/tab-separated-values"
						class="text-body-md file:mr-3 file:btn-outline"
						onchange={pick}
					/>
					{#if busy && !preview}<LoaderCircle
							size={16}
							class="animate-spin motion-reduce:animate-none"
							aria-hidden="true"
						/>{/if}
				</div>
				{#if preview}
					<div class="mt-4 grid gap-4 sm:grid-cols-2">
						<div>
							<label class="label" for="csv-encoding">{m.csv_encoding()}</label>
							<select
								id="csv-encoding"
								class="input"
								bind:value={options.encoding}
								onchange={() => loadPreview(true)}
							>
								<option value="auto">{m.csv_auto()} ({preview.encoding})</option>
								<option value="utf-8">UTF-8</option>
								<option value="cp1250">{m.csv_encoding_cp1250()}</option>
								<option value="cp1252">{m.csv_encoding_cp1252()}</option>
							</select>
						</div>
						<div>
							<label class="label" for="csv-delimiter">{m.export_delimiter()}</label>
							<select
								id="csv-delimiter"
								class="input"
								bind:value={options.delimiter}
								onchange={() => loadPreview(true)}
							>
								<option value="auto">{m.csv_auto()}</option>
								<option value=",">{m.csv_delimiter_comma()}</option>
								<option value=";">{m.csv_delimiter_semicolon()}</option>
								<option value={'\t'}>{m.csv_delimiter_tab()}</option>
								<option value="|">{m.csv_delimiter_pipe()}</option>
							</select>
						</div>
					</div>
					<p class="mt-3 text-body-sm text-on-surface-variant">
						{m.csv_rows({ count: preview.total_rows })} · {m.csv_columns_hint()}
					</p>
				{/if}
			</section>

			{#if preview}
				<section class="card mb-5 p-5">
					<h2 class="mb-3 font-headline text-headline-md">{m.csv_step_columns()}</h2>
					<div
						class="hidden grid-cols-[1fr_14rem] gap-4 border-b border-outline-variant pb-2 text-label-md text-on-surface-variant md:grid"
					>
						<span>{m.csv_column()}</span><span>{m.csv_target()}</span>
					</div>
					<ul class="divide-y divide-outline-variant">
						{#each preview.columns as column, i (i)}
							{@const values = sample(i)}
							<li class="grid gap-2 py-3 md:grid-cols-[1fr_14rem] md:items-center md:gap-4">
								<div class="min-w-0">
									<div class="font-semibold text-on-surface">{column || '—'}</div>
									<div class="truncate text-body-sm text-on-surface-variant">
										{values.length ? values.join(' · ') : m.csv_column_empty()}
									</div>
								</div>
								<select
									class="input"
									aria-label="{m.csv_target()}: {column}"
									value={options.mapping[String(i)] ?? ''}
									onchange={(e) => setTarget(i, e.currentTarget.value)}
								>
									<option value="">{m.csv_skip()}</option>
									{#each TARGETS as [t, label] (t)}
										<option value={t}>
											{label()}{mapped.has(t) && options.mapping[String(i)] !== t ? ' ✓' : ''}
										</option>
									{/each}
								</select>
							</li>
						{/each}
					</ul>
					<ul class="mt-3 flex list-disc flex-col gap-1 pl-5 text-body-sm text-on-surface-variant">
						<li>{m.csv_hint_authors()}</li>
						<li>{m.csv_hint_shelf()}</li>
					</ul>
				</section>

				<section class="card mb-5 flex flex-col gap-4 p-5">
					<h2 class="font-headline text-headline-md">{m.csv_options()}</h2>
					<div class="max-w-sm">
						<label class="label" for="csv-format">{m.csv_default_format()}</label>
						<select id="csv-format" class="input" bind:value={options.default_format}>
							{#each FORMATS as f (f)}<option value={f}>{formatLabel(f)}</option>{/each}
						</select>
					</div>
					<label class="flex items-start gap-3">
						<input
							type="checkbox"
							class="mt-1 size-4 accent-primary-deep"
							bind:checked={options.create_items}
						/>
						<span>
							<span class="text-body-md">{m.csv_create_items()}</span>
							<span class="block text-body-sm text-on-surface-variant">
								{m.csv_create_items_hint()}
							</span>
						</span>
					</label>
					<fieldset>
						<legend class="label mb-2">{m.csv_duplicates()}</legend>
						<div class="flex flex-col gap-1.5">
							<label class="flex items-center gap-2 text-body-md">
								<input
									type="radio"
									class="accent-primary-deep"
									bind:group={options.duplicates}
									value="skip"
								/>{m.csv_duplicates_skip()}
							</label>
							<label class="flex items-center gap-2 text-body-md">
								<input
									type="radio"
									class="accent-primary-deep"
									bind:group={options.duplicates}
									value="import"
								/>{m.csv_duplicates_import()}
							</label>
						</div>
					</fieldset>
				</section>

				<div class="flex flex-wrap items-center gap-3">
					<button class="btn-primary" onclick={() => run(true)} disabled={busy || !hasTitle}>
						{#if busy}<LoaderCircle
								size={16}
								class="animate-spin motion-reduce:animate-none"
								aria-hidden="true"
							/>{m.csv_checking()}{:else}{m.csv_check()}{/if}
					</button>
					{#if !hasTitle}
						<span class="text-body-sm text-on-surface-variant">{m.error_csv_no_title()}</span>
					{/if}
				</div>
				{#if running === 'check' && progress}
					<div class="max-w-md">
						<ProgressBar done={progress.done} total={progress.total} label={m.csv_checking()} />
					</div>
				{/if}
			{:else if !file}
				<div class="flex items-center gap-3 text-body-md text-on-surface-variant">
					<FileSpreadsheet size={20} aria-hidden="true" />{m.transfer_import_csv_hint()}
				</div>
			{/if}
		{/if}
	{/if}
</div>
