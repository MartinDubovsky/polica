<script lang="ts">
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { daysBetween, formatDay, today } from '#lib/dates.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getPeople, type Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Row = Schemas['LoanView'];
	type State = 'active' | 'overdue' | 'returned';
	const tab = $derived((page.url.searchParams.get('state') ?? 'active') as State);
	const direction = $derived(page.url.searchParams.get('direction') ?? '');

	let rows = $state<Row[] | null>(null);
	let people = $state<Person[]>([]);
	let error = $state('');

	async function load() {
		try {
			const path = { library_id: lib.id };
			const [r, p] = await Promise.all([
				api(
					client.GET('/api/v1/libraries/{library_id}/loans/overview', {
						params: {
							path,
							query: { state: tab, direction: (direction || undefined) as 'in' | 'out' | undefined }
						}
					})
				),
				getPeople(lib.id)
			]);
			rows = r;
			people = p;
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		void tab;
		void direction;
		rows = null;
		untrack(load);
	});

	const name = (id: string) => people.find((p) => p.id === id)?.name ?? '?';
	const todayIso = today();

	function setParam(k: string, v: string | null) {
		const url = new URL(page.url.href);
		if (v) url.searchParams.set(k, v);
		else url.searchParams.delete(k);
		void goto(url.pathname + url.search, { replace: true });
	}

	function dueText(l: Schemas['LoanOut']): string {
		if (l.returned_on) return m.loan_returned_date({ date: formatDay(l.returned_on) });
		if (!l.due_on) return m.loan_no_due();
		const days = daysBetween(todayIso, l.due_on);
		if (days < 0) return m.loan_overdue_days({ n: -days });
		if (days === 0) return m.loan_due_today();
		return m.loan_due_in({ date: formatDay(l.due_on), n: days });
	}

	async function markReturned(r: Row) {
		const l = r.loan;
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/loans/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: l.id } },
					body: { returned_on: todayIso, version: l.version }
				})
			);
			toast(m.loan_returned_toast());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	const TABS: [State, () => string][] = [
		['active', m.loans_active],
		['overdue', m.loans_overdue],
		['returned', m.loans_history]
	];
</script>

<svelte:head><title>{m.nav_loans()} · {lib.name} · Polica</title></svelte:head>

<div class="page">
	<h1 class="mb-2 text-display-sm text-on-surface md:text-display-lg">{m.nav_loans()}</h1>
	<p class="mb-6 max-w-prose text-body-md text-on-surface-variant">{m.loans_intro()}</p>

	<div class="mb-5 flex flex-wrap items-center gap-2">
		<div class="flex rounded-md border border-outline-variant p-0.5" role="tablist">
			{#each TABS as [value, label] (value)}
				<button
					role="tab"
					aria-selected={tab === value}
					class="rounded-sm px-3 py-1.5 text-label-lg {tab === value
						? 'bg-primary-tint text-on-primary-tint'
						: 'text-on-surface-variant'}"
					onclick={() => setParam('state', value === 'active' ? null : value)}
				>
					{label()}
				</button>
			{/each}
		</div>
		<select
			class="chip pr-8"
			aria-label={m.loan_direction()}
			value={direction}
			onchange={(e) => setParam('direction', e.currentTarget.value || null)}
		>
			<option value="">{m.loans_both()}</option>
			<option value="out">{m.loans_lent()}</option>
			<option value="in">{m.loans_borrowed()}</option>
		</select>
	</div>

	{#if error}
		<Alert>{error}</Alert>
	{:else if rows === null}
		<Spinner />
	{:else if rows.length === 0}
		<EmptyState title={m.loans_empty()} text={m.loans_empty_text()} />
	{:else}
		<ul class="flex flex-col gap-2">
			{#each rows as r (r.loan.id)}
				{@const l = r.loan}
				{@const late = !l.returned_on && !!l.due_on && l.due_on < todayIso}
				<li
					class="flex items-center gap-4 rounded-lg border bg-surface p-3 {late
						? 'border-error'
						: 'border-outline-variant'}"
				>
					<a href="/l/{lib.id}/works/{r.work.id}" class="w-12 shrink-0">
						<Cover libraryId={lib.id} coverId={r.work.cover_id} title={r.work.title} size="200" />
					</a>
					<div class="min-w-0 flex-1">
						<a
							href="/l/{lib.id}/works/{r.work.id}"
							class="block truncate font-headline text-title-md text-on-surface hover:underline"
						>
							{r.work.title}
						</a>
						<div class="text-body-md text-on-surface-variant">
							{l.direction === 'out'
								? m.loan_lent_to({ name: name(l.person_id) })
								: m.loan_borrowed_from({ name: name(l.person_id) })}
							· {formatDay(l.lent_on)}
						</div>
						<div class="text-body-sm {late ? 'text-error' : 'text-on-surface-variant'}">
							{dueText(l)}
						</div>
					</div>
					{#if canEdit() && !l.returned_on}
						<button class="btn-outline min-h-9 shrink-0" onclick={() => markReturned(r)}>
							<Undo2 size={16} aria-hidden="true" />{m.loan_mark_returned()}
						</button>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</div>
