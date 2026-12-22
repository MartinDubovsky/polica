<script lang="ts">
	import AlertTriangle from '@lucide/svelte/icons/triangle-alert';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Check from '@lucide/svelte/icons/check';
	import Clock from '@lucide/svelte/icons/clock';
	import MoveRight from '@lucide/svelte/icons/move-right';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash-2';
	import X from '@lucide/svelte/icons/x';
	import type { Component } from 'svelte';
	import { untrack } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import SpineCrop from '#lib/components/SpineCrop.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import {
		AUDIENCES,
		CONDITIONS,
		FORMATS,
		OWNERSHIP,
		audienceLabel,
		changeStatusLabel,
		conditionLabel,
		entityLabel,
		errorMessage,
		fieldLabel,
		formatDateTime,
		formatLabel,
		genreLabel,
		opLabel,
		ownershipLabel,
		workRoleLabel
	} from '#lib/i18n.ts';
	import { canManage, refreshPending } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { isSpineBox, type SpineBox } from '#lib/photos.ts';
	import { docked, toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	type Change = Schemas['ChangeOut'];
	type Value = unknown;

	let { data, params }: PageProps = $props();
	const lib = $derived(data.library);

	let detail = $state<Schemas['ChangeSetDetail'] | null>(null);
	let error = $state('');
	const selected = new SvelteSet<string>();
	let comment = $state('');
	let busy = $state(false);

	async function load() {
		try {
			detail = await api(
				client.GET('/api/v1/libraries/{library_id}/change-sets/{set_id}', {
					params: { path: { library_id: lib.id, set_id: params.set } }
				})
			);
			void refreshPending();
			for (const id of [...selected]) {
				if (!detail.changes.some((c) => c.id === id && open(c))) selected.delete(id);
			}
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void params.set;
		detail = null;
		selected.clear();
		untrack(load);
	});

	const open = (c: Change) => c.status === 'pending' || c.status === 'conflict';
	const openChanges = $derived(detail?.changes.filter(open) ?? []);
	const manage = $derived(canManage());

	// ------------------------------------------------------------ values
	const byRef = $derived(
		Object.fromEntries((detail?.changes ?? []).filter((c) => c.ref).map((c) => [c.ref!, c]))
	);
	const ENUMS: Record<string, (v: string) => string> = {
		format: formatLabel,
		condition: conditionLabel,
		ownership: ownershipLabel,
		audience: audienceLabel,
		genres: genreLabel,
		role: workRoleLabel
	};
	/** A change's label; new editions and copies are named after the record they belong to. */
	function labelOf(c: Change | undefined, depth = 0): string {
		if (!c) return '';
		if (c.label) return c.label;
		const dep = c.depends_on.map((r) => byRef[r]).find(Boolean);
		return (depth < 5 && labelOf(dep, depth + 1)) || entityLabel(c.entity_type);
	}
	const applied = (c: Change) => c.status === 'approved' || c.status === 'modified';
	const percent = (v: number) => new Intl.NumberFormat(getLocale(), { style: 'percent' }).format(v);

	function show(v: Value, key = ''): string {
		if (v === null || v === undefined || v === '') return '—';
		if (key === 'spine_box' && isSpineBox(v)) return m.spine_box_marked();
		if (typeof v === 'boolean') return v ? m.yes() : m.no();
		if (typeof v === 'number') {
			return new Intl.NumberFormat(getLocale(), {
				useGrouping: key !== '' && !/year/.test(key)
			}).format(v);
		}
		if (typeof v === 'string') {
			if (v.startsWith('$ref:')) {
				const dep = byRef[v.slice(5)];
				if (dep && applied(dep)) return labelOf(dep);
				return m.proposal_new_record({ name: labelOf(dep) || v.slice(5) });
			}
			if (detail?.labels[v]) return detail.labels[v];
			return ENUMS[key]?.(v) ?? v;
		}
		if (Array.isArray(v)) return v.length ? v.map((x) => show(x, key)).join(', ') : '—';
		if (typeof v === 'object') {
			return Object.entries(v as Record<string, Value>)
				.filter(([, x]) => x !== null && x !== undefined && x !== '')
				.map(([k, x]) =>
					k.endsWith('_id') || k === 'name' || k === 'title'
						? show(x, k)
						: k === 'role'
							? `(${show(x, k)})`
							: `${fieldLabel(k)}: ${show(x, k)}`
				)
				.join(' ');
		}
		return String(v);
	}

	const same = (a: Value, b: Value) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

	type Row = { key: string; before?: Value; current?: Value; proposed: Value };
	function rows(c: Change): Row[] {
		const values = (applied(c) ? (c.applied_data ?? c.data) : c.data) ?? {};
		return Object.entries(values).map(([key, proposed]) => ({
			key,
			before: c.op === 'create' ? undefined : c.before?.[key],
			current: c.op === 'create' ? undefined : c.current?.[key],
			proposed
		}));
	}
	const showCurrent = (c: Change) => open(c) && c.conflict && c.current !== null;

	// ------------------------------------------------------------ selection
	function withDependencies(c: Change, out = new Set<string>()): Set<string> {
		if (out.has(c.id)) return out;
		out.add(c.id);
		for (const ref of c.depends_on) {
			const dep = byRef[ref];
			if (dep && open(dep)) withDependencies(dep, out);
		}
		return out;
	}
	function toggle(c: Change, on: boolean) {
		if (on) for (const id of withDependencies(c)) selected.add(id);
		else selected.delete(c.id);
	}
	const allSelected = $derived(
		openChanges.length > 0 && openChanges.every((c) => selected.has(c.id))
	);
	function toggleAll(on: boolean) {
		selected.clear();
		if (on) for (const c of openChanges) selected.add(c.id);
	}
	let threshold = $state('');
	function selectConfident() {
		if (!threshold) return;
		const min = Number(threshold);
		selected.clear();
		for (const c of openChanges) {
			if ((c.confidence ?? 0) >= min) for (const id of withDependencies(c)) selected.add(id);
		}
	}

	// ------------------------------------------------------------ decisions
	async function approve(
		ids: string[],
		extra: { overrides?: Record<string, Record<string, Value>>; force?: boolean } = {}
	): Promise<boolean> {
		busy = true;
		try {
			const r = await api(
				client.POST('/api/v1/libraries/{library_id}/proposals/approve', {
					params: { path: { library_id: lib.id } },
					body: {
						change_ids: ids,
						overrides: extra.overrides ?? {},
						force: extra.force ?? false,
						comment: comment.trim() || null
					}
				})
			);
			if (r.applied.length) toast(m.proposals_approved({ count: r.applied.length }));
			if (r.conflicts.length) {
				toast(m.proposals_conflicts({ count: r.conflicts.length }), { tone: 'error' });
			}
			comment = '';
			await load();
			return true;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return false;
		} finally {
			busy = false;
		}
	}

	async function reject(ids: string[]) {
		busy = true;
		try {
			const r = await api(
				client.POST('/api/v1/libraries/{library_id}/proposals/reject', {
					params: { path: { library_id: lib.id } },
					body: { change_ids: ids, comment: comment.trim() || null }
				})
			);
			toast(m.proposals_rejected({ count: r.rejected?.length ?? ids.length }));
			comment = '';
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	// ------------------------------------------------------------ keyboard
	// J/K move between changes, X selects, A approves, R rejects, E edits and approves.
	let cursor = $state(-1);
	const cards: HTMLElement[] = $state([]);
	function focusAt(i: number) {
		const n = detail?.changes.length ?? 0;
		if (!n) return;
		cursor = Math.max(0, Math.min(n - 1, i));
		cards[cursor]?.focus();
	}
	/** After a decision: on to the next change that still waits. */
	function advance() {
		const list = detail?.changes ?? [];
		const next = list.findIndex((c, i) => i > cursor && open(c));
		const any = list.findIndex(open);
		if (next >= 0 || any >= 0) focusAt(next >= 0 ? next : any);
	}
	function onkeydown(e: KeyboardEvent) {
		if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || !detail) return;
		if (editOpen || forceOpen) return;
		// typing in a field, or a key meant for a button or link, is not a shortcut
		const target = e.target as HTMLElement | null;
		if (target?.closest('input, textarea, select, button, a, [contenteditable], [role=dialog]')) {
			return;
		}
		const key = e.key.toLowerCase();
		if (key === 'j' || key === 'k') {
			e.preventDefault();
			focusAt(cursor < 0 ? 0 : cursor + (key === 'j' ? 1 : -1));
			return;
		}
		const c = detail.changes[cursor];
		if (!c || !manage || !open(c) || busy) return;
		if (key === 'x') toggle(c, !selected.has(c.id));
		else if (key === 'a') void approve([...withDependencies(c)]).then((ok) => ok && advance());
		else if (key === 'r') void reject([c.id]).then(advance);
		else if (key === 'e' && c.op !== 'delete') startEdit(c);
		else return;
		e.preventDefault();
	}

	let forceTarget = $state<Change | null>(null);
	let forceOpen = $state(false);

	// ------------------------------------------------------------ edit and approve
	type Kind = 'text' | 'number' | 'boolean' | 'json' | 'enum';
	const CHOICES: Record<string, readonly string[]> = {
		format: FORMATS,
		condition: CONDITIONS,
		ownership: OWNERSHIP,
		audience: AUDIENCES
	};
	let editing = $state<Change | null>(null);
	let editOpen = $state(false);
	let fields = $state<{ key: string; kind: Kind; text: string; checked: boolean }[]>([]);
	let editError = $state('');

	function startEdit(c: Change) {
		editing = c;
		editError = '';
		fields = Object.entries(c.data ?? {}).map(([key, v]) => {
			const kind: Kind =
				key in CHOICES && (v === null || typeof v === 'string')
					? 'enum'
					: typeof v === 'boolean'
						? 'boolean'
						: typeof v === 'number'
							? 'number'
							: v === null || typeof v === 'string'
								? 'text'
								: 'json';
			return {
				key,
				kind,
				checked: v === true,
				text: kind === 'json' ? JSON.stringify(v, null, 2) : v === null ? '' : String(v)
			};
		});
		editOpen = true;
	}

	async function saveEdit() {
		if (!editing) return;
		const out: Record<string, Value> = {};
		for (const f of fields) {
			const text = f.text.trim();
			if (f.kind === 'boolean') out[f.key] = f.checked;
			else if (f.kind === 'number') out[f.key] = text === '' ? null : Number(text);
			else if (f.kind === 'text' || f.kind === 'enum') out[f.key] = text === '' ? null : text;
			else {
				try {
					out[f.key] = JSON.parse(text || 'null');
				} catch {
					editError = m.error_invalid_json({ field: fieldLabel(f.key) });
					return;
				}
			}
		}
		const c = editing;
		const ok = await approve([...withDependencies(c)], {
			overrides: { [c.id]: out },
			force: c.conflict
		});
		if (ok) editOpen = false;
	}

	// ------------------------------------------------------------ looks
	const OPS: Record<string, { icon: Component; tone: string }> = {
		create: { icon: Plus, tone: 'bg-success-container text-on-success-container' },
		update: { icon: Pencil, tone: 'bg-primary-tint text-on-primary-tint' },
		move: { icon: MoveRight, tone: 'bg-violet-container text-on-violet-container' },
		delete: { icon: Trash, tone: 'bg-error-container text-on-error-container' }
	};
	const STATUS: Record<string, string> = {
		pending: 'bg-warning-container text-on-warning-container',
		conflict: 'bg-error-container text-on-error-container',
		approved: 'bg-success-container text-on-success-container',
		modified: 'bg-success-container text-on-success-container',
		rejected: 'bg-surface-container text-on-surface',
		withdrawn: 'bg-surface-container text-on-surface',
		expired: 'bg-surface-container text-on-surface'
	};
	const warningText = (w: Record<string, unknown>) =>
		w.code === 'possible_duplicate'
			? m.proposal_possible_duplicate({
					names: ((w.ids as string[]) ?? []).map((id) => detail?.labels[id] ?? '?').join(', ')
				})
			: w.code === 'duplicate_proposal'
				? m.proposal_duplicate_proposal()
				: String(w.code);
	const recordLink = (c: Change) =>
		c.entity_type === 'work' && c.entity_id && c.op !== 'delete' && !(c.op === 'create' && open(c))
			? `/l/${lib.id}/works/${c.entity_id}`
			: null;
</script>

<svelte:head><title>{detail?.title ?? m.nav_proposals()} · Polica</title></svelte:head>
<svelte:window {onkeydown} />

<div class="page max-w-4xl {manage && openChanges.length ? 'pb-40' : ''}">
	<a class="btn-ghost mb-3 -ml-2 min-h-9 px-2 text-label-lg" href="/l/{lib.id}/proposals">
		<ArrowLeft size={18} aria-hidden="true" />{m.back_to_proposals()}
	</a>

	{#if error}
		<Alert>{error}</Alert>
	{:else if detail === null}
		<Spinner />
	{:else}
		<h1 class="mb-1 text-display-sm text-on-surface md:text-headline-lg">{detail.title}</h1>
		{#if detail.summary}<p class="mb-2 text-body-lg text-on-surface-variant">
				{detail.summary}
			</p>{/if}
		<div
			class="mb-5 flex flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant"
		>
			<time datetime={detail.created_at}>{formatDateTime(detail.created_at)}</time>
			{#if detail.created_by_name}<span>
					{m.proposal_author({ name: detail.created_by_name })}
				</span>{/if}
			{#if detail.client_name}<span class="badge bg-violet-container text-on-violet-container">
					{detail.client_name}
				</span>{/if}
		</div>

		{#if !manage && openChanges.length}<Alert tone="info">{m.proposals_readonly()}</Alert>{/if}

		{#if manage && openChanges.length}
			<div class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
				<label class="flex items-center gap-2 text-label-lg">
					<input
						type="checkbox"
						class="size-4 accent-primary-deep"
						checked={allSelected}
						onchange={(e) => toggleAll(e.currentTarget.checked)}
					/>
					{m.select_all()}
				</label>
				<label class="flex items-center gap-2 text-body-md text-on-surface-variant">
					{m.select_confident()}
					<select
						class="input min-h-9 w-auto py-1"
						bind:value={threshold}
						onchange={selectConfident}
					>
						<option value="">—</option>
						{#each [0.9, 0.8, 0.7, 0.5] as t (t)}<option value={String(t)}>
								{percent(t)}
							</option>{/each}
					</select>
				</label>
			</div>
		{/if}

		{#if manage && openChanges.length}
			<p
				class="mb-3 hidden flex-wrap items-center gap-x-3 gap-y-1 text-body-sm text-on-surface-variant pointer-fine:flex"
			>
				<span>{m.shortcuts()}:</span>
				<span><kbd class="kbd">J</kbd> <kbd class="kbd">K</kbd> {m.shortcut_move()}</span>
				<span><kbd class="kbd">X</kbd> {m.shortcut_select()}</span>
				<span><kbd class="kbd">A</kbd> {m.approve()}</span>
				<span><kbd class="kbd">R</kbd> {m.reject()}</span>
				<span><kbd class="kbd">E</kbd> {m.edit_and_approve()}</span>
			</p>
		{/if}

		<ol class="flex flex-col gap-3">
			{#each detail.changes as c, i (c.id)}
				{@const op = OPS[c.op] ?? OPS.update!}
				{@const Icon = op.icon}
				{@const link = recordLink(c)}
				<li
					bind:this={cards[i]}
					data-change
					tabindex="-1"
					aria-current={cursor === i ? 'true' : undefined}
					onfocusin={() => (cursor = i)}
					class="card scroll-my-24 p-4 outline-primary-deep focus-visible:outline-2 focus-visible:outline-offset-2 {selected.has(
						c.id
					)
						? 'ring-2 ring-primary'
						: ''} {open(c) ? '' : 'opacity-80'}"
				>
					<div class="flex items-start gap-3">
						{#if manage && open(c)}
							<input
								type="checkbox"
								class="mt-1.5 size-4 shrink-0 accent-primary-deep"
								aria-label={m.select_change({ name: labelOf(c) })}
								checked={selected.has(c.id)}
								onchange={(e) => toggle(c, e.currentTarget.checked)}
							/>
						{/if}
						<div class="min-w-0 flex-1">
							<div class="flex flex-wrap items-center gap-2">
								<span class="badge inline-flex items-center gap-1 {op.tone}">
									<Icon size={14} aria-hidden="true" />{opLabel(c.op)}
								</span>
								<span class="text-body-md text-on-surface-variant">
									{entityLabel(c.entity_type)}
								</span>
								{#if link}
									<a class="text-title-md text-on-surface hover:underline" href={link}>
										{labelOf(c)}
									</a>
								{:else}
									<span class="text-title-md text-on-surface">{labelOf(c)}</span>
								{/if}
								<span class="badge ml-auto {STATUS[c.status] ?? ''}">
									{changeStatusLabel(c.status)}
								</span>
							</div>

							<div class="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-body-sm text-on-surface-variant">
								{#if c.confidence !== null}<span>
										{m.proposal_confidence({ value: percent(c.confidence) })}
									</span>{/if}
								{#if c.decided_at}<span>
										{m.proposal_decided_on({ date: formatDateTime(c.decided_at) })}
									</span>{/if}
							</div>

							{#if c.reason}
								<p class="mt-2 text-body-md text-on-surface">
									<span class="text-on-surface-variant">{m.proposal_reason()}:</span>
									{c.reason}
								</p>
							{/if}
							{#if c.evidence}
								<details class="mt-1 text-body-sm text-on-surface-variant">
									<summary class="cursor-pointer">{m.proposal_evidence()}</summary>
									<p class="mt-1 whitespace-pre-line">{c.evidence}</p>
								</details>
							{/if}

							{#if open(c)}
								<div class="mt-2 flex flex-col gap-1 text-body-sm">
									{#if c.conflict}
										<p class="flex items-start gap-1.5 text-error">
											<AlertTriangle size={16} class="mt-0.5 shrink-0" aria-hidden="true" />
											{c.current === null ? m.proposal_missing() : m.proposal_conflict()}
										</p>
									{/if}
									{#each c.warnings ?? [] as w, i (i)}
										<p class="flex items-start gap-1.5 text-on-warning-container">
											<AlertTriangle size={16} class="mt-0.5 shrink-0" aria-hidden="true" />
											{warningText(w)}
										</p>
									{/each}
									{#if c.depends_on.length}
										<p class="text-on-surface-variant">
											{m.proposal_depends({
												names: c.depends_on.map((r) => labelOf(byRef[r]) || r).join(', ')
											})}
										</p>
									{/if}
									{#if c.stale}
										<p class="flex items-start gap-1.5 text-on-surface-variant">
											<Clock size={16} class="mt-0.5 shrink-0" aria-hidden="true" />
											{m.proposal_stale()}
										</p>
									{/if}
								</div>
							{/if}

							{#if c.op !== 'delete' && rows(c).length}
								<div class="mt-3 overflow-x-auto">
									<table class="w-full text-left text-body-md">
										<thead class="text-label-md text-on-surface-variant">
											<tr>
												<th class="py-1 pr-3 font-medium">{m.diff_field()}</th>
												{#if c.op !== 'create'}<th class="py-1 pr-3 font-medium">
														{m.diff_before()}
													</th>{/if}
												{#if showCurrent(c)}<th class="py-1 pr-3 font-medium">
														{m.diff_current()}
													</th>{/if}
												<th class="py-1 font-medium">
													{applied(c) ? m.diff_applied() : m.diff_proposed()}
												</th>
											</tr>
										</thead>
										<tbody>
											{#each rows(c) as r (r.key)}
												{@const changed = c.op === 'create' || !same(r.before, r.proposed)}
												<tr class="border-t border-outline-variant align-top">
													<th scope="row" class="py-1.5 pr-3 font-normal text-on-surface-variant">
														{fieldLabel(r.key)}
													</th>
													{#if c.op !== 'create'}
														<td
															class="py-1.5 pr-3 text-on-surface-variant {changed
																? 'line-through'
																: ''}"
														>
															{show(r.before, r.key)}
														</td>
													{/if}
													{#if showCurrent(c)}
														<td
															class="py-1.5 pr-3 {same(r.current, r.before)
																? 'text-on-surface-variant'
																: 'font-semibold text-error'}"
														>
															{show(r.current, r.key)}
														</td>
													{/if}
													<td
														class="py-1.5 {changed
															? 'font-semibold text-on-surface'
															: 'text-on-surface-variant'}"
													>
														{#if changed && c.op !== 'create'}<span
																class="rounded-sm bg-success-container px-1 text-on-success-container"
															>
																{show(r.proposed, r.key)}
															</span>{:else}{show(r.proposed, r.key)}{/if}
													</td>
												</tr>
											{/each}
										</tbody>
									</table>
								</div>
							{/if}

							{#if c.entity_type === 'item' && c.op !== 'delete' && isSpineBox(rows(c).find((r) => r.key === 'spine_box')?.proposed)}
								<SpineCrop
									libraryId={lib.id}
									box={rows(c).find((r) => r.key === 'spine_box')!.proposed as SpineBox}
									title={labelOf(c)}
								/>
							{/if}

							{#if c.comment}
								<p class="mt-2 text-body-sm text-on-surface-variant">„{c.comment}“</p>
							{/if}

							{#if manage && open(c)}
								<div class="mt-3 flex flex-wrap gap-2">
									{#if c.conflict && c.current !== null}
										<button
											class="btn-outline min-h-9 px-3"
											disabled={busy}
											onclick={() => {
												forceTarget = c;
												forceOpen = true;
											}}
										>
											{m.apply_anyway()}
										</button>
									{/if}
									{#if c.op !== 'delete'}
										<button
											class="btn-ghost min-h-9 px-3"
											disabled={busy}
											onclick={() => startEdit(c)}
										>
											<Pencil size={16} aria-hidden="true" />{m.edit_and_approve()}
										</button>
									{/if}
								</div>
							{/if}
						</div>
					</div>
				</li>
			{/each}
		</ol>
	{/if}
</div>

{#if manage && openChanges.length}
	<div
		class="fixed inset-x-0 bottom-[calc(5rem+env(safe-area-inset-bottom)+var(--player-h))] z-20 lg:bottom-[calc(1.5rem+var(--player-h))] lg:left-60"
		role="region"
		aria-label={m.selected_count({ count: selected.size })}
	>
		<!-- same width and padding as the page, so the bar lines up with the cards -->
		<div
			use:docked
			class="mx-4 flex max-w-[calc(56rem-2rem)] flex-wrap md:mx-6 md:max-w-[calc(56rem-3rem)] 2xl:mx-8 2xl:max-w-[calc(56rem-4rem)] items-center gap-2 rounded-lg border border-outline-variant bg-surface p-3 shadow-pop"
		>
			<span class="text-label-lg text-on-surface">
				{m.selected_count({ count: selected.size })}
			</span>
			<input
				class="input min-h-10 min-w-40 flex-1"
				maxlength="2000"
				placeholder={m.decision_comment()}
				aria-label={m.decision_comment()}
				bind:value={comment}
			/>
			<button
				class="btn-outline max-sm:flex-1"
				disabled={busy || selected.size === 0}
				onclick={() => reject([...selected])}
			>
				<X size={18} aria-hidden="true" />{m.reject()}
			</button>
			<button
				class="btn-primary max-sm:flex-1"
				disabled={busy || selected.size === 0}
				onclick={() => approve([...selected])}
			>
				<Check size={18} aria-hidden="true" />{m.approve()}
			</button>
		</div>
	</div>
{/if}

<Confirm
	bind:open={forceOpen}
	title={m.apply_anyway()}
	text={m.apply_anyway_text()}
	confirmLabel={m.apply_anyway()}
	onconfirm={async () => {
		if (forceTarget) await approve([...withDependencies(forceTarget)], { force: true });
		forceOpen = false;
	}}
/>

<Modal
	bind:open={editOpen}
	title={m.edit_and_approve()}
	description={labelOf(editing ?? undefined)}
	wide
>
	{#snippet children()}
		<div class="flex flex-col gap-4">
			{#if editError}<Alert>{editError}</Alert>{/if}
			{#each fields as f, i (f.key)}
				<div>
					{#if f.kind === 'boolean'}
						<label class="flex items-center gap-2 text-body-lg">
							<input
								type="checkbox"
								class="size-4 accent-primary-deep"
								bind:checked={fields[i]!.checked}
							/>
							{fieldLabel(f.key)}
						</label>
					{:else}
						<label class="label" for="edit-{f.key}">{fieldLabel(f.key)}</label>
						{#if f.kind === 'enum'}
							<select id="edit-{f.key}" class="input" bind:value={fields[i]!.text}>
								<option value="">—</option>
								{#each CHOICES[f.key] ?? [] as o (o)}<option value={o}>
										{show(o, f.key)}
									</option>{/each}
							</select>
						{:else if f.kind === 'json'}
							<textarea
								id="edit-{f.key}"
								class="input min-h-24 font-mono text-body-sm"
								aria-describedby="edit-{f.key}-hint"
								bind:value={fields[i]!.text}></textarea>
							<p id="edit-{f.key}-hint" class="mt-1 text-body-sm text-on-surface-variant">
								{m.json_value()}
							</p>
						{:else}
							<input
								id="edit-{f.key}"
								class="input"
								inputmode={f.kind === 'number' ? 'decimal' : undefined}
								bind:value={fields[i]!.text}
							/>
						{/if}
					{/if}
				</div>
			{/each}
		</div>
	{/snippet}
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (editOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" disabled={busy} onclick={saveEdit}>
			<Check size={18} aria-hidden="true" />{m.approve()}
		</button>
	{/snippet}
</Modal>
