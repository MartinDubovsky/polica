<script lang="ts">
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { today, type Precision } from '#lib/dates.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import Modal from './Modal.svelte';
	import Rating from './Rating.svelte';

	type Reading = Schemas['ReadingOut'];
	type Role = 'reader' | 'listener' | 'read_aloud' | 'together';
	type Status = 'reading' | 'finished' | 'abandoned';

	/** Add or edit one reading: who, when, how far, rating. */
	let {
		open = $bindable(false),
		libraryId,
		workId,
		reading,
		people,
		defaultPerson,
		onsaved
	}: {
		open?: boolean;
		libraryId: string;
		workId: string;
		reading: Reading | null;
		people: Person[];
		defaultPerson?: string | null;
		onsaved: () => void | Promise<void>;
	} = $props();

	let chosen = $state<Record<string, Role>>({});
	let status = $state<Status>('reading');
	let started = $state('');
	let startedPrecision = $state<Precision>('day');
	let finished = $state('');
	let finishedPrecision = $state<Precision>('day');
	let page = $state('');
	let rating = $state<number | null>(null);
	let review = $state('');
	let busy = $state(false);

	// fill the form whenever it opens
	$effect(() => {
		if (!open) return;
		const r = reading;
		chosen = r
			? Object.fromEntries(
					(r.participants ?? []).map((p) => [p.person_id, (p.role ?? 'reader') as Role])
				)
			: defaultPerson
				? { [defaultPerson]: 'reader' }
				: {};
		status = (r?.status as Status) ?? 'reading';
		started = r?.started_on ?? (r ? '' : today());
		startedPrecision = (r?.started_precision as Precision) ?? 'day';
		finished = r?.finished_on ?? '';
		finishedPrecision = (r?.finished_precision as Precision) ?? 'day';
		page = r?.progress_page != null ? String(r.progress_page) : '';
		rating = r?.rating ?? null;
		review = r?.review ?? '';
	});

	const household = $derived(people.filter((p) => p.kind === 'household'));
	const contacts = $derived(people.filter((p) => p.kind !== 'household'));

	function toggle(id: string) {
		if (id in chosen) {
			const next = { ...chosen };
			delete next[id];
			chosen = next;
		} else chosen = { ...chosen, [id]: 'reader' };
	}

	function setStatus(s: Status) {
		status = s;
		if (s !== 'reading' && !finished) finished = today();
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		const participants = Object.entries(chosen).map(([person_id, role]) => ({ person_id, role }));
		const body = {
			participants,
			status,
			started_on: startedPrecision === 'unknown' ? null : started || null,
			started_precision: startedPrecision,
			finished_on:
				status === 'reading' || finishedPrecision === 'unknown' ? null : finished || null,
			finished_precision: finishedPrecision,
			progress_page: page ? Number(page) : null,
			rating,
			review: review.trim() || null
		};
		busy = true;
		try {
			if (reading)
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/readings/{entity_id}', {
						params: { path: { library_id: libraryId, entity_id: reading.id } },
						body: { ...body, version: reading.version }
					})
				);
			else
				await api(
					client.POST('/api/v1/libraries/{library_id}/readings', {
						params: { path: { library_id: libraryId } },
						body: { ...body, work_id: workId }
					})
				);
			open = false;
			await onsaved();
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	const STATUSES: [Status, () => string][] = [
		['reading', m.reading_status_reading],
		['finished', m.reading_status_finished],
		['abandoned', m.reading_status_abandoned]
	];
	const ROLES: [Role, () => string][] = [
		['reader', m.reading_role_reader],
		['listener', m.reading_role_listener],
		['read_aloud', m.reading_role_read_aloud],
		['together', m.reading_role_together]
	];
	const PRECISIONS: [Precision, () => string][] = [
		['day', m.precision_day],
		['month', m.precision_month],
		['year', m.precision_year],
		['unknown', m.precision_unknown]
	];
</script>

{#snippet person(p: Person)}
	<li class="flex items-center gap-3 py-1.5">
		<label class="flex min-w-0 flex-1 items-center gap-2 text-body-md">
			<input
				type="checkbox"
				class="size-4 accent-primary-deep"
				checked={p.id in chosen}
				onchange={() => toggle(p.id)}
			/>
			<span class="truncate">{p.name}</span>
		</label>
		{#if p.id in chosen}
			<select
				class="input min-h-9 w-auto py-1 text-body-sm"
				aria-label={m.reading_role({ name: p.name })}
				bind:value={chosen[p.id]}
			>
				{#each ROLES as [value, label] (value)}<option {value}>{label()}</option>{/each}
			</select>
		{/if}
	</li>
{/snippet}

{#snippet when(
	label: string,
	value: string,
	precision: Precision,
	set: (v: string) => void,
	setPrecision: (p: Precision) => void
)}
	<fieldset class="flex flex-col gap-1.5">
		<legend class="mb-1.5 text-label-lg">{label}</legend>
		<div class="flex gap-2">
			<input
				class="input"
				type="date"
				aria-label={label}
				{value}
				disabled={precision === 'unknown'}
				oninput={(e) => set(e.currentTarget.value)}
			/>
			<select
				class="input w-auto"
				aria-label={m.date_precision()}
				value={precision}
				onchange={(e) => setPrecision(e.currentTarget.value as Precision)}
			>
				{#each PRECISIONS as [v, l] (v)}<option value={v}>{l()}</option>{/each}
			</select>
		</div>
	</fieldset>
{/snippet}

<Modal bind:open title={reading ? m.reading_edit() : m.reading_add()} wide>
	<form id="reading-form" class="flex flex-col gap-5" onsubmit={save}>
		<fieldset>
			<legend class="mb-1 text-label-lg">{m.reading_who()}</legend>
			<ul class="flex flex-col">
				{#each household as p (p.id)}{@render person(p)}{/each}
			</ul>
			{#if contacts.length}
				<details class="mt-1">
					<summary class="cursor-pointer text-label-md text-primary-deep">
						{m.reading_other_people()}
					</summary>
					<ul class="flex flex-col">
						{#each contacts as p (p.id)}{@render person(p)}{/each}
					</ul>
				</details>
			{/if}
		</fieldset>

		<div class="flex flex-wrap gap-2" role="group" aria-label={m.reading_state()}>
			{#each STATUSES as [value, label] (value)}
				<button
					type="button"
					class="chip"
					aria-pressed={status === value}
					onclick={() => setStatus(value)}
				>
					{label()}
				</button>
			{/each}
		</div>

		<div class="grid gap-4 sm:grid-cols-2">
			{@render when(
				m.reading_started(),
				started,
				startedPrecision,
				(v) => (started = v),
				(p) => (startedPrecision = p)
			)}
			{#if status !== 'reading'}
				{@render when(
					status === 'finished' ? m.reading_finished() : m.reading_stopped(),
					finished,
					finishedPrecision,
					(v) => (finished = v),
					(p) => (finishedPrecision = p)
				)}
			{:else}
				<label class="flex flex-col gap-1.5">
					<span class="text-label-lg">{m.reading_page()}</span>
					<input class="input" type="number" min="0" max="100000" bind:value={page} />
				</label>
			{/if}
		</div>

		<div class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.rating()}</span>
			<Rating value={rating} size={26} onchange={(v) => (rating = v)} />
		</div>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.reading_review()}</span>
			<textarea class="input min-h-20" maxlength="20000" bind:value={review}></textarea>
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button
			class="btn-primary"
			form="reading-form"
			disabled={busy || Object.keys(chosen).length === 0}
		>
			{m.save()}
		</button>
	{/snippet}
</Modal>
