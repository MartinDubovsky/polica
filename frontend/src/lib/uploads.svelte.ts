/**
 * Uploads of ebook and audiobook files. They run one after another in the
 * background, so the user can move around the app meanwhile. Files go in parts
 * (a proxy may limit one request); after a lost connection the upload goes on
 * where the server has it.
 */
import { ApiError, api, client, putBytes, type Schemas } from './api/client.ts';
import type { Batch } from './files.ts';

export type Upload = {
	key: number;
	libraryId: string;
	workId: string | null;
	label: string;
	size: number;
	sent: number;
	state: 'waiting' | 'sending' | 'failed';
	error: unknown;
};

const PART = 8 * 1024 * 1024;
const RETRIES = 6;

export const uploads = $state<Upload[]>([]);
/** Counts finished uploads: lists of imports reload when it changes. */
export const finished = $state({ count: 0 });

const files = new Map<number, File[]>();
const aborts = new Map<number, AbortController>();
const imports = new Map<number, string>();
let nextKey = 1;
let running = false;

export function addUploads(libraryId: string, batches: Batch[], workId: string | null = null) {
	for (const b of batches) {
		const key = nextKey++;
		files.set(key, b.files);
		uploads.push({
			key,
			libraryId,
			workId,
			label: b.label,
			size: b.files.reduce((n, f) => n + f.size, 0),
			sent: 0,
			state: 'waiting',
			error: null
		});
	}
	void run();
}

export function retryUpload(key: number) {
	const u = uploads.find((x) => x.key === key);
	if (!u) return;
	u.state = 'waiting';
	u.error = null;
	void run();
}

export function cancelUpload(key: number) {
	aborts.get(key)?.abort();
	const u = uploads.find((x) => x.key === key);
	const importId = imports.get(key);
	drop(key);
	if (u && importId) {
		// what has arrived is of no use; if this fails, the server tidies up later
		void client
			.DELETE('/api/v1/libraries/{library_id}/file-imports/{import_id}', {
				params: { path: { library_id: u.libraryId, import_id: importId } }
			})
			.catch(() => {});
	}
}

function drop(key: number) {
	const i = uploads.findIndex((x) => x.key === key);
	if (i >= 0) uploads.splice(i, 1);
	files.delete(key);
	aborts.delete(key);
	imports.delete(key);
}

const active = () => uploads.some((u) => u.state !== 'failed');
const warn = (e: BeforeUnloadEvent) => e.preventDefault();

async function run() {
	if (running) return;
	running = true;
	addEventListener('beforeunload', warn);
	try {
		for (;;) {
			const u = uploads.find((x) => x.state === 'waiting');
			if (!u) break;
			u.state = 'sending';
			try {
				await send(u);
				drop(u.key);
				finished.count++;
			} catch (e) {
				u.state = 'failed';
				u.error = e;
			}
		}
	} finally {
		running = false;
		if (!active()) removeEventListener('beforeunload', warn);
	}
}

const pause = (ms: number) => new Promise((ok) => setTimeout(ok, ms));

async function send(u: Upload) {
	const list = files.get(u.key) ?? [];
	const abort = new AbortController();
	aborts.set(u.key, abort);
	const path = { library_id: u.libraryId };
	let id = imports.get(u.key);
	if (!id) {
		const row: Schemas['FileImportOut'] = await api(
			client.POST('/api/v1/libraries/{library_id}/file-imports', {
				params: { path },
				body: {
					files: list.map((f) => ({ name: f.name, size: f.size })),
					work_id: u.workId
				}
			})
		);
		id = row.id;
		imports.set(u.key, id);
	}
	const base = `/api/v1/libraries/${u.libraryId}/file-imports/${id}`;
	let before = 0;
	for (const [index, file] of list.entries()) {
		let offset = 0;
		let failures = 0;
		while (offset < file.size) {
			if (abort.signal.aborted) throw new ApiError(0, 'cancelled', 'cancelled');
			try {
				const r = await putBytes<Schemas['ReceivedOut']>(
					`${base}/files/${index}?offset=${offset}`,
					file.slice(offset, offset + PART),
					abort.signal
				);
				offset = r.received;
				failures = 0;
			} catch (e) {
				if (abort.signal.aborted || !(e instanceof ApiError)) throw e;
				if (e.code === 'wrong_offset') {
					// a part arrived but its answer did not, or the upload goes on after a failure
					offset = Number(e.details.received ?? 0);
				} else if (e.status === 0 || e.status >= 500) {
					if (e.code === 'library_dir_unavailable' || ++failures > RETRIES) throw e;
					await pause(Math.min(30_000, 1000 * 2 ** failures));
				} else throw e;
			}
			u.sent = before + offset;
		}
		before += file.size;
	}
	await api(
		client.POST('/api/v1/libraries/{library_id}/file-imports/{import_id}/finish', {
			params: { path: { ...path, import_id: id } }
		})
	);
}
