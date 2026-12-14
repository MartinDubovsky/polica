<script lang="ts">
	import { dismiss, toasts } from '../toasts.svelte.ts';
</script>

<div
	class="pointer-events-none fixed inset-x-0 bottom-20 z-50 flex flex-col items-center gap-2 px-4 lg:bottom-6"
	aria-live="polite"
>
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
