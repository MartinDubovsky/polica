<script lang="ts">
	import BookCheck from '@lucide/svelte/icons/book-check';
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { formatDay, today } from '#lib/dates.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import Rating from '../Rating.svelte';
	import ReadingEdit from '../ReadingEdit.svelte';

	type Reading = Schemas['ReadingOut'];

	/** Readings of one work: who read it, when, how they liked it. */
	let {
		libraryId,
		workId,
		readings,
		people,
		me,
		onchange
	}: {
		libraryId: string;
		workId: string;
		readings: Reading[];
		people: Person[];
		me: Person | null;
		onchange: () => void | Promise<void>;
	} = $props();

	const name = (id: string) => people.find((p) => p.id === id)?.name ?? '?';
	const roleLabel = (r: string | null | undefined) =>
		({
			listener: m.reading_role_listener(),
			read_aloud: m.reading_role_read_aloud(),
			together: m.reading_role_together()
		})[r ?? ''] ?? '';
	const statusLabel = (s: string) =>
		({
			reading: m.reading_status_reading(),
			finished: m.reading_status_finished(),
			abandoned: m.reading_status_abandoned()
		})[s] ?? s;
	const statusClass = (s: string) =>
		s === 'finished'
			? 'bg-success-container text-on-success-container'
			: s === 'reading'
				? 'bg-primary-tint text-on-primary-tint'
				: 'bg-surface-container text-on-surface-variant';

	const mine = $derived(
		me ? readings.filter((r) => (r.participants ?? []).some((p) => p.person_id === me.id)) : []
	);
	const myOpen = $derived(mine.find((r) => r.status === 'reading') ?? null);

	function period(r: Reading): string {
		const a = formatDay(r.started_on, r.started_precision ?? 'day');
		const b = formatDay(r.finished_on, r.finished_precision ?? 'day');
		if (r.status === 'reading') return a ? m.reading_since({ date: a }) : '';
		return a && b && a !== b ? `${a} – ${b}` : b || a;
	}

	let dialog = $state<{ open: boolean; reading: Reading | null }>({ open: false, reading: null });

	async function startReading() {
		if (!me) return;
		try {
			await api(
				client.POST('/api/v1/libraries/{library_id}/readings', {
					params: { path: { library_id: libraryId } },
					body: {
						work_id: workId,
						participants: [{ person_id: me.id, role: 'reader' }],
						started_on: today()
					}
				})
			);
			toast(m.reading_started_toast());
			await onchange();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function finish(r: Reading) {
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/readings/{entity_id}', {
					params: { path: { library_id: libraryId, entity_id: r.id } },
					body: { status: 'finished', finished_on: today(), version: r.version }
				})
			);
			await onchange();
			dialog = {
				open: true,
				reading: readings.find((x) => x.id === r.id) ?? null
			};
			toast(m.reading_finished_toast());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function remove(r: Reading) {
		const path = { library_id: libraryId, entity_id: r.id };
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/readings/{entity_id}', {
					params: { path, query: { version: r.version } }
				})
			);
			await onchange();
			toast(m.reading_deleted(), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/readings/{entity_id}/restore', {
								params: { path }
							})
						).catch((e) => toast(errorMessage(e), { tone: 'error' }));
						await onchange();
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
</script>

<section class="mt-4" aria-labelledby="readings-h">
	<div class="mb-3 flex min-h-9 flex-wrap items-center justify-end gap-2">
		<!-- the tab names the section -->
		<h2 id="readings-h" class="sr-only">{m.readings()}</h2>
		{#if canEdit()}
			<div class="flex flex-wrap gap-2">
				{#if me && !myOpen}
					<button class="btn-outline min-h-9" onclick={startReading}>
						<BookOpen size={16} aria-hidden="true" />{m.reading_start()}
					</button>
				{/if}
				<button
					class="btn-ghost min-h-9 px-2"
					onclick={() => (dialog = { open: true, reading: null })}
				>
					<Plus size={16} aria-hidden="true" />{m.reading_add()}
				</button>
			</div>
		{/if}
	</div>

	{#if readings.length === 0}
		<p class="text-body-md text-on-surface-variant">{m.readings_none()}</p>
	{:else}
		<ul
			class="flex flex-col divide-y divide-outline-variant rounded-lg border border-outline-variant bg-surface"
		>
			{#each readings as r (r.id)}
				<li class="flex flex-wrap items-start gap-x-4 gap-y-1.5 px-4 py-3">
					<div class="min-w-0 flex-1">
						<div class="flex flex-wrap items-center gap-2">
							<span class="text-label-lg text-on-surface">
								{(r.participants ?? [])
									.map(
										(p) => name(p.person_id) + (roleLabel(p.role) ? ` (${roleLabel(p.role)})` : '')
									)
									.join(', ')}
							</span>
							<span class="badge {statusClass(r.status ?? '')}">{statusLabel(r.status ?? '')}</span>
							<Rating value={r.rating} size={16} />
						</div>
						<div class="mt-0.5 text-body-sm text-on-surface-variant">
							{period(r)}{#if r.status === 'reading' && r.progress_page}&nbsp;· {m.reading_at_page({
									n: r.progress_page
								})}{/if}
						</div>
						{#if r.review}
							<p class="mt-1 text-body-md whitespace-pre-line text-on-surface">{r.review}</p>
						{/if}
					</div>
					{#if canEdit()}
						<div class="flex items-center gap-1">
							{#if r.status === 'reading'}
								<button class="btn-ghost min-h-8 px-2 text-label-md" onclick={() => finish(r)}>
									<BookCheck size={16} aria-hidden="true" />{m.reading_mark_finished()}
								</button>
							{/if}
							<button
								class="btn-icon size-8"
								aria-label={m.reading_edit()}
								onclick={() => (dialog = { open: true, reading: r })}
							>
								<Pencil size={15} />
							</button>
							<button
								class="btn-icon size-8"
								aria-label={m.reading_delete()}
								onclick={() => remove(r)}
							>
								<Trash size={15} />
							</button>
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</section>

{#if canEdit()}
	<ReadingEdit
		bind:open={dialog.open}
		{libraryId}
		{workId}
		reading={dialog.reading}
		{people}
		defaultPerson={me?.id}
		onsaved={onchange}
	/>
{/if}
