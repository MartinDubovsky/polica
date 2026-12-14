<script lang="ts">
	import { goto } from '$app/navigation';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	let name = $state('');
	let error = $state('');
	let busy = $state(false);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			const lib = await api(client.POST('/api/v1/libraries', { body: { name } }));
			await goto(`/l/${lib.id}`, { replace: true });
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.library_new_title()} · Polica</title></svelte:head>

<AuthCard title={m.library_new_title()} subtitle={m.library_new_subtitle()}>
	<form class="flex flex-col gap-4" onsubmit={submit}>
		{#if error}<Alert>{error}</Alert>{/if}
		<div>
			<label class="label" for="name">{m.field_library_name()}</label>
			<input
				id="name"
				class="input"
				required
				maxlength="200"
				placeholder={m.library_name_placeholder()}
				bind:value={name}
			/>
		</div>
		<button class="btn-primary mt-2" type="submit" disabled={busy}>{m.library_create()}</button>
	</form>
</AuthCard>
