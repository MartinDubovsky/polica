<script lang="ts">
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { changeStatusLabel, errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { canManage } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const tab = $derived(page.url.searchParams.get('status') === 'done' ? 'done' : 'open');

	let sets = $state<Schemas['ChangeSetOut'][] | null>(null);
	let error = $state('');

	$effect(() => {
		const status = tab;
		sets = null;
		error = '';
		api(
			client.GET('/api/v1/libraries/{library_id}/change-sets', {
				params: { path: { library_id: lib.id }, query: { status } }
			})
		)
			.then((r) => (sets = r))
			.catch((e) => (error = errorMessage(e)));
	});

	const tone: Record<string, string> = {
		pending: 'bg-warning-container text-on-warning-container',
		conflict: 'bg-error-container text-on-error-container',
		approved: 'bg-success-container text-on-success-container',
		modified: 'bg-success-container text-on-success-container',
		rejected: 'bg-surface-container text-on-surface',
		withdrawn: 'bg-surface-container text-on-surface',
		expired: 'bg-surface-container text-on-surface'
	};
	const total = (s: Schemas['ChangeSetOut']) => Object.values(s.counts).reduce((a, b) => a + b, 0);
</script>

<svelte:head><title>{m.nav_proposals()} · Polica</title></svelte:head>

<div class="page max-w-4xl">
	<h1 class="mb-1 text-display-sm text-on-surface md:text-display-lg">{m.nav_proposals()}</h1>
	<p class="mb-5 text-body-md text-on-surface-variant">
		{m.proposals_intro()}
		{#if !canManage()}{m.proposals_readonly()}{/if}
	</p>

	<nav class="mb-4 flex gap-2" aria-label={m.nav_proposals()}>
		<a
			class="chip"
			href="?"
			data-state={tab === 'open' ? 'on' : 'off'}
			aria-current={tab === 'open' ? 'page' : undefined}
		>
			{m.proposals_open()}
		</a>
		<a
			class="chip"
			href="?status=done"
			data-state={tab === 'done' ? 'on' : 'off'}
			aria-current={tab === 'done' ? 'page' : undefined}
		>
			{m.proposals_done()}
		</a>
	</nav>

	{#if error}
		<Alert>{error}</Alert>
	{:else if sets === null}
		<Spinner />
	{:else if sets.length === 0}
		<EmptyState title={m.proposals_empty()} text={m.proposals_empty_text()}>
			<a class="btn-outline" href="/settings#claude">{m.proposals_connect()}</a>
		</EmptyState>
	{:else}
		<ul class="flex flex-col gap-3">
			{#each sets as s (s.id)}
				<li>
					<a
						href="/l/{lib.id}/proposals/{s.id}"
						class="card flex items-center gap-4 p-4 transition-colors duration-150 hover:bg-surface-container-low"
					>
						<div class="min-w-0 flex-1">
							<div class="text-title-md text-on-surface">{s.title}</div>
							{#if s.summary}
								<p class="mt-0.5 line-clamp-2 text-body-md text-on-surface-variant">
									{s.summary}
								</p>
							{/if}
							<div
								class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant"
							>
								<time datetime={s.created_at}>{formatDateTime(s.created_at)}</time>
								{#if s.created_by_name}<span>
										{m.proposal_author({ name: s.created_by_name })}
									</span>{/if}
								{#if s.client_name}<span class="badge bg-violet-container text-on-violet-container">
										{s.client_name}
									</span>{/if}
								<span>{m.proposal_changes_count({ count: total(s) })}</span>
							</div>
							<div class="mt-2 flex flex-wrap gap-1.5">
								{#each Object.entries(s.counts) as [status, n] (status)}
									<span class="badge {tone[status] ?? ''}">{changeStatusLabel(status)}: {n}</span>
								{/each}
							</div>
						</div>
						<ChevronRight size={20} class="shrink-0 text-on-surface-variant" aria-hidden="true" />
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</div>
