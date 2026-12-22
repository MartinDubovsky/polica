<script lang="ts">
	import { goto } from '$app/navigation';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { applySession, boot } from '#lib/session.svelte.ts';

	// the link in the server log carries the code after the #
	let code = $state(decodeURIComponent(location.hash.slice(1)));
	let name = $state('');
	let email = $state('');
	let password = $state('');
	let password2 = $state('');
	let error = $state('');
	let busy = $state(false);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		error = '';
		if (password !== password2) {
			error = m.error_passwords_differ();
			return;
		}
		busy = true;
		try {
			const s = await api(
				client.POST('/api/v1/setup', {
					body: { email, display_name: name, password, locale: getLocale(), setup_code: code }
				})
			);
			boot.needsSetup = false;
			applySession(s);
			await goto('/libraries/new', { replace: true });
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.setup_title()} · Polica</title></svelte:head>

<AuthCard title={m.setup_title()} subtitle={m.setup_subtitle()}>
	<form class="flex flex-col gap-4" onsubmit={submit}>
		<Alert tone="info">{m.setup_admin_note()}</Alert>
		{#if error}<Alert>{error}</Alert>{/if}
		<div>
			<label class="label" for="code">{m.setup_code()}</label>
			<input
				id="code"
				class="input"
				autocomplete="off"
				autocapitalize="characters"
				spellcheck="false"
				aria-describedby="code-hint"
				required
				bind:value={code}
			/>
			<p id="code-hint" class="mt-1 text-body-sm text-on-surface-variant">{m.setup_code_hint()}</p>
		</div>
		<div>
			<label class="label" for="name">{m.field_display_name()}</label>
			<input id="name" class="input" autocomplete="name" required bind:value={name} />
		</div>
		<div>
			<label class="label" for="email">{m.field_email()}</label>
			<input
				id="email"
				class="input"
				type="email"
				autocomplete="email"
				required
				bind:value={email}
			/>
		</div>
		<div>
			<label class="label" for="password">{m.field_new_password()}</label>
			<input
				id="password"
				class="input"
				type="password"
				autocomplete="new-password"
				minlength="10"
				required
				bind:value={password}
			/>
			<p class="mt-1 text-body-sm text-on-surface-variant">{m.password_hint()}</p>
		</div>
		<div>
			<label class="label" for="password2">{m.field_password_again()}</label>
			<input
				id="password2"
				class="input"
				type="password"
				autocomplete="new-password"
				required
				bind:value={password2}
			/>
		</div>
		<button class="btn-primary mt-2" type="submit" disabled={busy}>{m.setup_submit()}</button>
	</form>
</AuthCard>
