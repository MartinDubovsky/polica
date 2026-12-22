<script lang="ts">
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Alert from './Alert.svelte';

	/** The folder on the server whose files move into a library by themselves. */
	let d = $state<Schemas['DropinOut'] | null>(null);
	let error = $state('');
	$effect(() => {
		api(client.GET('/api/v1/admin/dropin'))
			.then((r) => (d = r))
			.catch((e) => (error = errorMessage(e)));
	});

	async function choose(library_id: string) {
		try {
			d = await api(client.PUT('/api/v1/admin/dropin', { body: { library_id } }));
			toast(m.saved());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	// the target may be a library the administrator is not a member of
	const known = $derived(!!d?.libraries.some((l) => l.id === d?.library_id));
</script>

<section class="card flex flex-col gap-4 p-5" aria-labelledby="dropin">
	<div>
		<h2 id="dropin" class="font-headline text-headline-md">{m.dropin_title()}</h2>
		{#if d}
			<p class="mt-1 text-body-md text-on-surface-variant">
				{m.dropin_text({ path: d.directory })}
			</p>
		{/if}
	</div>
	{#if error}
		<Alert>{error}</Alert>
	{:else if d}
		{#if !d.enabled}
			<Alert tone="warning">{m.dropin_off()}</Alert>
		{:else if !d.available}
			<Alert tone="warning">{m.dropin_missing({ path: d.directory })}</Alert>
		{:else if !d.writable}
			<Alert tone="warning">{m.dropin_readonly({ path: d.directory })}</Alert>
		{/if}
		{#if !d.library_available}<Alert tone="warning">{m.files_unavailable()}</Alert>{/if}
		<div>
			<label class="label" for="dropin-lib">{m.dropin_library()}</label>
			<select
				id="dropin-lib"
				class="input max-w-sm"
				value={known ? d.library_id : ''}
				onchange={(e) => choose(e.currentTarget.value)}
			>
				{#if !known}<option value="" disabled>–</option>{/if}
				{#each d.libraries as l (l.id)}<option value={l.id}>{l.name}</option>{/each}
			</select>
		</div>
		{#if d.checked_at}
			<p class="text-body-sm text-on-surface-variant">
				{m.dropin_checked({ date: formatDateTime(d.checked_at) })}{#if d.waiting}
					· {m.dropin_waiting({ count: d.waiting })}{/if}
			</p>
		{/if}
		{#if d.skipped.length}
			<div class="text-body-md text-on-surface">
				<p>{m.dropin_skipped()}</p>
				<ul class="mt-1 list-disc pl-5 text-body-sm break-all text-on-surface-variant">
					{#each d.skipped as f (f)}<li>{f}</li>{/each}
				</ul>
			</div>
		{/if}
	{/if}
</section>
