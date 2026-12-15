<script lang="ts">
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { changeStatusLabel, entityLabel, errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { canManage } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const q = $derived(page.url.searchParams);
	const tab = $derived(q.get('status') === 'done' ? 'done' : 'open');
	// filters live in the address, so a filtered list can be bookmarked and shared
	const type = $derived(q.get('type') ?? '');
	const source = $derived(q.get('client') ?? '');
	const sure = $derived(
		q.get('confidence') === 'high' || q.get('confidence') === 'low' ? q.get('confidence')! : ''
	);
	const filtered = $derived(Boolean(type || source || sure));

	let sets = $state<Schemas['ChangeSetOut'][] | null>(null);
	let facets = $state<Schemas['ProposalFacets'] | null>(null);
	let error = $state('');

	$effect(() => {
		const query = {
			status: tab as 'open' | 'done',
			entity_type: type || undefined,
			client: source || undefined,
			confidence: (sure || undefined) as 'high' | 'low' | undefined
		};
		sets = null;
		error = '';
		api(
			client.GET('/api/v1/libraries/{library_id}/change-sets', {
				params: { path: { library_id: lib.id }, query }
			})
		)
			.then((r) => (sets = r))
			.catch((e) => (error = errorMessage(e)));
	});
	$effect(() => {
		api(
			client.GET('/api/v1/libraries/{library_id}/change-sets/facets', {
				params: { path: { library_id: lib.id } }
			})
		)
			.then((r) => (facets = r))
			.catch(() => (facets = { entity_types: [], clients: [] }));
	});

	function link(change: Record<string, string>): string {
		const next = new URLSearchParams(q.toString());
		for (const [k, v] of Object.entries(change)) {
			if (v) next.set(k, v);
			else next.delete(k);
		}
		const s = next.toString();
		return s ? `?${s}` : '?';
	}
	const setFilter = (key: string, value: string) =>
		goto(link({ [key]: value }), { replace: true, reset: false });
	const percent = (v: number) => new Intl.NumberFormat(getLocale(), { style: 'percent' }).format(v);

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
			href={link({ status: '' })}
			data-state={tab === 'open' ? 'on' : 'off'}
			aria-current={tab === 'open' ? 'page' : undefined}
		>
			{m.proposals_open()}
		</a>
		<a
			class="chip"
			href={link({ status: 'done' })}
			data-state={tab === 'done' ? 'on' : 'off'}
			aria-current={tab === 'done' ? 'page' : undefined}
		>
			{m.proposals_done()}
		</a>
	</nav>

	{#if facets && (facets.entity_types.length > 1 || facets.clients.length > 1 || filtered)}
		<div
			class="mb-4 flex flex-wrap items-end gap-3"
			role="group"
			aria-label={m.proposals_filters()}
		>
			<label class="flex flex-col gap-1 text-label-md text-on-surface-variant">
				{m.proposals_filter_type()}
				<select
					class="input min-h-10 w-auto py-1"
					value={type}
					onchange={(e) => setFilter('type', e.currentTarget.value)}
				>
					<option value="">{m.proposals_filter_any()}</option>
					{#each facets.entity_types as t (t)}<option value={t}>{entityLabel(t)}</option>{/each}
				</select>
			</label>
			{#if facets.clients.length}
				<label class="flex flex-col gap-1 text-label-md text-on-surface-variant">
					{m.proposals_filter_client()}
					<select
						class="input min-h-10 w-auto py-1"
						value={source}
						onchange={(e) => setFilter('client', e.currentTarget.value)}
					>
						<option value="">{m.proposals_filter_any()}</option>
						{#each facets.clients as c (c)}<option value={c}>{c}</option>{/each}
					</select>
				</label>
			{/if}
			<label class="flex flex-col gap-1 text-label-md text-on-surface-variant">
				{m.proposals_filter_confidence()}
				<select
					class="input min-h-10 w-auto py-1"
					value={sure}
					onchange={(e) => setFilter('confidence', e.currentTarget.value)}
				>
					<option value="">{m.proposals_filter_any()}</option>
					<option value="high">{m.proposals_confidence_high({ value: percent(0.9) })}</option>
					<option value="low">{m.proposals_confidence_low({ value: percent(0.9) })}</option>
				</select>
			</label>
			{#if filtered}
				<a class="btn-ghost min-h-10" href={link({ type: '', client: '', confidence: '' })}>
					{m.proposals_filter_clear()}
				</a>
			{/if}
		</div>
	{/if}

	{#if error}
		<Alert>{error}</Alert>
	{:else if sets === null}
		<Spinner />
	{:else if sets.length === 0 && filtered}
		<EmptyState title={m.proposals_none_match()}>
			<a class="btn-outline" href={link({ type: '', client: '', confidence: '' })}>
				{m.proposals_filter_clear()}
			</a>
		</EmptyState>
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
								{#if s.entity_types.length}<span>
										{s.entity_types.map(entityLabel).join(', ')}
									</span>{/if}
								{#if s.min_confidence !== null}<span>
										{m.proposal_min_confidence({ value: percent(s.min_confidence) })}
									</span>{/if}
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
