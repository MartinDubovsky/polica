<script lang="ts">
	import Plus from '@lucide/svelte/icons/plus';
	import X from '@lucide/svelte/icons/x';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { resolveCreator } from '#lib/creators.ts';
	import {
		AUDIENCES,
		audienceLabel,
		errorMessage,
		type Genre,
		genreOptions,
		WORK_ROLES,
		workRoleLabel
	} from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Alert from '../Alert.svelte';
	import Modal from '../Modal.svelte';
	import ValuePicker from '../ValuePicker.svelte';

	type Detail = Schemas['WorkDetail'];
	type WorkRole = (typeof WORK_ROLES)[number];

	let {
		open = $bindable(false),
		libraryId,
		detail,
		onsaved
	}: { open?: boolean; libraryId: string; detail: Detail; onsaved: () => void } = $props();

	const w = $derived(detail.work);
	const nameOf = (id: string) => detail.creators.find((c) => c.id === id)?.name ?? '';

	let title = $state('');
	let subtitle = $state('');
	let originalTitle = $state('');
	let year = $state('');
	let audience = $state('');
	let description = $state('');
	let genres = $state<string[]>([]);
	let subjects = $state('');
	let seriesId = $state('');
	let newSeries = $state('');
	let seriesPosition = $state('');
	let people = $state<{ name: string; role: WorkRole }[]>([]);
	let series = $state<Schemas['SeriesOut'][]>([]);
	let error = $state('');
	let busy = $state(false);

	// Fill the form each time the dialog opens (only `open` is tracked).
	$effect(() => {
		if (open) untrack(init);
	});

	function init() {
		title = w.title ?? '';
		subtitle = w.subtitle ?? '';
		originalTitle = w.original_title ?? '';
		year = w.first_published_year?.toString() ?? '';
		audience = w.audience ?? '';
		description = w.description ?? '';
		genres = [...(w.genres ?? [])];
		subjects = (w.subjects ?? []).join(', ');
		seriesId = w.series_id ?? '';
		newSeries = '';
		seriesPosition = w.series_position?.toString() ?? '';
		people = (w.contributors ?? []).map((c) => ({
			name: nameOf(c.creator_id),
			role: c.role as WorkRole
		}));
		if (people.length === 0) people = [{ name: '', role: 'author' }];
		error = '';
		api(
			client.GET('/api/v1/libraries/{library_id}/series', {
				params: { path: { library_id: libraryId }, query: { limit: 500 } }
			})
		)
			.then((p) => (series = p.items.sort((a, b) => (a.name ?? '').localeCompare(b.name ?? ''))))
			.catch(() => (series = []));
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			const contributors = [];
			for (const p of people.filter((p) => p.name.trim())) {
				contributors.push({
					creator_id: await resolveCreator(libraryId, p.name.trim()),
					role: p.role
				});
			}
			let sid: string | null = seriesId || null;
			if (seriesId === '__new' && newSeries.trim()) {
				sid = (
					await api(
						client.POST('/api/v1/libraries/{library_id}/series', {
							params: { path: { library_id: libraryId } },
							body: { name: newSeries.trim() }
						})
					)
				).id;
			} else if (seriesId === '__new') sid = null;
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/works/{entity_id}', {
					params: { path: { library_id: libraryId, entity_id: w.id } },
					body: {
						version: w.version,
						title: title.trim(),
						subtitle: subtitle.trim() || null,
						original_title: originalTitle.trim() || null,
						first_published_year: year ? Number(year) : null,
						audience: (audience || null) as Schemas['WorkPatch']['audience'],
						description: description.trim() || null,
						genres: genres as Genre[],
						subjects: subjects
							.split(',')
							.map((s) => s.trim())
							.filter(Boolean),
						series_id: sid,
						series_position: sid && seriesPosition ? Number(seriesPosition) : null,
						contributors
					}
				})
			);
			open = false;
			onsaved();
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<Modal bind:open title={m.edit_book()} wide>
	<form id="work-edit" class="grid gap-4 sm:grid-cols-2" onsubmit={save}>
		{#if error}<div class="sm:col-span-2"><Alert>{error}</Alert></div>{/if}
		<div class="sm:col-span-2">
			<label class="label" for="w-title">{m.field_title()}</label>
			<input id="w-title" class="input" required maxlength="500" bind:value={title} />
		</div>
		<div class="sm:col-span-2">
			<label class="label" for="w-subtitle">{m.field_subtitle()}</label>
			<input id="w-subtitle" class="input" maxlength="500" bind:value={subtitle} />
		</div>
		<fieldset class="sm:col-span-2">
			<legend class="label">{m.field_contributors()}</legend>
			<div class="flex flex-col gap-2">
				{#each people as p, i (i)}
					<div class="flex gap-2">
						<input class="input" aria-label={m.field_name()} maxlength="300" bind:value={p.name} />
						<select class="input w-40" aria-label={m.field_role()} bind:value={p.role}>
							{#each WORK_ROLES as r (r)}<option value={r}>{workRoleLabel(r)}</option>{/each}
						</select>
						<button
							type="button"
							class="btn-icon shrink-0"
							aria-label={m.remove()}
							onclick={() => people.splice(i, 1)}
						>
							<X size={18} />
						</button>
					</div>
				{/each}
				<button
					type="button"
					class="btn-ghost self-start"
					onclick={() => people.push({ name: '', role: 'author' })}
				>
					<Plus size={16} aria-hidden="true" />{m.add_contributor()}
				</button>
			</div>
		</fieldset>
		<div>
			<label class="label" for="w-series">{m.field_series()}</label>
			<select id="w-series" class="input" bind:value={seriesId}>
				<option value="">—</option>
				{#each series as s (s.id)}<option value={s.id}>{s.name}</option>{/each}
				<option value="__new">{m.series_new()}</option>
			</select>
			{#if seriesId === '__new'}
				<input
					class="input mt-2"
					aria-label={m.series_new()}
					maxlength="300"
					bind:value={newSeries}
				/>
			{/if}
		</div>
		<div>
			<label class="label" for="w-pos">{m.field_series_position()}</label>
			<input
				id="w-pos"
				class="input"
				type="number"
				min="0"
				step="any"
				bind:value={seriesPosition}
			/>
		</div>
		<div>
			<label class="label" for="w-orig">{m.field_original_title()}</label>
			<input id="w-orig" class="input" maxlength="500" bind:value={originalTitle} />
		</div>
		<div>
			<label class="label" for="w-year">{m.field_first_published()}</label>
			<input id="w-year" class="input" type="number" min="-3000" max="2100" bind:value={year} />
		</div>
		<div>
			<label class="label" for="w-aud">{m.field_audience()}</label>
			<select id="w-aud" class="input" bind:value={audience}>
				<option value="">—</option>
				{#each AUDIENCES as a (a)}<option value={a}>{audienceLabel(a)}</option>{/each}
			</select>
		</div>
		<div>
			<label class="label" for="w-genres">{m.field_genres()}</label>
			<ValuePicker
				id="w-genres"
				{libraryId}
				options={genreOptions()}
				label={m.field_genres()}
				bind:values={genres}
			/>
		</div>
		<div>
			<label class="label" for="w-subj">{m.field_subjects()}</label>
			<input id="w-subj" class="input" bind:value={subjects} />
		</div>
		<div class="sm:col-span-2">
			<label class="label" for="w-desc">{m.field_description()}</label>
			<textarea id="w-desc" class="input min-h-28" maxlength="20000" bind:value={description}
			></textarea>
		</div>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="work-edit" disabled={busy}>{m.save()}</button>
	{/snippet}
</Modal>
