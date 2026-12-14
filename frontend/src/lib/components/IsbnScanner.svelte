<script lang="ts">
	import CameraOff from '@lucide/svelte/icons/camera-off';
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * Camera barcode scanner using the browser's BarcodeDetector (Chrome, Edge,
	 * Android, Safari 17+). Reports EAN-13 codes that are ISBNs (978/979…).
	 */
	let { ondetect, paused = false }: { ondetect: (isbn: string) => void; paused?: boolean } =
		$props();

	type Detector = { detect: (src: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
	type DetectorCtor = new (opts: { formats: string[] }) => Detector;

	const Ctor = (globalThis as unknown as { BarcodeDetector?: DetectorCtor }).BarcodeDetector;
	let video: HTMLVideoElement | undefined = $state();
	let error = $state(Ctor ? '' : m.scan_unsupported());
	let last = '';
	let lastAt = 0;

	$effect(() => {
		if (!Ctor || !video) return;
		const detector = new Ctor({ formats: ['ean_13'] });
		let stream: MediaStream | undefined;
		let stopped = false;
		let timer: ReturnType<typeof setTimeout>;

		const loop = async () => {
			if (stopped) return;
			if (!paused && video && video.readyState >= 2) {
				try {
					for (const code of await detector.detect(video)) {
						const v = code.rawValue;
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
			timer = setTimeout(loop, 200);
		};

		navigator.mediaDevices
			?.getUserMedia({ video: { facingMode: 'environment' }, audio: false })
			.then((s) => {
				stream = s;
				if (stopped) return s.getTracks().forEach((t) => t.stop());
				video!.srcObject = s;
				void video!.play();
				void loop();
			})
			.catch(() => (error = m.scan_no_camera()));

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
		<video bind:this={video} class="aspect-[4/3] w-full object-cover" playsinline muted></video>
		<div class="pointer-events-none absolute inset-0 flex items-center justify-center">
			<div
				class="h-1/3 w-3/4 rounded-md border-2 border-accent/90 shadow-[0_0_0_9999px_rgb(0_0_0/0.35)]"
			></div>
		</div>
		<p class="absolute inset-x-0 bottom-3 text-center text-label-md text-white">{m.scan_hint()}</p>
	</div>
{/if}
