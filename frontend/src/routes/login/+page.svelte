<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { applySession, session } from '#lib/session.svelte.ts';

	let email = $state('');
	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	const next = $derived.by(() => {
		const n = page.url.searchParams.get('next') ?? '/';
		// Only same-app paths: never redirect to another site after login.
		return n.startsWith('/') && !n.startsWith('//') ? n : '/';
	});

	$effect(() => {
		if (session.user) void goto(next, { replace: true });
	});

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			applySession(await api(client.POST('/api/v1/auth/login', { body: { email, password } })));
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.login_title()} · Polica</title></svelte:head>

<AuthCard title={m.login_title()} subtitle={m.login_subtitle()}>
	<form class="flex flex-col gap-4" onsubmit={submit}>
		{#if error}<Alert>{error}</Alert>{/if}
		<div>
			<label class="label" for="email">{m.field_email()}</label>
			<input
				id="email"
				class="input"
				type="email"
				autocomplete="username"
				required
				bind:value={email}
			/>
		</div>
		<div>
			<label class="label" for="password">{m.field_password()}</label>
			<input
				id="password"
				class="input"
				type="password"
				autocomplete="current-password"
				required
				bind:value={password}
			/>
		</div>
		<button class="btn-primary mt-2" type="submit" disabled={busy}>{m.login_submit()}</button>
		<p class="text-body-sm text-on-surface-variant">{m.login_no_account()}</p>
	</form>
</AuthCard>
