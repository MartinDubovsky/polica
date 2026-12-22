<script lang="ts">
	import { goto } from '$app/navigation';
	import { addModes, type AddMode } from '#lib/addModes.ts';
	import { primeSound } from '#lib/beep.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Modal from './Modal.svelte';

	/** Ways of adding a book on a phone, the quickest first. */
	let { open = $bindable(false), base }: { open?: boolean; base: string } = $props();

	function choose(mode: AddMode) {
		// the tap that opens the scanner also allows its confirmation tone
		if (mode === 'scan') primeSound();
		open = false;
		void goto(`${base}/add?mode=${mode}`);
	}
</script>

<Modal bind:open title={m.add_book()}>
	<ul class="flex flex-col gap-2">
		{#each addModes as o, i (o.mode)}
			{@const Icon = o.icon}
			<li>
				<button
					class="flex min-h-16 w-full items-center gap-4 rounded-md px-4 py-2.5 text-left transition-colors duration-120 {i ===
					0
						? 'bg-primary-deep text-on-primary-deep'
						: 'bg-surface-container-low text-on-surface hover:bg-surface-container'}"
					onclick={() => choose(o.mode)}
				>
					<Icon
						size={26}
						class="shrink-0 {i === 0 ? '' : 'text-primary-deep'}"
						aria-hidden="true"
					/>
					<span class="min-w-0">
						<span class="block text-title-md">{o.title()}</span>
						<span class="block text-body-sm {i === 0 ? '' : 'text-on-surface-variant'}">
							{o.text()}
						</span>
					</span>
				</button>
			</li>
		{/each}
	</ul>
</Modal>
