/**
 * Reads ISBN barcodes (EAN-13) from camera frames and photos.
 *
 * The browser's own BarcodeDetector is used where it exists (Android), but it
 * is not trusted alone: in some browsers it exists and yet finds nothing in
 * live video. ZXing in plain JavaScript takes over whenever there is no
 * detector (Safari on iPhone) or the detector keeps finding nothing. Plain
 * JavaScript rather than WebAssembly: it runs in every browser that can show
 * the camera, with no extra permissions in the content security policy.
 */

export type Decoder = (video: HTMLVideoElement) => Promise<string[]>;

type Native = { detect: (src: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
type NativeCtor = {
	new (opts: { formats: string[] }): Native;
	getSupportedFormats?: () => Promise<string[]>;
};
/** Barcodes in a canvas; `hard` also tries harder and the picture turned sideways. */
type ZxRead = (canvas: HTMLCanvasElement, hard: boolean) => string[];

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

/** ZXing, loaded once and only when needed; null if it cannot run. */
function loadZxing(): Promise<ZxRead | null> {
	zxing ??= import('@zxing/library')
		.then((zx) => {
			const reader = (hard: boolean) => {
				const hints = new Map<number, unknown>([
					[zx.DecodeHintType.POSSIBLE_FORMATS, [zx.BarcodeFormat.EAN_13]]
				]);
				if (hard) hints.set(zx.DecodeHintType.TRY_HARDER, true);
				const r = new zx.MultiFormatReader();
				r.setHints(hints);
				return r;
			};
			const quick = reader(false);
			const thorough = reader(true);
			const read: ZxRead = (canvas, hard) => {
				const bitmap = new zx.BinaryBitmap(
					new zx.HybridBinarizer(new zx.HTMLCanvasElementLuminanceSource(canvas))
				);
				try {
					return [(hard ? thorough : quick).decodeWithState(bitmap).getText()];
				} catch {
					return []; // no barcode in this picture
				}
			};
			return read;
		})
		.catch(() => null);
	return zxing;
}

/** Draws a source into the canvas, scaled to at most `max` px on the longer side. */
function draw(
	c: HTMLCanvasElement,
	src: CanvasImageSource,
	w: number,
	h: number,
	max: number
): HTMLCanvasElement {
	const scale = Math.min(1, max / Math.max(w, h));
	c.width = Math.max(1, Math.round(w * scale));
	c.height = Math.max(1, Math.round(h * scale));
	c.getContext('2d', { willReadFrequently: true })!.drawImage(src, 0, 0, c.width, c.height);
	return c;
}

/** A decoder for live video (null if this browser cannot read barcodes at all). */
export async function getDecoder(): Promise<Decoder | null> {
	const detector = await native();
	let zx: ZxRead | null = null;
	const useZxing = () => loadZxing().then((r) => (zx = r));
	if (!detector && !(await useZxing())) return null;

	const c = document.createElement('canvas');
	let misses = 0;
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
		return zx ? zx(draw(c, video, vw, vh, 1280), false) : [];
	};
}

function loadImage(file: Blob): Promise<HTMLImageElement> {
	const url = URL.createObjectURL(file);
	const img = new Image();
	img.src = url;
	// the browser turns the photo upright by its EXIF orientation
	return img
		.decode()
		.then(() => img)
		.finally(() => URL.revokeObjectURL(url));
}

/** Barcodes in a photo (taken with the phone's own camera app, which focuses up close). */
export async function readPhoto(file: Blob): Promise<string[]> {
	const zx = await loadZxing();
	if (!zx) return [];
	const img = await loadImage(file);
	const c = document.createElement('canvas');
	// a big photo first; a smaller one smooths out noise and blur
	for (const max of [1600, 1000, 640]) {
		const found = zx(draw(c, img, img.naturalWidth, img.naturalHeight, max), true);
		if (found.length) return found;
	}
	return [];
}
