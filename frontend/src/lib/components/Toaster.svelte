<script lang="ts">
	import { dismiss, dock, toasts } from '../toasts.svelte.ts';
	import UpdateNotice from './UpdateNotice.svelte';
</script>

<div
	class="pointer-events-none fixed inset-x-0 bottom-[calc(5rem+env(safe-area-inset-bottom)+var(--dock))] z-50 flex flex-col items-center gap-2 px-4 transition-[bottom] duration-200 lg:bottom-[calc(1.5rem+var(--dock))] lg:left-60"
	style:--dock="{dock.height ? dock.height + 12 : 0}px"
	aria-live="polite"
>
	<UpdateNotice />
	{#each toasts as t (t.id)}
		<div
			class="pointer-events-auto flex max-w-md items-center gap-3 rounded-md px-4 py-3 text-body-md shadow-pop animate-enter {t.tone ===
			'error'
				? 'bg-error-container text-on-error-container'
				: 'bg-on-surface text-surface'}"
			role={t.tone === 'error' ? 'alert' : 'status'}
		>
			<span>{t.text}</span>
			{#if t.action}
				<button
					class="rounded-sm px-2 py-1 text-label-lg text-accent underline-offset-2 hover:underline"
					onclick={async () => {
						const a = t.action!;
						dismiss(t.id);
						await a.run();
					}}
				>
					{t.action.label}
				</button>
			{/if}
		</div>
	{/each}
</div>
