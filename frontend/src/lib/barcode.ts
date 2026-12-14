/**
 * Reads ISBN barcodes (EAN-13) from camera frames and photos.
 *
 * The browser's own BarcodeDetector is used where it exists, but it is not
 * trusted alone: in some browsers (Safari on iPhone) it exists and yet finds
 * nothing in live video. ZXing compiled to WebAssembly, served by this server,
 * takes over whenever there is no detector or the detector keeps finding nothing.
 */
import wasmUrl from 'zxing-wasm/reader/zxing_reader.wasm?url';

export type Decoder = (video: HTMLVideoElement) => Promise<string[]>;

type Native = { detect: (src: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
type NativeCtor = {
	new (opts: { formats: string[] }): Native;
	getSupportedFormats?: () => Promise<string[]>;
};
type ZxRead = (image: ImageData, whole: boolean) => Promise<string[]>;

async function native(): Promise<Native | null> {
	const Ctor = (globalThis as unknown as { BarcodeDetector?: NativeCtor }).BarcodeDetector;
	if (!Ctor) return null;
	try {
		const formats = (await Ctor.getSupportedFormats?.()) ?? ['ean_13'];
		if (!formats.includes('ean_13')) return null;
		return new Ctor({ formats: ['ean_13'] });
	} catch {
		return null;
	}
}

let zxing: Promise<ZxRead | null> | null = null;

/** ZXing, loaded once (about 1 MB) and only when needed; null if it cannot run. */
function loadZxing(): Promise<ZxRead | null> {
	zxing ??= (async () => {
		const { prepareZXingModule, readBarcodes } = await import('zxing-wasm/reader');
		await prepareZXingModule({
			overrides: {
				locateFile: (path: string, prefix: string) =>
					path.endsWith('.wasm') ? wasmUrl : prefix + path
			},
			fireImmediately: true
		});
		const read: ZxRead = async (image, whole) =>
			(
				await readBarcodes(image, {
					formats: ['EAN13'],
					tryHarder: true,
					// the whole picture may hold the book turned sideways
					tryRotate: whole,
					maxNumberOfSymbols: 1
				})
			)
				.filter((r) => r.isValid)
				.map((r) => r.text);
		return read;
	})().catch(() => null);
	return zxing;
}

const canvas = () => document.createElement('canvas');

/** Pixels of a source, cut to (sx, sy, sw, sh) and scaled to at most `max` px wide. */
function pixels(
	c: HTMLCanvasElement,
	src: CanvasImageSource,
	[sx, sy, sw, sh]: [number, number, number, number],
	max: number
): ImageData {
	const scale = Math.min(1, max / Math.max(sw, sh));
	c.width = Math.max(1, Math.round(sw * scale));
	c.height = Math.max(1, Math.round(sh * scale));
	const ctx = c.getContext('2d', { willReadFrequently: true })!;
	ctx.drawImage(src, sx, sy, sw, sh, 0, 0, c.width, c.height);
	return ctx.getImageData(0, 0, c.width, c.height);
}

/** A decoder for live video (null if this browser cannot read barcodes at all). */
export async function getDecoder(): Promise<Decoder | null> {
	const detector = await native();
	let zx: ZxRead | null = null;
	const useZxing = () => loadZxing().then((r) => (zx = r));
	if (!detector && !(await useZxing())) return null;

	const c = canvas();
	let misses = 0;
	let frame = 0;
	return async (video) => {
		const vw = video.videoWidth;
		const vh = video.videoHeight;
		if (!vw || !vh) return [];
		if (detector) {
			try {
				const found = (await detector.detect(video)).map((b) => b.rawValue);
				if (found.length) {
					misses = 0;
					return found;
				}
			} catch {
				/* fall through to ZXing */
			}
			// about two seconds without a code: get ZXing ready next to the detector
			if (++misses === 12) void useZxing();
		}
		if (!zx) return [];
		// mostly the band around the guide frame (fast, sharp); every third frame the whole picture
		const whole = frame++ % 3 === 2;
		const area: [number, number, number, number] = whole
			? [0, 0, vw, vh]
			: [vw * 0.05, vh * 0.25, vw * 0.9, vh * 0.5];
		return zx(pixels(c, video, area, whole ? 1600 : 1280), whole);
	};
}

/** Barcodes in a photo (taken with the phone's own camera app, which focuses up close). */
export async function readPhoto(file: Blob): Promise<string[]> {
	const zx = await loadZxing();
	if (!zx) return [];
	const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' });
	try {
		return await zx(pixels(canvas(), bmp, [0, 0, bmp.width, bmp.height], 2000), true);
	} finally {
		bmp.close();
	}
}
