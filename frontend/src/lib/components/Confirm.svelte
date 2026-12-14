<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Modal from './Modal.svelte';

	let {
		open = $bindable(false),
		title,
		text,
		confirmLabel,
		danger = false,
		onconfirm
	}: {
		open?: boolean;
		title: string;
		text?: string;
		confirmLabel: string;
		danger?: boolean;
		onconfirm: () => void | Promise<void>;
	} = $props();
	let busy = $state(false);
</script>

<Modal bind:open {title} description={text}>
	{#snippet children()}{/snippet}
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button
			class={danger ? 'btn-danger' : 'btn-primary'}
			disabled={busy}
			onclick={async () => {
				busy = true;
				try {
					await onconfirm();
					open = false;
				} finally {
					busy = false;
				}
			}}
		>
			{confirmLabel}
		</button>
	{/snippet}
</Modal>
