/**
 * A short confirmation tone for a scanned barcode, made with Web Audio (no
 * sound file). Phones only let a page play sound after a tap, so `primeSound`
 * is called from taps that lead to the scanner; the tone then plays when a
 * code is read later. The sound can be turned off; the choice is remembered.
 */

const KEY = 'polica.scanSound';

type AudioSessionNav = Navigator & { audioSession?: { type: string } };

let ctx: AudioContext | null = null;

export function soundOn(): boolean {
	try {
		return localStorage.getItem(KEY) !== 'off';
	} catch {
		return true;
	}
}

export function setSoundOn(on: boolean) {
	try {
		localStorage.setItem(KEY, on ? 'on' : 'off');
	} catch {
		/* private mode: the choice lasts until the page closes */
	}
	if (on) primeSound();
}

/** Readies sound; call it from a tap or click. */
export function primeSound() {
	if (!soundOn() || typeof AudioContext === 'undefined') return;
	try {
		// Safari: mix with the music already playing and respect the silent switch
		const session = (navigator as AudioSessionNav).audioSession;
		if (session) session.type = 'ambient';
		ctx ??= new AudioContext();
		if (ctx.state === 'suspended') void ctx.resume();
	} catch {
		ctx = null;
	}
}

/** Two quick rising tones. Does nothing if sound is off or not allowed yet. */
export function beep() {
	if (!soundOn()) return;
	primeSound();
	if (!ctx || ctx.state !== 'running') return;
	const t = ctx.currentTime;
	const tones: [number, number, number][] = [
		[1320, 0, 0.07],
		[1760, 0.08, 0.1]
	];
	for (const [freq, start, length] of tones) {
		const osc = ctx.createOscillator();
		const gain = ctx.createGain();
		osc.type = 'sine';
		osc.frequency.value = freq;
		gain.gain.setValueAtTime(0.0001, t + start);
		gain.gain.exponentialRampToValueAtTime(0.18, t + start + 0.01);
		gain.gain.exponentialRampToValueAtTime(0.0001, t + start + length);
		osc.connect(gain).connect(ctx.destination);
		osc.start(t + start);
		osc.stop(t + start + length + 0.02);
	}
}

/** Lets the audio hardware rest once the scanner is closed. */
export function releaseSound() {
	void ctx?.close().catch(() => {});
	ctx = null;
}
