<script lang="ts">
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { addDays, today } from '#lib/dates.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import Modal from './Modal.svelte';

	type Loan = Schemas['LoanOut'];

	/** Lend a copy (or record one we borrowed) and edit the loan. */
	let {
		open = $bindable(false),
		libraryId,
		itemId,
		loan,
		people,
		direction: initialDirection = 'out',
		onsaved
	}: {
		open?: boolean;
		libraryId: string;
		itemId: string;
		loan: Loan | null;
		people: Person[];
		direction?: 'out' | 'in';
		onsaved: () => void | Promise<void>;
	} = $props();

	let direction = $state<'out' | 'in'>('out');
	let personId = $state('');
	let newName = $state('');
	let lent = $state('');
	let due = $state('');
	let returned = $state('');
	let note = $state('');
	let busy = $state(false);

	$effect(() => {
		if (!open) return;
		direction = (loan?.direction as 'out' | 'in') ?? initialDirection;
		personId = loan?.person_id ?? '';
		newName = '';
		lent = loan?.lent_on ?? today();
		due = loan?.due_on ?? (loan ? '' : addDays(today(), 30));
		returned = loan?.returned_on ?? '';
		note = loan?.note ?? '';
	});

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		const path = { library_id: libraryId };
		try {
			let person = personId;
			if (person === 'new') {
				const created = await api(
					client.POST('/api/v1/libraries/{library_id}/people', {
						params: { path },
						body: { kind: 'contact', name: newName.trim() }
					})
				);
				person = created.id;
			}
			const body = {
				direction,
				person_id: person,
				lent_on: lent,
				due_on: due || null,
				note: note.trim() || null
			};
			if (loan)
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/loans/{entity_id}', {
						params: { path: { ...path, entity_id: loan.id } },
						body: { ...body, returned_on: returned || null, version: loan.version }
					})
				);
			else
				await api(
					client.POST('/api/v1/libraries/{library_id}/loans', {
						params: { path },
						body: { ...body, item_id: itemId }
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

	const valid = $derived(!!lent && (personId === 'new' ? !!newName.trim() : !!personId));
</script>

<Modal bind:open title={loan ? m.loan_edit() : m.loan_new()}>
	<form id="loan-form" class="flex flex-col gap-4" onsubmit={save}>
		<div class="flex gap-2" role="group" aria-label={m.loan_direction()}>
			<button
				type="button"
				class="chip flex-1 justify-center"
				aria-pressed={direction === 'out'}
				onclick={() => (direction = 'out')}
			>
				{m.loan_out()}
			</button>
			<button
				type="button"
				class="chip flex-1 justify-center"
				aria-pressed={direction === 'in'}
				onclick={() => (direction = 'in')}
			>
				{m.loan_in()}
			</button>
		</div>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">
				{direction === 'out' ? m.loan_to_whom() : m.loan_from_whom()}
			</span>
			<select class="input" required bind:value={personId}>
				<option value="" disabled>{m.choose()}</option>
				{#each people as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
				<option value="new">{m.loan_new_contact()}</option>
			</select>
		</label>
		{#if personId === 'new'}
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.field_name()}</span>
				<input class="input" required maxlength="200" bind:value={newName} />
			</label>
		{/if}
		<div class="grid gap-4 sm:grid-cols-2">
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.loan_since()}</span>
				<input class="input" type="date" required bind:value={lent} />
			</label>
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.loan_due()}</span>
				<input class="input" type="date" min={lent} bind:value={due} />
			</label>
			{#if loan}
				<label class="flex flex-col gap-1.5">
					<span class="text-label-lg">{m.loan_returned_on()}</span>
					<input class="input" type="date" min={lent} bind:value={returned} />
				</label>
			{/if}
		</div>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.note()}</span>
			<textarea class="input min-h-16" maxlength="20000" bind:value={note}></textarea>
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="loan-form" disabled={busy || !valid}>{m.save()}</button>
	{/snippet}
</Modal>
