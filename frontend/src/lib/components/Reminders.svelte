<script lang="ts">
	import Bell from '@lucide/svelte/icons/bell';
	import { DropdownMenu } from 'bits-ui';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { daysBetween, formatDay, today } from '#lib/dates.ts';
	import { m } from '#lib/paraglide/messages.js';

	/** In-app reminders: loans due within a week or overdue. */
	let { libraryId }: { libraryId: string } = $props();

	let rows = $state<Schemas['LoanView'][]>([]);
	$effect(() => {
		void page.url.pathname; // refresh when moving around the app
		api(
			client.GET('/api/v1/libraries/{library_id}/reminders', {
				params: { path: { library_id: libraryId } }
			})
		)
			.then((r) => (rows = r))
			.catch(() => (rows = []));
	});
	const todayIso = today();
	const overdue = $derived(rows.filter((r) => r.loan.due_on! < todayIso).length);

	function text(r: Schemas['LoanView']): string {
		const days = daysBetween(todayIso, r.loan.due_on!);
		if (days < 0) return m.loan_overdue_days({ n: -days });
		if (days === 0) return m.loan_due_today();
		return m.loan_due_in({ date: formatDay(r.loan.due_on), n: days });
	}
</script>

{#if rows.length}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger
			class="relative inline-flex size-10 shrink-0 items-center justify-center rounded-full text-on-surface-variant hover:bg-surface-container-low"
			aria-label={m.reminders_count({ count: rows.length })}
		>
			<Bell size={20} />
			<span
				class="absolute top-1 right-1 flex min-w-4 items-center justify-center rounded-full px-1 text-[0.65rem] leading-4 font-bold {overdue
					? 'bg-error text-on-error'
					: 'bg-accent text-on-accent'}"
				aria-hidden="true"
			>
				{rows.length}
			</span>
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content
				class="z-50 w-80 max-w-[calc(100vw-2rem)] rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
				sideOffset={6}
				align="end"
			>
				<div class="px-3 py-2 text-label-lg">{m.reminders()}</div>
				{#each rows as r (r.loan.id)}
					<DropdownMenu.Item
						class="flex cursor-pointer flex-col rounded-sm px-3 py-2 data-highlighted:bg-surface-container-low"
						onSelect={() => goto(`/l/${libraryId}/works/${r.work.id}`)}
					>
						<span class="truncate text-body-md text-on-surface">
							{r.loan.direction === 'out' ? m.reminder_get_back() : m.reminder_return()}: {r.work
								.title}
						</span>
						<span
							class="text-body-sm {r.loan.due_on! < todayIso
								? 'text-error'
								: 'text-on-surface-variant'}"
						>
							{text(r)}
						</span>
					</DropdownMenu.Item>
				{/each}
				<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
				<DropdownMenu.Item
					class="cursor-pointer rounded-sm px-3 py-2 text-label-lg text-primary-deep data-highlighted:bg-surface-container-low"
					onSelect={() => goto(`/l/${libraryId}/loans`)}
				>
					{m.reminders_all_loans()}
				</DropdownMenu.Item>
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>
{/if}
