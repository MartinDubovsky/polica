<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { today } from '#lib/dates.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Rating from './Rating.svelte';

	/** At the end of a book: write down that it is finished, with a rating. */
	let {
		libraryId,
		reading,
		onclose
	}: { libraryId: string; reading: Schemas['ReadingOut']; onclose: () => void } = $props();

	let rated = $state<number | null>();
	const rating = $derived(rated === undefined ? reading.rating : rated);

	async function finish() {
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/readings/{entity_id}', {
					params: { path: { library_id: libraryId, entity_id: reading.id } },
					body: { status: 'finished', finished_on: today(), rating, version: reading.version }
				})
			);
			toast(m.reader_finished_done());
			onclose();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
</script>

<section class="flex flex-col gap-3" aria-label={m.reader_finished_title()}>
	<div class="flex items-center gap-2">
		<h2 class="flex-1 text-headline-md">{m.reader_finished_title()}</h2>
		<button class="btn-icon -my-2 -mr-2" aria-label={m.close()} onclick={onclose}>
			<X size={20} />
		</button>
	</div>
	<div class="flex flex-wrap items-center justify-between gap-3">
		<Rating size={26} value={rating} onchange={(v) => (rated = v)} />
		<button class="btn-primary" onclick={finish}>{m.reader_finished_save()}</button>
	</div>
</section>
