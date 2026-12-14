<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { errorMessage, roleLabel } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { applySession, session } from '#lib/session.svelte.ts';

	const token = $derived(page.params.token ?? '');
	let info = $state<Schemas['InviteInfo'] | null>(null);
	let loadError = $state('');
	let error = $state('');
	let busy = $state(false);
	let name = $state('');
	let email = $state('');
	let password = $state('');

	$effect(() => {
		api(client.GET('/api/v1/invites/{token}', { params: { path: { token } } }))
			.then((i) => {
				info = i;
				email = i.email ?? '';
			})
			.catch((e) => (loadError = errorMessage(e)));
	});

	async function openLibrary() {
		const libs = await api(client.GET('/api/v1/libraries'));
		const lib = libs.find((l) => l.name === info?.library_name);
		await goto(lib ? `/l/${lib.id}` : '/', { replace: true });
	}

	async function accept() {
		busy = true;
		error = '';
		try {
			await api(client.POST('/api/v1/invites/{token}/accept', { params: { path: { token } } }));
			await openLibrary();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	async function register(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			applySession(
				await api(
					client.POST('/api/v1/auth/register', {
						body: { token, email, display_name: name, password, locale: getLocale() }
					})
				)
			);
			await openLibrary();
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>{m.invite_title()} · Polica</title></svelte:head>

<AuthCard title={m.invite_title()}>
	{#if loadError}
		<Alert>{loadError}</Alert>
	{:else if !info}
		<Spinner />
	{:else}
		<p class="mb-5 text-body-lg text-on-surface">
			{m.invite_text({ library: info.library_name, role: roleLabel(info.role) })}
		</p>
		{#if error}<div class="mb-4"><Alert>{error}</Alert></div>{/if}
		{#if session.user}
			<p class="mb-4 text-body-md text-on-surface-variant">
				{m.invite_signed_in_as({ name: session.user.display_name })}
			</p>
			<button class="btn-primary w-full" disabled={busy} onclick={accept}>
				{m.invite_accept()}
			</button>
		{:else}
			<form class="flex flex-col gap-4" onsubmit={register}>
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
						readonly={!!info.email}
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
				<button class="btn-primary mt-2" type="submit" disabled={busy}>
					{m.invite_register()}
				</button>
				<p class="text-body-sm text-on-surface-variant">
					{m.invite_have_account()}
					<a
						class="text-primary-deep underline"
						href="/login?next={encodeURIComponent(page.url.pathname)}"
					>
						{m.login_submit()}
					</a>
				</p>
			</form>
		{/if}
	{/if}
</AuthCard>
