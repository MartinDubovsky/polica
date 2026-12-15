<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import CameraOff from '@lucide/svelte/icons/camera-off';
	import Check from '@lucide/svelte/icons/check';
	import Volume2 from '@lucide/svelte/icons/volume-2';
	import VolumeX from '@lucide/svelte/icons/volume-x';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import { getDecoder, readPhoto } from '#lib/barcode.ts';
	import { beep, primeSound, releaseSound, setSoundOn, soundOn } from '#lib/beep.ts';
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
	// no code for a while: suggest a better distance or a photo
	let slow = $state(false);
	let slowTimer: ReturnType<typeof setTimeout> | undefined;
	const watch = () => {
		clearTimeout(slowTimer);
		slow = false;
		slowTimer = setTimeout(() => (slow = true), 8000);
	};

	// confirmation of a read code: the frame turns green with the ISBN, a tone plays
	let hit = $state('');
	let hitTimer: ReturnType<typeof setTimeout> | undefined;
	let sound = $state(soundOn());
	function confirm(isbn: string) {
		hit = isbn;
		clearTimeout(hitTimer);
		hitTimer = setTimeout(() => (hit = ''), 1600);
		if (sound) beep();
		navigator.vibrate?.(60);
	}
	function toggleSound() {
		sound = !sound;
		setSoundOn(sound);
	}

	// phones allow sound only after a tap: any tap while scanning readies it
	$effect(() => {
		primeSound();
		const prime = () => primeSound();
		document.addEventListener('pointerdown', prime, { capture: true, passive: true });
		return () => {
			document.removeEventListener('pointerdown', prime, { capture: true });
			clearTimeout(hitTimer);
			releaseSound();
		};
	});

	function found(codes: string[]): boolean {
		for (const v of codes) {
			const now = Date.now();
			if (/^97[89]\d{10}$/.test(v) && (v !== last || now - lastAt > 4000)) {
				last = v;
				lastAt = now;
				confirm(v);
				watch();
				ondetect(v);
				return true;
			}
		}
		return false;
	}

	// a photo from the phone's own camera app, which focuses up close
	let reading = $state(false);
	let photoError = $state('');
	async function photo(file: File | undefined) {
		if (!file) return;
		reading = true;
		photoError = '';
		try {
			const codes = await readPhoto(file);
			last = ''; // the same book again on purpose is fine
			if (!found(codes)) photoError = m.scan_photo_none();
		} catch {
			photoError = m.scan_photo_none();
		} finally {
			reading = false;
		}
	}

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
					// the camera's own default size: it works on every phone
					video: { facingMode: { ideal: 'environment' } },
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
			watch();
			const loop = async () => {
				if (stopped) return;
				if (!paused && el.readyState >= 2) {
					try {
						found(await decode(el));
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
			clearTimeout(slowTimer);
			stream?.getTracks().forEach((t) => t.stop());
		};
	});
</script>

<div class="flex flex-col gap-3">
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
					class="flex h-1/3 w-3/4 items-center justify-center rounded-md border-2 shadow-[0_0_0_9999px_rgb(0_0_0/0.35)] transition-colors duration-150 {hit
						? 'border-success bg-success/25'
						: 'border-accent/90'}"
				>
					{#if hit}
						<div
							class="flex animate-pop items-center gap-2 rounded-full bg-success-container py-1.5 pr-4 pl-1.5 text-label-lg text-on-success-container shadow-pop"
						>
							<span
								class="flex size-7 items-center justify-center rounded-full bg-success text-surface"
							>
								<Check size={18} strokeWidth={3} aria-hidden="true" />
							</span>
							<span class="tabular-nums">{hit}</span>
						</div>
					{/if}
				</div>
			</div>
			<button
				type="button"
				class="absolute top-2 right-2 flex size-10 items-center justify-center rounded-full bg-black/40 text-white transition-colors hover:bg-black/60"
				aria-pressed={sound}
				aria-label={m.scan_sound()}
				title={m.scan_sound()}
				onclick={toggleSound}
			>
				{#if sound}<Volume2 size={20} aria-hidden="true" />{:else}<VolumeX
						size={20}
						aria-hidden="true"
					/>{/if}
			</button>
			<p
				class="absolute inset-x-0 bottom-3 px-3 text-center text-label-md text-white"
				aria-live="polite"
			>
				{hit ? m.scan_read({ isbn: hit }) : slow && !paused ? m.scan_slow() : m.scan_hint()}
			</p>
		</div>
	{/if}
	<!-- the camera app focuses up close, live video in a browser often cannot -->
	<label
		class="btn-outline cursor-pointer {error ? '' : 'hidden pointer-coarse:inline-flex'} {slow &&
		!error
			? 'border-primary-deep'
			: ''}"
	>
		{#if reading}<LoaderCircle
				size={18}
				class="animate-spin"
				aria-hidden="true"
			/>{m.scan_photo_reading()}
		{:else}<Camera size={18} aria-hidden="true" />{m.scan_photo()}{/if}
		<input
			type="file"
			accept="image/*"
			capture="environment"
			class="sr-only"
			disabled={reading}
			onchange={(e) => {
				void photo(e.currentTarget.files?.[0]);
				e.currentTarget.value = '';
			}}
		/>
	</label>
	{#if photoError}<p class="text-body-sm text-error" role="alert">{photoError}</p>{/if}
</div>
