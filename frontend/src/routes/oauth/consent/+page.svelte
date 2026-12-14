<script lang="ts">
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { atLeast, errorMessage, roleLabel } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	const key = $derived(page.url.searchParams.get('request') ?? '');

	let request = $state<Schemas['ConsentRequest'] | null>(null);
	let invalid = $state(false);
	let error = $state('');
	let libraryId = $state('');
	let propose = $state(true);
	let busy = $state(false);
	let leaving = $state(false);

	$effect(() => {
		if (!key) {
			invalid = true;
			return;
		}
		api(client.GET('/api/v1/oauth/requests/{key}', { params: { path: { key } } }))
			.then((r) => {
				request = r;
				libraryId = r.libraries[0]?.id ?? '';
			})
			.catch(() => (invalid = true));
	});

	const library = $derived(request?.libraries.find((l) => l.id === libraryId));
	const canPropose = $derived(atLeast(library?.role, 'editor'));
	const wantsPropose = $derived(request?.scopes.includes('library:propose') ?? false);

	async function answer(approve: boolean) {
		busy = true;
		error = '';
		try {
			const scopes = ['library:read'];
			if (propose && canPropose && wantsPropose) scopes.push('library:propose');
			const r = await api(
				client.POST('/api/v1/oauth/requests/{key}', {
					params: { path: { key } },
					body: approve ? { approve, library_id: libraryId, scopes } : { approve }
				})
			);
			leaving = true;
			location.href = r.redirect_url;
		} catch (e) {
			error = errorMessage(e);
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.consent_title()} · Polica</title></svelte:head>

<AuthCard title={m.consent_title()}>
	{#if invalid}
		<Alert>{m.consent_invalid()}</Alert>
	{:else if request === null || leaving}
		<div class="flex flex-col items-center gap-3 py-4">
			<Spinner />
			{#if leaving}<p class="text-body-md text-on-surface-variant">
					{m.consent_redirecting()}
				</p>{/if}
		</div>
	{:else}
		<div class="flex flex-col gap-5">
			<p class="text-body-lg text-on-surface">
				{m.consent_text({ client: request.client_name || m.consent_unknown_client() })}
				<span class="text-on-surface-variant">
					{m.consent_redirect({ host: request.redirect_host })}
				</span>
			</p>
			{#if error}<Alert>{error}</Alert>{/if}
			{#if request.libraries.length === 0}
				<Alert tone="info">{m.consent_no_library()}</Alert>
			{:else}
				<div>
					<label class="label" for="library">{m.consent_library()}</label>
					<select id="library" class="input" bind:value={libraryId}>
						{#each request.libraries as l (l.id)}
							<option value={l.id}>{l.name} ({roleLabel(l.role)})</option>
						{/each}
					</select>
				</div>
				<fieldset class="flex flex-col gap-3">
					<legend class="label">{m.consent_access()}</legend>
					<label class="flex items-start gap-3">
						<input type="checkbox" class="mt-1 size-4 accent-primary-deep" checked disabled />
						<span>
							<span class="block text-body-lg text-on-surface">{m.scope_read()}</span>
							<span class="block text-body-sm text-on-surface-variant">{m.scope_read_text()}</span>
						</span>
					</label>
					{#if wantsPropose}
						<label class="flex items-start gap-3">
							<input
								type="checkbox"
								class="mt-1 size-4 accent-primary-deep"
								disabled={!canPropose}
								checked={propose && canPropose}
								onchange={(e) => (propose = e.currentTarget.checked)}
							/>
							<span>
								<span class="block text-body-lg text-on-surface">{m.scope_propose()}</span>
								<span class="block text-body-sm text-on-surface-variant">
									{canPropose ? m.scope_propose_text() : m.scope_propose_needs_editor()}
								</span>
							</span>
						</label>
					{/if}
				</fieldset>
			{/if}
			<Alert tone="warning">{m.consent_warning()}</Alert>
			<div class="flex flex-wrap justify-end gap-2">
				<button class="btn-ghost" disabled={busy} onclick={() => answer(false)}>
					{m.consent_deny()}
				</button>
				<button class="btn-primary" disabled={busy || !libraryId} onclick={() => answer(true)}>
					{m.consent_allow()}
				</button>
			</div>
		</div>
	{/if}
</AuthCard>
