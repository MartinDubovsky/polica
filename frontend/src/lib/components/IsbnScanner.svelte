<script lang="ts">
	import CameraOff from '@lucide/svelte/icons/camera-off';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import { getDecoder } from '#lib/barcode.ts';
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * Camera barcode scanner for phones and computers (Android, iPhone, desktop).
	 * Reports EAN-13 codes that are ISBNs (978/979…).
	 */
	let { ondetect, paused = false }: { ondetect: (isbn: string) => void; paused?: boolean } =
		$props();

	let video: HTMLVideoElement | undefined = $state();
	let error = $state('');
	let ready = $state(false);
	let last = '';
	let lastAt = 0;

	$effect(() => {
		if (!video) return;
		const el = video;
		let stream: MediaStream | undefined;
		let stopped = false;
		let timer: ReturnType<typeof setTimeout>;

		const start = async () => {
			if (!navigator.mediaDevices?.getUserMedia) {
				error = m.scan_no_camera();
				return;
			}
			const [decode, s] = await Promise.all([
				getDecoder(),
				navigator.mediaDevices.getUserMedia({
					// a sharper picture reads small barcodes better
					video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } },
					audio: false
				})
			]);
			stream = s;
			if (stopped) return s.getTracks().forEach((t) => t.stop());
			if (!decode) {
				error = m.scan_unsupported();
				return s.getTracks().forEach((t) => t.stop());
			}
			el.srcObject = s;
			await el.play().catch(() => {});
			ready = true;
			const loop = async () => {
				if (stopped) return;
				if (!paused && el.readyState >= 2) {
					try {
						for (const v of await decode(el)) {
							const now = Date.now();
							if (/^97[89]\d{10}$/.test(v) && (v !== last || now - lastAt > 4000)) {
								last = v;
								lastAt = now;
								navigator.vibrate?.(60);
								ondetect(v);
								break;
							}
						}
					} catch {
						/* frame not ready */
					}
				}
				timer = setTimeout(loop, 150);
			};
			void loop();
		};
		start().catch(() => (error = m.scan_no_camera()));

		return () => {
			stopped = true;
			clearTimeout(timer);
			stream?.getTracks().forEach((t) => t.stop());
		};
	});
</script>

{#if error}
	<div
		class="flex items-center gap-3 rounded-md bg-surface-container-low p-4 text-body-md text-on-surface-variant"
	>
		<CameraOff size={20} aria-hidden="true" />
		{error}
	</div>
{:else}
	<div class="relative overflow-hidden rounded-lg bg-on-surface">
		<!-- svelte-ignore a11y_media_has_caption -->
		<video
			bind:this={video}
			class="aspect-[4/3] w-full object-cover transition-opacity duration-200 {ready
				? 'opacity-100'
				: 'opacity-0'}"
			playsinline
			muted
		></video>
		{#if !ready}
			<div class="absolute inset-0 flex items-center justify-center text-white/80">
				<LoaderCircle size={28} class="animate-spin" aria-hidden="true" />
			</div>
		{/if}
		<div class="pointer-events-none absolute inset-0 flex items-center justify-center">
			<div
				class="h-1/3 w-3/4 rounded-md border-2 border-accent/90 shadow-[0_0_0_9999px_rgb(0_0_0/0.35)]"
			></div>
		</div>
		<p class="absolute inset-x-0 bottom-3 text-center text-label-md text-white">{m.scan_hint()}</p>
	</div>
{/if}
