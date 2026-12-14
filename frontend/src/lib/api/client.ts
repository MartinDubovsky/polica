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
