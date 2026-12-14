<script lang="ts">
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import {
		CONDITIONS,
		conditionLabel,
		errorMessage,
		OWNERSHIP,
		ownershipLabel
	} from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Alert from '../Alert.svelte';
	import Modal from '../Modal.svelte';
	import ShelfSelect from '../ShelfSelect.svelte';

	type Item = Schemas['ItemOut'];

	let {
		open = $bindable(false),
		libraryId,
		editionId,
		digital = false,
		item,
		onsaved
	}: {
		open?: boolean;
		libraryId: string;
		editionId: string;
		digital?: boolean;
		item: Item | null;
		onsaved: () => void;
	} = $props();

	let ownership = $state<(typeof OWNERSHIP)[number]>('owned');
	let shelfId = $state<string | null>(null);
	let condition = $state('');
	let signed = $state(false);
	let firstEdition = $state(false);
	let acquiredOn = $state('');
	let acquiredFrom = $state('');
	let price = $state('');
	let currency = $state('EUR');
	let inscription = $state('');
	let inscriptionFrom = $state('');
	let note = $state('');
	let error = $state('');
	let busy = $state(false);

	$effect(() => {
		if (open) untrack(init);
	});

	function init() {
		const i = item;
		ownership = (i?.ownership as (typeof OWNERSHIP)[number]) ?? 'owned';
		shelfId = i?.shelf_id ?? null;
		condition = i?.condition ?? '';
		signed = i?.signed ?? false;
		firstEdition = i?.first_edition ?? false;
		acquiredOn = i?.acquired_on ?? '';
		acquiredFrom = i?.acquired_from ?? '';
		price = i?.price ?? '';
		currency = i?.currency ?? 'EUR';
		inscription = i?.inscription ?? '';
		inscriptionFrom = i?.inscription_from ?? '';
		note = i?.note ?? '';
		error = '';
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		const fields = {
			ownership,
			shelf_id: digital ? null : shelfId,
			condition: (condition || null) as Schemas['ItemPatch']['condition'],
			signed,
			first_edition: firstEdition,
			acquired_on: acquiredOn || null,
			acquired_from: acquiredFrom.trim() || null,
			price: price.trim() ? price.trim().replace(',', '.') : null,
			currency: price.trim() ? currency.trim().toUpperCase() || null : null,
			inscription: inscription.trim() || null,
			inscription_from: inscriptionFrom.trim() || null,
			note: note.trim() || null
		};
		try {
			if (item) {
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/items/{entity_id}', {
						params: { path: { library_id: libraryId, entity_id: item.id } },
						body: { ...fields, version: item.version }
					})
				);
			} else {
				await api(
					client.POST('/api/v1/libraries/{library_id}/items', {
						params: { path: { library_id: libraryId } },
						body: { ...fields, edition_id: editionId, kind: digital ? 'digital' : 'physical' }
					})
				);
			}
			open = false;
			onsaved();
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<Modal bind:open title={item ? m.edit_copy() : m.add_copy()} wide>
	<form id="item-edit" class="grid gap-4 sm:grid-cols-2" onsubmit={save}>
		{#if error}<div class="sm:col-span-2"><Alert>{error}</Alert></div>{/if}
		<div>
			<label class="label" for="i-own">{m.field_ownership()}</label>
			<select id="i-own" class="input" bind:value={ownership}>
				{#each OWNERSHIP as o (o)}<option value={o}>{ownershipLabel(o)}</option>{/each}
			</select>
		</div>
		{#if !digital}
			<div>
				<label class="label" for="i-shelf">{m.field_shelf()}</label>
				<ShelfSelect {libraryId} id="i-shelf" bind:value={shelfId} />
			</div>
			<div>
				<label class="label" for="i-cond">{m.field_condition()}</label>
				<select id="i-cond" class="input" bind:value={condition}>
					<option value="">—</option>
					{#each CONDITIONS as c (c)}<option value={c}>{conditionLabel(c)}</option>{/each}
				</select>
			</div>
			<div class="flex flex-col justify-end gap-2 pb-1">
				<label class="flex items-center gap-2 text-body-md">
					<input
						type="checkbox"
						class="size-4 accent-primary-deep"
						bind:checked={signed}
					/>{m.field_signed()}
				</label>
				<label class="flex items-center gap-2 text-body-md">
					<input
						type="checkbox"
						class="size-4 accent-primary-deep"
						bind:checked={firstEdition}
					/>{m.field_first_edition()}
				</label>
			</div>
		{/if}
		<div>
			<label class="label" for="i-on">{m.field_acquired_on()}</label>
			<input id="i-on" class="input" type="date" bind:value={acquiredOn} />
		</div>
		<div>
			<label class="label" for="i-from">{m.field_acquired_from()}</label>
			<input id="i-from" class="input" maxlength="300" bind:value={acquiredFrom} />
		</div>
		<div>
			<label class="label" for="i-price">{m.field_price()}</label>
			<div class="flex gap-2">
				<input id="i-price" class="input" inputmode="decimal" bind:value={price} />
				<input
					class="input w-20 uppercase"
					aria-label={m.field_currency()}
					maxlength="3"
					bind:value={currency}
				/>
			</div>
		</div>
		{#if !digital}
			<div>
				<label class="label" for="i-insc-from">{m.field_inscription_from()}</label>
				<input id="i-insc-from" class="input" maxlength="200" bind:value={inscriptionFrom} />
			</div>
			<div class="sm:col-span-2">
				<label class="label" for="i-insc">{m.field_inscription()}</label>
				<textarea id="i-insc" class="input min-h-16" bind:value={inscription}></textarea>
			</div>
		{/if}
		<div class="sm:col-span-2">
			<label class="label" for="i-note">{m.field_note()}</label>
			<textarea id="i-note" class="input min-h-16" bind:value={note}></textarea>
		</div>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="item-edit" disabled={busy}>{m.save()}</button>
	{/snippet}
</Modal>
