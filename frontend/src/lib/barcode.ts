/**
 * Reads ISBN barcodes (EAN-13) from camera frames. Uses the browser's own
 * BarcodeDetector where it has one (Chrome and Edge on Android, ChromeOS, macOS);
 * elsewhere, notably Safari on iPhone and iPad, ZXing compiled to WebAssembly,
 * served by this server (loaded only when needed).
 */
import wasmUrl from 'zxing-wasm/reader/zxing_reader.wasm?url';

export type Decoder = (video: HTMLVideoElement) => Promise<string[]>;

type Native = { detect: (src: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
type NativeCtor = {
	new (opts: { formats: string[] }): Native;
	getSupportedFormats?: () => Promise<string[]>;
};

async function native(): Promise<Decoder | null> {
	const Ctor = (globalThis as unknown as { BarcodeDetector?: NativeCtor }).BarcodeDetector;
	if (!Ctor) return null;
	try {
		const formats = (await Ctor.getSupportedFormats?.()) ?? ['ean_13'];
		if (!formats.includes('ean_13')) return null;
		const detector = new Ctor({ formats: ['ean_13'] });
		return async (video) => (await detector.detect(video)).map((c) => c.rawValue);
	} catch {
		return null;
	}
}

async function zxing(): Promise<Decoder> {
	const { prepareZXingModule, readBarcodes } = await import('zxing-wasm/reader');
	await prepareZXingModule({
		overrides: {
			locateFile: (path: string, prefix: string) =>
				path.endsWith('.wasm') ? wasmUrl : prefix + path
		},
		fireImmediately: true
	});
	const canvas = document.createElement('canvas');
	const ctx = canvas.getContext('2d', { willReadFrequently: true })!;
	return async (video) => {
		const vw = video.videoWidth;
		const vh = video.videoHeight;
		if (!vw || !vh) return [];
		// the middle band of the picture, where the guide frame is; at most 1280 px wide
		const sw = vw * 0.9;
		const sh = vh * 0.5;
		const scale = Math.min(1, 1280 / sw);
		canvas.width = Math.round(sw * scale);
		canvas.height = Math.round(sh * scale);
		ctx.drawImage(video, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, canvas.width, canvas.height);
		const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
		const found = await readBarcodes(image, {
			formats: ['EAN13'],
			tryHarder: true,
			maxNumberOfSymbols: 1
		});
		return found.filter((r) => r.isValid).map((r) => r.text);
	};
}

let decoder: Promise<Decoder | null> | null = null;

/** The decoder for this browser (null if none can run here). */
export function getDecoder(): Promise<Decoder | null> {
	decoder ??= native().then((d) => d ?? zxing().catch(() => null));
	return decoder;
}
