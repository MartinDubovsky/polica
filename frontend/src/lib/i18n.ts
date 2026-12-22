/**
 * Translated labels for values coming from the API and for errors.
 * All texts live in messages/<locale>.json (Paraglide).
 */
import { m } from '#lib/paraglide/messages.js';
import { getLocale } from '#lib/paraglide/runtime.js';
import { ApiError } from './api/client.ts';

export const FORMATS = [
	'print_book',
	'ebook',
	'audiobook',
	'magazine',
	'comic',
	'other_print'
] as const;
export type Format = (typeof FORMATS)[number];

export const formatLabel = (f: string): string =>
	({
		print_book: m.format_print_book(),
		ebook: m.format_ebook(),
		audiobook: m.format_audiobook(),
		magazine: m.format_magazine(),
		comic: m.format_comic(),
		other_print: m.format_other_print()
	})[f] ?? f;

export const ROLES = ['viewer', 'editor', 'manager', 'owner'] as const;
export type Role = (typeof ROLES)[number];

export const roleLabel = (r: string): string =>
	({
		viewer: m.role_viewer(),
		editor: m.role_editor(),
		manager: m.role_manager(),
		owner: m.role_owner()
	})[r] ?? r;

export const roleHelp = (r: string): string =>
	({
		viewer: m.role_viewer_help(),
		editor: m.role_editor_help(),
		manager: m.role_manager_help(),
		owner: m.role_owner_help()
	})[r] ?? '';

const RANK: Record<string, number> = { viewer: 0, editor: 1, manager: 2, owner: 3 };
export const atLeast = (role: string | undefined, needed: Role): boolean =>
	(RANK[role ?? ''] ?? -1) >= RANK[needed]!;

export const OWNERSHIP = [
	'owned',
	'borrowed',
	'library_loan',
	'given_away',
	'sold',
	'lost'
] as const;
export const ownershipLabel = (o: string): string =>
	({
		owned: m.ownership_owned(),
		borrowed: m.ownership_borrowed(),
		library_loan: m.ownership_library_loan(),
		given_away: m.ownership_given_away(),
		sold: m.ownership_sold(),
		lost: m.ownership_lost()
	})[o] ?? o;

export const CONDITIONS = ['new', 'very_good', 'good', 'fair', 'poor'] as const;
export const conditionLabel = (c: string): string =>
	({
		new: m.condition_new(),
		very_good: m.condition_very_good(),
		good: m.condition_good(),
		fair: m.condition_fair(),
		poor: m.condition_poor()
	})[c] ?? c;

export const AUDIENCES = ['children', 'youth', 'adult'] as const;
export const audienceLabel = (a: string): string =>
	({
		children: m.audience_children(),
		youth: m.audience_youth(),
		adult: m.audience_adult()
	})[a] ?? a;

/** The fixed list of genres (same order as in the backend's `genres.py`). */
export const GENRES = [
	'fiction',
	'classics',
	'crime',
	'thriller',
	'fantasy',
	'scifi',
	'horror',
	'romance',
	'historical',
	'adventure',
	'humor',
	'short_stories',
	'poetry',
	'drama',
	'comics',
	'fairy_tales',
	'children',
	'young_adult',
	'biography',
	'true_crime',
	'history',
	'politics',
	'philosophy',
	'religion',
	'psychology',
	'self_help',
	'parenting',
	'health',
	'science',
	'nature',
	'technology',
	'business',
	'law',
	'art',
	'music_film',
	'cooking',
	'home_garden',
	'travel',
	'sport',
	'education',
	'languages',
	'reference',
	'essays'
] as const;
export type Genre = (typeof GENRES)[number];
export const genreLabel = (g: string): string =>
	({
		fiction: m.genre_fiction(),
		classics: m.genre_classics(),
		crime: m.genre_crime(),
		thriller: m.genre_thriller(),
		fantasy: m.genre_fantasy(),
		scifi: m.genre_scifi(),
		horror: m.genre_horror(),
		romance: m.genre_romance(),
		historical: m.genre_historical(),
		adventure: m.genre_adventure(),
		humor: m.genre_humor(),
		short_stories: m.genre_short_stories(),
		poetry: m.genre_poetry(),
		drama: m.genre_drama(),
		comics: m.genre_comics(),
		fairy_tales: m.genre_fairy_tales(),
		children: m.genre_children(),
		young_adult: m.genre_young_adult(),
		biography: m.genre_biography(),
		true_crime: m.genre_true_crime(),
		history: m.genre_history(),
		politics: m.genre_politics(),
		philosophy: m.genre_philosophy(),
		religion: m.genre_religion(),
		psychology: m.genre_psychology(),
		self_help: m.genre_self_help(),
		parenting: m.genre_parenting(),
		health: m.genre_health(),
		science: m.genre_science(),
		nature: m.genre_nature(),
		technology: m.genre_technology(),
		business: m.genre_business(),
		law: m.genre_law(),
		art: m.genre_art(),
		music_film: m.genre_music_film(),
		cooking: m.genre_cooking(),
		home_garden: m.genre_home_garden(),
		travel: m.genre_travel(),
		sport: m.genre_sport(),
		education: m.genre_education(),
		languages: m.genre_languages(),
		reference: m.genre_reference(),
		essays: m.genre_essays()
	})[g] ?? g;

/** Genres for a picker, by name in the current language. */
export const genreOptions = (): { value: string; label: string }[] =>
	GENRES.map((value) => ({ value, label: genreLabel(value) })).sort((a, b) =>
		a.label.localeCompare(b.label)
	);

export const WORK_ROLES = [
	'author',
	'illustrator',
	'editor',
	'translator',
	'foreword',
	'adapter'
] as const;
export const workRoleLabel = (r: string): string =>
	({
		author: m.contrib_author(),
		illustrator: m.contrib_illustrator(),
		editor: m.contrib_editor(),
		translator: m.contrib_translator(),
		foreword: m.contrib_foreword(),
		adapter: m.contrib_adapter(),
		narrator: m.contrib_narrator()
	})[r] ?? r;

export const entityLabel = (t: string): string =>
	({
		work: m.entity_work(),
		edition: m.entity_edition(),
		item: m.entity_item(),
		creator: m.entity_creator(),
		series: m.entity_series(),
		person: m.entity_person(),
		wish: m.entity_wish(),
		room: m.entity_room(),
		bookcase: m.entity_bookcase(),
		shelf: m.entity_shelf(),
		reading: m.entity_reading(),
		loan: m.entity_loan(),
		file: m.entity_file(),
		list: m.entity_list(),
		view: m.entity_view(),
		shelf_photo: m.entity_shelf_photo(),
		note: m.entity_note()
	})[t] ?? t;

export const photoStatusLabel = (s: string): string =>
	({
		none: m.photo_status_none(),
		queued: m.photo_status_queued(),
		done: m.photo_status_done(),
		problem: m.photo_status_problem()
	})[s] ?? s;

export const actionLabel = (a: string): string =>
	({
		create: m.action_create(),
		update: m.action_update(),
		delete: m.action_delete(),
		restore: m.action_restore()
	})[a] ?? a;

export const opLabel = (op: string): string =>
	({
		create: m.op_create(),
		update: m.op_update(),
		delete: m.op_delete(),
		move: m.op_move()
	})[op] ?? op;

export const changeStatusLabel = (s: string): string =>
	({
		pending: m.change_status_pending(),
		approved: m.change_status_approved(),
		modified: m.change_status_modified(),
		rejected: m.change_status_rejected(),
		conflict: m.change_status_conflict(),
		withdrawn: m.change_status_withdrawn(),
		expired: m.change_status_expired()
	})[s] ?? s;

/** Label of a record field as the API names it (falls back to the raw name). */
export const fieldLabel = (f: string): string =>
	({
		title: m.field_title(),
		subtitle: m.field_subtitle(),
		original_title: m.field_original_title(),
		name: m.field_name(),
		description: m.field_description(),
		note: m.field_note(),
		language: m.field_language(),
		genres: m.field_genres(),
		subjects: m.field_subjects(),
		audience: m.field_audience(),
		authors: m.field_authors(),
		contributors: m.field_contributors(),
		first_published_year: m.field_first_published(),
		page_count: m.field_pages(),
		shelf_position: m.field_shelf_position(),
		work_ids: m.entity_work(),
		creator_id: m.entity_creator(),
		rating: m.rating(),
		review: m.reading_review(),
		started_on: m.reading_started(),
		finished_on: m.reading_finished(),
		participants: m.field_participants(),
		direction: m.loan_direction(),
		lent_on: m.field_lent_on(),
		due_on: m.loan_due(),
		returned_on: m.loan_returned_on(),
		priority: m.priority(),
		kind: m.person_kind(),
		series_id: m.field_series(),
		series_position: m.field_series_position(),
		publisher: m.field_publisher(),
		published_year: m.field_published_year(),
		format: m.field_format(),
		binding: m.field_binding(),
		edition_statement: m.field_edition_statement(),
		first_edition: m.field_first_edition(),
		ownership: m.field_ownership(),
		condition: m.field_condition(),
		shelf_id: m.field_shelf(),
		acquired_on: m.field_acquired_on(),
		acquired_from: m.field_acquired_from(),
		price: m.field_price(),
		currency: m.field_currency(),
		signed: m.field_signed(),
		inscription: m.field_inscription(),
		phone: m.field_phone(),
		email: m.field_email(),
		edition_id: m.entity_edition(),
		work_id: m.entity_work(),
		item_id: m.entity_item(),
		person_id: m.entity_person(),
		room_id: m.entity_room(),
		bookcase_id: m.entity_bookcase(),
		spine_box: m.field_spine_box(),
		status: m.field_status(),
		shelf_bounds: m.field_shelf_bounds(),
		text: m.field_text(),
		page: m.field_page(),
		tags: m.field_tags(),
		attachments: m.field_attachments(),
		personal: m.field_personal()
	})[f] ?? f.replaceAll('_', ' ');

/** Count with a correctly pluralised noun, e.g. "3 knihy" / "5 kníh". */
export function plural(
	n: number,
	forms: { one: () => string; few: () => string; many: () => string; other: () => string }
): string {
	const rule = new Intl.PluralRules(getLocale()).select(n);
	const pick =
		rule === 'one'
			? forms.one
			: rule === 'few'
				? forms.few
				: rule === 'many'
					? forms.many
					: forms.other;
	return `${formatNumber(n)} ${pick()}`;
}

export const books = (n: number) =>
	plural(n, {
		one: m.n_books_one,
		few: m.n_books_few,
		many: m.n_books_many,
		other: m.n_books_other
	});
export const copies = (n: number) =>
	plural(n, {
		one: m.n_copies_one,
		few: m.n_copies_few,
		many: m.n_copies_many,
		other: m.n_copies_other
	});

export const formatNumber = (n: number) => new Intl.NumberFormat(getLocale()).format(n);

/** File size in kB, MB or GB (decimal units, as file managers show them). */
export function formatBytes(n: number): string {
	const [value, unit] =
		n >= 1e9 ? [n / 1e9, 'gigabyte'] : n >= 1e6 ? [n / 1e6, 'megabyte'] : [n / 1e3, 'kilobyte'];
	return new Intl.NumberFormat(getLocale(), {
		style: 'unit',
		unit,
		maximumFractionDigits: value < 10 ? 1 : 0
	}).format(value);
}

export const formatDate = (iso: string | null | undefined): string =>
	iso ? new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium' }).format(new Date(iso)) : '';

export const formatDateTime = (iso: string | null | undefined): string =>
	iso
		? new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium', timeStyle: 'short' }).format(
				new Date(iso)
			)
		: '';

/** User-facing message for any error thrown by `api()`. */
export function errorMessage(e: unknown): string {
	if (!(e instanceof ApiError)) return m.error_unexpected();
	switch (e.code) {
		case 'network':
			return m.error_network();
		case 'invalid_credentials':
			return m.error_invalid_credentials();
		case 'setup_code_invalid':
			return m.error_setup_code();
		case 'import_busy':
			return m.error_import_busy();
		case 'rate_limited':
			return m.error_rate_limited();
		case 'password_weak':
		case 'password_too_short':
		case 'password_too_long':
			return m.error_weak_password();
		case 'invalid_email':
			return m.error_invalid_email();
		case 'image_too_large':
			return m.error_image_too_large();
		case 'has_dependants':
			return m.error_has_dependants();
		case 'revert_conflict':
		case 'already_reverted':
			return m.error_revert_conflict();
		case 'owner_cannot_leave':
		case 'owner_role':
		case 'use_transfer':
			return m.error_owner_role();
		case 'invite_email':
			return m.error_invite_email();
		case 'email_taken':
			return m.error_email_taken();
		case 'conflict':
			return m.error_conflict();
		case 'in_use':
			return m.error_in_use();
		case 'invalid_isbn':
			return m.error_invalid_isbn();
		case 'library_dir_unavailable':
			return m.files_unavailable();
		case 'file_too_large':
			return m.file_reason_too_large();
		case 'unsupported_format':
			return m.file_reason_unsupported_format();
		case 'no_space':
			return m.file_reason_no_space();
		case 'file_missing':
			return m.file_reason_file_missing();
		case 'not_waiting':
			return m.error_not_waiting();
		case 'invalid_template':
			return m.error_template({ field: '{title}' });
		case 'obalky_knih_disabled':
			return m.error_obalky_disabled();
		case 'set_on_server':
			return m.error_set_on_server();
		case 'invite_invalid':
			return m.error_invite_invalid();
		case 'dependency':
			return m.error_dependency();
		case 'apply_failed':
			return m.error_apply_failed();
		case 'decided':
			return m.error_decided();
		case 'backup_busy':
			return m.error_backup_busy();
		case 'backup_failed':
			return m.error_backup_failed();
		case 'mail_failed':
			return m.error_mail_failed({ detail: e.message });
		case 'import_invalid':
			return m.error_import_invalid();
		case 'import_version':
			return m.error_import_version();
		case 'import_too_large':
		case 'body_too_large':
		case 'http_413':
			return m.error_too_large();
		case 'csv_invalid':
			return m.error_csv_invalid();
		case 'csv_no_title':
			return m.error_csv_no_title();
		case 'csrf':
		case 'bad_origin':
			return m.error_session_expired();
	}
	if (e.status === 401) return m.error_session_expired();
	if (e.status === 403) return m.error_forbidden();
	if (e.status === 404) return m.error_not_found();
	if (e.status === 409) return m.error_conflict();
	if (e.status === 422) return m.error_invalid_input();
	if (e.status === 429) return m.error_rate_limited();
	if (e.status >= 500) return m.error_server();
	return m.error_unexpected();
}
