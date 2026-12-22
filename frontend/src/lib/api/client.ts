/**
 * Typed API client generated from the backend's OpenAPI schema.
 *
 * - Cookies carry the session; unsafe requests add the CSRF token of the session.
 * - Errors are thrown as `ApiError` with the backend's error code, so callers
 *   can `try { await api(...) } catch (e) { … }` and show a translated message.
 */
import createClient, { type Middleware } from 'openapi-fetch';
import type { components, paths } from './schema';

export type Schemas = components['schemas'];

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
	csrfToken = token;
}

export class ApiError extends Error {
	constructor(
		readonly status: number,
		readonly code: string,
		message: string,
		readonly details: Record<string, unknown> = {}
	) {
		super(message);
	}

	/** Field name for validation errors, if the backend reported one. */
	get field(): string | undefined {
		const f = this.details.field;
		return typeof f === 'string' ? f : undefined;
	}
}

const csrf: Middleware = {
	onRequest({ request }) {
		if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method) && csrfToken) {
			request.headers.set('X-CSRF-Token', csrfToken);
		}
		return request;
	}
};

export const client = createClient<paths>({ baseUrl: '', credentials: 'same-origin' });
client.use(csrf);

type Result<T> = { data?: T; error?: unknown; response: Response };

/** Unwrap an openapi-fetch result: return the data or throw an ApiError. */
export async function api<T>(call: Promise<Result<T>>): Promise<T> {
	let result: Result<T>;
	try {
		result = await call;
	} catch {
		throw new ApiError(0, 'network', 'network error');
	}
	const { data, error, response } = result;
	if (response.ok) return data as T;
	const body = (error ?? {}) as { error?: { code?: string; message?: string; details?: object } };
	throw new ApiError(
		response.status,
		body.error?.code ?? `http_${response.status}`,
		body.error?.message ?? response.statusText,
		(body.error?.details ?? {}) as Record<string, unknown>
	);
}

export function mediaUrl(
	libraryId: string,
	mediaId: string,
	size: '200' | '400' | '1600' | 'full' = '400'
) {
	return `/api/v1/libraries/${libraryId}/media/${mediaId}?size=${size}`;
}

export type Progress = { done: number; total: number };

/**
 * POST a form (or a JSON body) to an endpoint that streams its progress
 * (server-sent events): `onprogress` hears how far it is, the promise gives the
 * final result. Long imports use it, so no proxy gives up waiting and the user
 * sees the progress.
 */
export async function streamed<T>(
	url: string,
	body: FormData | object,
	onprogress: (p: Progress) => void
): Promise<T> {
	const form = body instanceof FormData;
	let response: Response;
	try {
		response = await fetch(url, {
			method: 'POST',
			body: form ? body : JSON.stringify(body),
			credentials: 'same-origin',
			headers: {
				accept: 'text/event-stream',
				...(form ? {} : { 'content-type': 'application/json' }),
				...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {})
			}
		});
	} catch {
		throw new ApiError(0, 'network', 'network error');
	}
	if (!response.ok || !response.body) {
		const error = await response.json().catch(() => ({}));
		return api(Promise.resolve({ error, response }));
	}
	const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
	let buffer = '';
	for (;;) {
		const { value, done } = await reader.read().catch(() => {
			throw new ApiError(0, 'network', 'network error');
		});
		if (done) break;
		buffer += value;
		let end: number;
		while ((end = buffer.indexOf('\n\n')) >= 0) {
			const block = buffer.slice(0, end);
			buffer = buffer.slice(end + 2);
			const lines = block.split('\n');
			const event = lines.find((l) => l.startsWith('event: '))?.slice(7);
			const data = lines.find((l) => l.startsWith('data: '))?.slice(6);
			if (!event || data === undefined) continue; // a keep-alive comment
			const payload = JSON.parse(data);
			if (event === 'progress') onprogress(payload as Progress);
			else if (event === 'result') return payload as T;
			else if (event === 'error') {
				const fake = new Response(null, { status: 422 });
				return api(Promise.resolve({ error: payload, response: fake }));
			}
		}
	}
	throw new ApiError(0, 'network', 'network error');
}

/** Send raw bytes (a part of a file being uploaded). */
export async function putBytes<T>(url: string, body: Blob, signal?: AbortSignal): Promise<T> {
	let response: Response;
	try {
		response = await fetch(url, {
			method: 'PUT',
			body,
			signal,
			credentials: 'same-origin',
			headers: {
				'content-type': 'application/octet-stream',
				...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {})
			}
		});
	} catch {
		throw new ApiError(0, 'network', 'network error');
	}
	const body_ = await response.json().catch(() => ({}));
	return api<T>(
		Promise.resolve(response.ok ? { data: body_, response } : { error: body_, response })
	);
}
