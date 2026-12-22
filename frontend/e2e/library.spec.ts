import { expect, test } from '@playwright/test';
import { csrf, signIn } from './helpers.ts';

test('add a book by hand, trash it and restore it', async ({ page }, info) => {
	const title = `Záhrada pod oknom ${info.project.name}`;
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	await page.goto(`/l/${lib}/add`);
	await page.getByRole('tab', { name: 'Ručne' }).click();
	await page.fill('#title', title);
	await page.fill('#authors', 'Anna Ukážková');
	await page.getByRole('button', { name: 'Pridať do knižnice' }).click();
	await page.waitForURL(/\/works\//);
	await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
	await expect(page.getByText('Anna Ukážková')).toBeVisible();

	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Presunúť do koša' }).click();
	await page.getByRole('dialog').getByRole('button', { name: 'Presunúť do koša' }).click();
	await page.waitForURL(new RegExp(`/l/${lib}$`));

	await page.goto(`/l/${lib}/trash`);
	await expect(page.getByText(title)).toBeVisible();
	await page.getByRole('button', { name: 'Obnoviť' }).first().click();
	await expect(page.getByText('Kôš je prázdny')).toBeVisible();

	await page.goto(`/l/${lib}?q=${encodeURIComponent('zahrada pod')}`);
	await expect(page.getByText(title).first()).toBeVisible();
});

test('map: room, bookcase with shelves and a shelf photo', async ({ page }, info) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	const room = `Pracovňa ${info.project.name}`;
	await page.goto(`/l/${lib}/map`);
	await page.getByRole('button', { name: 'Pridať miestnosť' }).first().click();
	await page.fill('#loc-name', room);
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	const section = page.locator('section', { has: page.getByRole('heading', { name: room }) });
	await section.getByRole('button', { name: 'Pridať regál' }).click();
	await page.fill('#loc-shelves', '2');
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	await expect(section.getByText('Polica 2')).toBeVisible();

	// the bookcase page: upload a photo, straighten it and mark the shelves
	await section.getByRole('link', { name: 'Regál 1' }).click();
	await expect(page.getByRole('heading', { level: 1, name: 'Regál 1' })).toBeVisible();
	await page.getByRole('button', { name: 'Pridať fotku' }).first().click();
	// a drawn "photo" of a bookcase, put into the file input
	await page.locator('#photo-file').evaluate((input: HTMLInputElement) => {
		const c = document.createElement('canvas');
		c.width = 640;
		c.height = 480;
		const g = c.getContext('2d')!;
		g.fillStyle = '#d9cbb0';
		g.fillRect(0, 0, 640, 480);
		g.fillStyle = '#6b4a2b';
		g.fillRect(120, 60, 400, 360);
		const bytes = Uint8Array.from(atob(c.toDataURL('image/jpeg').split(',')[1]!), (ch) =>
			ch.charCodeAt(0)
		);
		const files = new DataTransfer();
		files.items.add(new File([bytes], 'regal.jpg', { type: 'image/jpeg' }));
		input.files = files.files;
	});
	await page.getByRole('dialog').getByRole('button', { name: 'Nahrať' }).click();
	const corner = page.getByRole('button', { name: 'Ľavý horný roh' });
	await corner.focus();
	await page.keyboard.press('Shift+ArrowRight');
	await page.getByRole('dialog').getByRole('button', { name: 'Vyrovnať' }).click();
	await expect(page.getByText('Čaká na Clauda')).toBeVisible();
	await expect(page.getByText(/Fotky čakajúce na Clauda: 1/)).toBeVisible();

	await page.getByRole('button', { name: 'Označiť police' }).click();
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	// wait for the save: the next change must carry the photo's new version
	await expect(page.getByRole('dialog')).toHaveCount(0);
	await expect(page.getByText('Polica 1').first()).toBeVisible();
	await page.getByRole('button', { name: 'Označiť ako spracovanú' }).click();
	await expect(page.getByText('Spracovaná', { exact: true })).toBeVisible();
});

test('lists, saved views and quick search', async ({ page }, info) => {
	const title = `Veterný mlyn ${info.project.name}`;
	const list = `Na víkend ${info.project.name}`;
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	await page.goto(`/l/${lib}/add`);
	await page.getByRole('tab', { name: 'Ručne' }).click();
	await page.fill('#title', title);
	await page.fill('#authors', 'Oto Príkladný');
	await page.getByRole('button', { name: 'Pridať do knižnice' }).click();
	await page.waitForURL(/\/works\//);

	// a new list straight from the book
	await page.getByRole('button', { name: 'Do zoznamu' }).click();
	await page.getByRole('menuitem', { name: /Nový zoznam/ }).click();
	await page.getByRole('dialog').getByLabel('Názov').fill(list);
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	await expect(page.getByRole('link', { name: list })).toBeVisible();

	// the list page shows it; opening it filters the library
	await page.goto(`/l/${lib}/lists`);
	await page.getByRole('link', { name: list }).click();
	await expect(page.getByRole('heading', { level: 1, name: list })).toBeVisible();
	await expect(page.getByText(title).first()).toBeVisible();

	// save the current filter as a view and use it again
	const view = `Víkend ${info.project.name}`;
	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Uložiť pohľad' }).click();
	await page.getByRole('dialog').getByLabel('Názov').fill(view);
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	await page.goto(`/l/${lib}`);
	await page.getByRole('button', { name: view, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1, name: list })).toBeVisible();

	// quick search suggests the book
	await page.getByRole('combobox', { name: /Hľadať/ }).fill('veterny mlyn');
	await page.getByRole('option', { name: new RegExp(title) }).click();
	await page.waitForURL(/\/works\//);
	await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
});

test('reading a book, rating it and lending a copy', async ({ page }, info) => {
	const title = `Lodička z papiera ${info.project.name}`;
	const friend = `Suseda Vzorová ${info.project.name}`;
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	await page.goto(`/l/${lib}/add`);
	await page.getByRole('tab', { name: 'Ručne' }).click();
	await page.fill('#title', title);
	await page.getByRole('button', { name: 'Pridať do knižnice' }).click();
	await page.waitForURL(/\/works\//);

	// start, finish and rate a reading (the readings have a tab of their own)
	await page.getByRole('tab', { name: /Čítania/ }).click();
	await expect(page).toHaveURL(/tab=readings/);
	await page.getByRole('button', { name: 'Začať čítať' }).click();
	await expect(page.getByText('Čítanie začalo')).toBeVisible();
	await page.getByRole('button', { name: 'Dočítané', exact: true }).click();
	const dialog = page.getByRole('dialog');
	await dialog.getByRole('button', { name: 'Hodnotenie 4 z 5' }).click();
	await dialog.getByRole('button', { name: 'Uložiť' }).click();
	await expect(page.getByRole('img', { name: 'Hodnotenie 4 z 5' })).toBeVisible();

	// lend the copy to a new contact
	await page.getByRole('tab', { name: /^Vydania/ }).click();
	await page.getByRole('button', { name: 'Požičať' }).click();
	await dialog.getByRole('combobox', { name: 'Komu' }).selectOption({ label: 'Nový kontakt' });
	await dialog.getByLabel('Meno').fill(friend);
	await dialog.getByRole('button', { name: 'Uložiť' }).click();
	// in the list of copies, and at the top of the page
	await expect(page.getByText(`Požičané: ${friend}`)).toHaveCount(2);

	// the loans page lists it until it comes back
	await page.goto(`/l/${lib}/loans`);
	const row = page.locator('li', { hasText: title });
	await expect(row).toBeVisible();
	await row.getByRole('button', { name: 'Vrátené' }).click();
	await expect(row).toHaveCount(0);

	// the finished book shows up in the reading calendar and in the "read" filter
	await page.goto(`/l/${lib}/reading`);
	await expect(page.getByRole('link', { name: new RegExp(title) }).first()).toBeVisible();
	await page.goto(`/l/${lib}?rs=finished`);
	await expect(page.getByText(title).first()).toBeVisible();

	// statistics: the library counts and the reader with the finished book
	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Štatistiky' }).click();
	await expect(page.getByRole('heading', { name: 'Podľa formátu' })).toBeVisible();
	await page.getByRole('tab', { name: 'Čítanie' }).click();
	const readers = page.locator('section', { hasText: 'Čitatelia' });
	await expect(readers.getByText('Eva Vzorová')).toBeVisible();

	// export the filtered view as CSV and open it for printing
	await page.goto(`/l/${lib}?rs=finished`);
	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Exportovať' }).click();
	const exportDialog = page.getByRole('dialog');
	const [download] = await Promise.all([
		page.waitForEvent('download'),
		exportDialog.getByRole('link', { name: 'Stiahnuť' }).click()
	]);
	const csv = await page.request.get(download.url());
	expect(await csv.text()).toContain(title);

	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Exportovať' }).click();
	await exportDialog.getByText('Tlač alebo PDF').click();
	const [print] = await Promise.all([
		page.waitForEvent('popup'),
		exportDialog.getByRole('link', { name: 'Otvoriť na tlač' }).click()
	]);
	await expect(print.getByRole('cell', { name: title })).toBeVisible();
	await expect(print.getByRole('button', { name: /Tlačiť/ })).toBeVisible();
});

test('quotes and notes: add on the book page, find them on the notes page', async ({
	page
}, info) => {
	const title = `Zimná rozprávka ${info.project.name}`;
	const tag = `zima${info.project.name}`;
	const quote = `Sneh nad mestom ${info.project.name} padal potichu, akoby sa bál zobudiť ulice.`;
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	await page.goto(`/l/${lib}/add`);
	await page.getByRole('tab', { name: 'Ručne' }).click();
	await page.fill('#title', title);
	await page.getByRole('button', { name: 'Pridať do knižnice' }).click();
	await page.waitForURL(/\/works\//);

	// a quote with a page and tags
	await page.getByRole('tab', { name: /Poznámky/ }).click();
	await page.getByRole('button', { name: 'Pridať poznámku' }).click();
	const dialog = page.getByRole('dialog');
	await dialog.getByLabel('Text').fill(quote);
	await dialog.getByLabel('Strana').fill('12');
	await dialog.getByLabel('Štítky').fill(`${tag}, ticho`);
	await dialog.getByRole('button', { name: 'Uložiť' }).click();
	await expect(page.getByText(quote)).toBeVisible();
	await expect(page.getByText(`#${tag}`)).toBeVisible();

	// the notes page finds it without diacritics and filters by tag
	await page.goto(`/l/${lib}/notes`);
	await page
		.getByRole('searchbox', { name: 'Hľadať v poznámkach' })
		.fill(`zobudit ulice ${info.project.name}`);
	await expect(page.getByText(quote)).toBeVisible();
	await expect(page.getByRole('link', { name: title })).toBeVisible();
	await page.getByRole('searchbox', { name: 'Hľadať v poznámkach' }).fill('nic take tu nie je');
	await expect(page.getByText('Nič sa nenašlo')).toBeVisible();
	await page.goto(`/l/${lib}/notes?tag=${encodeURIComponent(tag)}`);
	await expect(page.getByText(quote)).toBeVisible();
});

test('Claude connects, proposes a book and a manager approves it', async ({
	page,
	request
}, info) => {
	const title = `Tichý potok ${info.project.name}`;
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	const redirect = 'https://claude.ai/api/mcp/auth_callback';
	const base = new URL(page.url()).origin;

	// Claude registers itself and asks for access (OAuth with PKCE)
	const client = await (
		await request.post('/register', {
			data: {
				redirect_uris: [redirect],
				client_name: 'Claude',
				token_endpoint_auth_method: 'client_secret_post',
				grant_types: ['authorization_code', 'refresh_token'],
				response_types: ['code']
			}
		})
	).json();
	const b64 = (bytes: Uint8Array) =>
		btoa(String.fromCharCode(...bytes))
			.replaceAll('+', '-')
			.replaceAll('/', '_')
			.replace(/=+$/, '');
	const verifier = b64(crypto.getRandomValues(new Uint8Array(32)));
	const challenge = b64(
		new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier)))
	);
	let code = '';
	await page.route('https://claude.ai/**', (route) => {
		code = new URL(route.request().url()).searchParams.get('code') ?? '';
		return route.fulfill({ body: 'ok' });
	});
	const query = new URLSearchParams({
		response_type: 'code',
		client_id: client.client_id,
		redirect_uri: redirect,
		code_challenge: challenge,
		code_challenge_method: 'S256',
		state: 'e2e',
		resource: `${base}/mcp`
	});
	await page.goto(`/authorize?${query}`);
	await expect(page.getByRole('heading', { name: 'Pripojiť Clauda' })).toBeVisible();
	await page.getByRole('button', { name: 'Povoliť', exact: true }).click();
	await expect.poll(() => code).not.toBe('');

	const tokens = await (
		await request.post('/token', {
			form: {
				grant_type: 'authorization_code',
				code,
				redirect_uri: redirect,
				client_id: client.client_id,
				client_secret: client.client_secret,
				code_verifier: verifier,
				resource: `${base}/mcp`
			}
		})
	).json();
	const propose = async (title: string, changes: unknown[]): Promise<string> => {
		const r = await request.post('/mcp', {
			headers: {
				authorization: `Bearer ${tokens.access_token}`,
				accept: 'application/json, text/event-stream',
				'mcp-protocol-version': '2025-11-25'
			},
			data: {
				jsonrpc: '2.0',
				id: 1,
				method: 'tools/call',
				params: { name: 'propose_changes', arguments: { title, changes } }
			}
		});
		return (await r.json()).result.structuredContent.change_set_id;
	};
	const setId = await propose(`Nová kniha ${info.project.name}`, [
		{ op: 'create', entity: 'creator', ref: 'a', data: { name: 'Oto Vzorový' } },
		{
			op: 'create',
			entity: 'work',
			data: { title, contributors: [{ creator_id: '$ref:a' }] },
			reason: 'Chrbát knihy na fotke',
			confidence: 0.9
		}
	]);

	// nothing changed yet; the bell leads the manager to the set, who approves it
	await page.goto(`/l/${lib}/proposals`);
	await page.getByRole('button', { name: /^Upozornenia/ }).click();
	await page.getByRole('menuitem', { name: new RegExp(`Nová kniha ${info.project.name}`) }).click();
	await page.waitForURL(new RegExp(`/proposals/${setId}`));
	await expect(page.getByText('Chrbát knihy na fotke')).toBeVisible();
	await page.getByLabel('Vybrať všetko').check();
	await page.getByRole('button', { name: 'Schváliť', exact: true }).click();
	await expect(page.getByText('Schválené', { exact: true })).toHaveCount(2);

	await page.goto(`/l/${lib}?q=${encodeURIComponent(title)}`);
	await expect(page.getByText(title).first()).toBeVisible();

	// proposals are filtered by how sure Claude is, and decided with the keyboard
	const series = `Série ${info.project.name}`;
	await propose(series, [
		{
			op: 'create',
			entity: 'series',
			data: { name: `Rad jedna ${info.project.name}` },
			confidence: 0.95
		},
		{
			op: 'create',
			entity: 'series',
			data: { name: `Rad dva ${info.project.name}` },
			confidence: 0.5
		}
	]);
	await page.goto(`/l/${lib}/proposals`);
	await page.getByLabel('Istota').selectOption('high');
	await expect(page.getByText('Filtrom nezodpovedá žiadna sada návrhov')).toBeVisible();
	await page.getByLabel('Istota').selectOption('low');
	await page.getByRole('link', { name: new RegExp(series) }).click();
	await expect(page.getByText(`Rad dva ${info.project.name}`).first()).toBeVisible();
	await page.keyboard.press('j');
	await page.keyboard.press('a');
	await expect(page.getByText('Schválené', { exact: true })).toHaveCount(1);
	await page.keyboard.press('r');
	await expect(page.getByText('Zamietnuté', { exact: true })).toHaveCount(1);

	// the connection is listed in the account settings and can be revoked
	await page.goto('/settings');
	await page.getByRole('button', { name: 'Odpojiť' }).first().click();
	await page.getByRole('dialog').getByRole('button', { name: 'Odpojiť' }).click();
	await expect(page.getByText('Odpojené')).toBeVisible();
});

test('the instance administrator backs up and verifies a backup', async ({ page }) => {
	await signIn(page);
	await page.getByRole('button', { name: 'Účet' }).click();
	await page.getByRole('menuitem', { name: 'Správa servera' }).click();
	await page.waitForURL(/\/admin$/);
	await expect(page.getByText('Ako obnoviť zo zálohy')).toBeVisible();
	const before = await page.getByRole('button', { name: /^Overiť/ }).count();
	await page.getByRole('button', { name: 'Zálohovať teraz' }).click();
	await expect(page.getByText('Záloha je hotová a overená.')).toBeVisible();
	await expect(page.getByRole('button', { name: /^Overiť/ })).toHaveCount(before + 1);
	await page
		.getByRole('button', { name: /^Overiť/ })
		.first()
		.click();
	await expect(page.getByText('Záloha je v poriadku: dá sa obnoviť.')).toBeVisible();
	const [download] = await Promise.all([
		page.waitForEvent('download'),
		page
			.getByRole('link', { name: /^Stiahnuť polica-/ })
			.first()
			.click()
	]);
	expect(download.suggestedFilename()).toMatch(/^polica-\d{8}T\d{6}Z-manual\.zip$/);
});

test('import books from CSV, export the library and import it as a new one', async ({
	page
}, info) => {
	// both projects import the same file: the second time it is a duplicate
	const title = 'Kniha z tabuľky';
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	await page.goto(`/l/${lib}/add`);
	await page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' }).click();
	await page.getByRole('menuitem', { name: 'Import z CSV' }).click();
	await page.setInputFiles('#csv-file', 'e2e/fixtures/books.csv');
	await expect(page.getByText('Riadkov s knihami: 2')).toBeVisible();
	await expect(page.getByRole('combobox', { name: 'Pole knihy: Názov' })).toHaveValue('title');
	await page.getByText('Pridať aj tak').click();
	await page.getByRole('button', { name: 'Skontrolovať' }).click();
	await expect(page.getByText('Pridá sa kníh: 1')).toBeVisible();
	await expect(page.getByText('chýba názov')).toBeVisible();
	await page.getByRole('button', { name: 'Pridať knihy (1)' }).click();
	await expect(page.getByText('Pridané knihy: 1')).toBeVisible();
	await page.getByRole('link', { name: 'Zobraziť knihy' }).click();
	await page.goto(`/l/${lib}?q=${encodeURIComponent(title)}`);
	await expect(page.getByText(title).first()).toBeVisible();

	await page.goto(`/l/${lib}/settings`);
	const [download] = await Promise.all([
		page.waitForEvent('download'),
		page.getByRole('link', { name: 'Exportovať celú knižnicu' }).click()
	]);
	expect(download.suggestedFilename()).toMatch(/^polica-export-\d{4}-\d{2}-\d{2}\.zip$/);
	const archive = await page.request.get(download.url());

	await page.goto('/libraries/new');
	await page.fill('#name', `Záložná kópia ${info.project.name}`);
	await page.setInputFiles('#import-file', {
		name: 'export.zip',
		mimeType: 'application/zip',
		buffer: await archive.body()
	});
	await page.getByRole('button', { name: 'Importovať' }).click();
	await page.waitForURL((url) => url.pathname.startsWith('/l/') && !url.pathname.includes(lib!));
	const copy = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	await page.goto(`/l/${copy}?q=${encodeURIComponent(title)}`);
	await expect(page.getByText(title).first()).toBeVisible();
});

test('select books, choose table columns and paste a cover', async ({ page }, info) => {
	test.skip(info.project.name !== 'desktop', 'mouse, keyboard and clipboard');
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];

	// a cover pasted from the clipboard (Ctrl+V) while adding a book by hand
	const titles = ['Kvapka rosy výberová', 'Kvapka dažďa výberová'];
	for (const [i, title] of titles.entries()) {
		await page.goto(`/l/${lib}/add`);
		await page.getByRole('tab', { name: 'Ručne' }).click();
		await page.fill('#title', title);
		if (i === 0) {
			await page.evaluate(async () => {
				const canvas = document.createElement('canvas');
				canvas.width = 200;
				canvas.height = 300;
				const ctx = canvas.getContext('2d')!;
				ctx.fillStyle = '#3c6189';
				ctx.fillRect(0, 0, 200, 300);
				const blob = await new Promise<Blob>((ok) => canvas.toBlob((b) => ok(b!), 'image/png'));
				const data = new DataTransfer();
				data.items.add(new File([blob], 'cover.png', { type: 'image/png' }));
				window.dispatchEvent(
					new ClipboardEvent('paste', { clipboardData: data, cancelable: true })
				);
			});
			await page.getByRole('dialog').getByRole('button', { name: 'Použiť obálku' }).click();
			await expect(page.getByRole('radio', { name: 'Tvoja fotka' })).toBeVisible();
		}
		await page.getByRole('button', { name: 'Pridať do knižnice' }).click();
		await page.waitForURL(/\/works\//);
		if (i === 0) await expect(page.locator('img[src*="/media/"]').first()).toBeVisible();
	}

	// Ctrl+click selects instead of opening, Ctrl+A selects everything found
	await page.goto(`/l/${lib}?q=vyberova`);
	await page
		.getByRole('link', { name: titles[0], exact: true })
		.click({ modifiers: ['ControlOrMeta'] });
	const bar = page.getByRole('toolbar', { name: 'Hromadné úpravy' });
	await expect(bar.getByText('Vybrané: 1')).toBeVisible();
	expect(page.url()).toContain('?q=vyberova');
	await page.keyboard.press('ControlOrMeta+a');
	await expect(bar.getByText('Vybrané: 2')).toBeVisible();
	await bar.getByRole('button', { name: 'Zrušiť výber' }).click();
	await expect(bar).toBeHidden();

	// more columns in the table
	await page.goto(`/l/${lib}?q=vyberova&view=table`);
	await page.getByRole('button', { name: 'Stĺpce' }).click();
	await page.getByRole('menuitemcheckbox', { name: 'Pridané' }).click();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('button', { name: /Pridané/ })).toBeVisible();
	await expect(page.getByText(/\d{1,2}\. \d{1,2}\. \d{4}/).first()).toBeVisible();
});

/** EAN-13 bars ('1' = black module) of a 13-digit code. */
function ean13(code: string): string {
	const L = ['0001101', '0011001', '0010011', '0111101', '0100011'];
	L.push('0110001', '0101111', '0111011', '0110111', '0001011');
	const G = L.map((p) =>
		[...p]
			.reverse()
			.join('')
			.replace(/./g, (b) => (b === '1' ? '0' : '1'))
	);
	const R = L.map((p) => p.replace(/./g, (b) => (b === '1' ? '0' : '1')));
	const parity = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG'];
	parity.push('LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL');
	const d = [...code].map(Number);
	let bits = '101';
	d.slice(1, 7).forEach((c, i) => (bits += (parity[d[0]!]![i] === 'L' ? L : G)[c]));
	bits += '01010';
	d.slice(7).forEach((c) => (bits += R[c]));
	return bits + '101';
}

test('a book without a cover: a click on the empty cover adds one', async ({ page }, info) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	const res = await page.request.post(`/api/v1/libraries/${lib}/books`, {
		headers: { 'X-CSRF-Token': await csrf(page) },
		data: {
			work: { title: `Bez obálky ${info.project.name}` },
			edition: { format: 'print_book' }
		}
	});
	const { work_id } = (await res.json()) as { work_id: string };
	await page.goto(`/l/${lib}/works/${work_id}`);
	const image = await page.screenshot({ clip: { x: 0, y: 0, width: 200, height: 300 } });
	const add = page.getByRole('button', { name: 'Pridať obálku' });

	let choosing = page.waitForEvent('filechooser');
	await add.click();
	if (info.project.name === 'mobile') {
		await expect(page.getByRole('menuitem')).toHaveText([
			'Odfotiť',
			'Vybrať z galérie',
			'Vybrať zo súborov'
		]);
		await page.getByRole('menuitem', { name: 'Vybrať zo súborov' }).click();
	}
	// something else than an image is refused
	await (
		await choosing
	).setFiles({ name: 'a.txt', mimeType: 'text/plain', buffer: Buffer.from('text') });
	await expect(page.getByText('Toto nie je obrázok.')).toBeVisible();

	choosing = page.waitForEvent('filechooser');
	await add.click();
	if (info.project.name === 'mobile')
		await page.getByRole('menuitem', { name: 'Vybrať z galérie' }).click();
	await (await choosing).setFiles({ name: 'cover.png', mimeType: 'image/png', buffer: image });
	await page.getByRole('dialog').getByRole('button', { name: 'Použiť obálku' }).click();
	await expect(page.locator('main img[src*="/media/"]').first()).toBeVisible();
	await expect(add).toHaveCount(0);
});

test('scan books one after another: the camera gives way to the book just read', async ({
	page
}) => {
	const [first, second] = ['9780306406157', '9781861972712'] as const;
	// the camera films a barcode drawn on a canvas; Polica's own reader (no BarcodeDetector)
	await page.addInitScript((bits: string) => {
		delete (window as { BarcodeDetector?: unknown }).BarcodeDetector;
		const w = window as unknown as { tones: number; bars: string; cameras: number };
		w.tones = 0;
		w.cameras = 0;
		w.bars = bits;
		const start = OscillatorNode.prototype.start;
		OscillatorNode.prototype.start = function (...a: [number?]) {
			w.tones++;
			return start.apply(this, a);
		};
		navigator.mediaDevices.getUserMedia = async () => {
			w.cameras++;
			const c = document.createElement('canvas');
			c.width = 640;
			c.height = 480;
			const ctx = c.getContext('2d')!;
			const draw = () => {
				ctx.fillStyle = '#fff';
				ctx.fillRect(0, 0, 640, 480);
				ctx.fillStyle = '#000';
				[...w.bars].forEach((b, i) => b === '1' && ctx.fillRect(40 + i * 5 + 37, 160, 5, 160));
			};
			draw();
			setInterval(draw, 100);
			return c.captureStream(10);
		};
	}, ean13(first));
	const cover = await page.screenshot({ clip: { x: 0, y: 0, width: 200, height: 300 } });
	await page.route('**/metadata/cover?url=*', (route) =>
		// the first address has no picture: the next one is used
		route.request().url().includes('missing')
			? route.fulfill({ status: 404 })
			: route.fulfill({ contentType: 'image/png', body: cover })
	);
	await page.route('**/metadata/isbn/*', (route) => {
		const isbn = route.request().url().slice(-13);
		return route.fulfill({
			json: {
				source: 'google_books',
				isbn13: isbn,
				title: isbn === first ? 'Naskenovaná prvá' : 'Naskenovaná druhá',
				authors: ['Eva Vymyslená'],
				publisher: 'Slnečnica',
				published_year: 2019,
				genres: ['fiction'],
				subjects: [],
				cover_urls: ['https://covers.invalid/missing', 'https://covers.invalid/good'],
				external_ids: {},
				links: []
			}
		});
	});
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	await page.goto(`/l/${lib}/add`);
	await page.getByRole('tab', { name: 'Skenovať' }).click();

	const camera = page.locator('video');
	const add = page.getByRole('button', { name: 'Pridať a skenovať ďalšiu' });
	const show = (bars: string) =>
		page.evaluate((b) => ((window as unknown as { bars: string }).bars = b), bars);

	// the book takes the place of the camera, with its cover and both buttons in view
	await expect(page.getByText(`Načítané: ${first}`)).toBeVisible({ timeout: 15_000 });
	await expect(page.getByRole('heading', { name: 'Naskenovaná prvá' })).toBeVisible();
	await expect(page.locator('[inert] video')).toHaveCount(1);
	await expect(page.getByRole('img', { name: 'Obálka' })).toHaveAttribute('src', /good/);
	await expect(add).toBeInViewport();
	await expect(page.getByRole('button', { name: 'Zrušiť' })).toBeInViewport();
	await expect
		.poll(() => page.evaluate(() => (window as unknown as { tones: number }).tones))
		.toBe(2);

	// added: the camera is back at once and does not read the same book again
	await add.click();
	await expect(page.locator('[inert] video')).toHaveCount(0);
	await expect(camera).toBeInViewport();
	await expect(page.getByRole('link', { name: 'Otvoriť' })).toBeVisible();
	await page.waitForTimeout(3000);
	await expect(add).toHaveCount(0);

	// the next book; its details can be edited, and it can be cancelled
	await show(ean13(second));
	await expect(page.getByRole('heading', { name: 'Naskenovaná druhá' })).toBeVisible({
		timeout: 15_000
	});
	await page.getByRole('button', { name: 'Upraviť údaje' }).click();
	await expect(page.getByLabel('Názov', { exact: true })).toHaveValue('Naskenovaná druhá');
	await page.getByRole('button', { name: 'Zrušiť' }).click();
	await expect(camera).toBeInViewport();
	expect(await page.evaluate(() => (window as unknown as { cameras: number }).cameras)).toBe(1);
	const found = await page.request.get(`/api/v1/libraries/${lib}/holdings/isbn/${first}`);
	expect(await found.json()).toHaveLength(1);
	const none = await page.request.get(`/api/v1/libraries/${lib}/holdings/isbn/${second}`);
	expect(await none.json()).toHaveLength(0);

	// the sound can be turned off, and stays off
	const sound = page.getByRole('button', { name: 'Zvuk pri načítaní kódu' });
	await expect(sound).toHaveAttribute('aria-pressed', 'true');
	await sound.click();
	await expect(sound).toHaveAttribute('aria-pressed', 'false');
	await page.reload();
	await page.getByRole('tab', { name: 'Skenovať' }).click();
	await expect(sound).toHaveAttribute('aria-pressed', 'false');
});

test('a new version on the server is announced and the page reloads on request', async ({
	page
}) => {
	await signIn(page);
	const notice = page.getByRole('status').filter({ hasText: 'nová verzia' });
	await expect(notice).toHaveCount(0);
	// The server now has another build: SvelteKit notices it when the tab gets focus.
	await page.route('**/_app/version.json', (route) =>
		route.fulfill({ json: { version: 'newer-build' } })
	);
	await page.evaluate(() => {
		(window as unknown as { beforeReload: boolean }).beforeReload = true;
		window.dispatchEvent(new Event('focus'));
	});
	await expect(notice).toBeVisible();
	await expect(notice).toContainText('Na serveri je nová verzia aplikácie.');

	// "Later" hides it for now.
	await notice.getByRole('button', { name: 'Neskôr' }).click();
	await expect(notice).toHaveCount(0);
	await page.evaluate(() => window.dispatchEvent(new Event('focus')));
	await expect(notice).toHaveCount(0);

	// "Reload" loads the page again, with the build the server has now.
	await page.reload();
	await expect(page.getByRole('link', { name: 'Knižnica' }).first()).toBeVisible();
	await page.evaluate(() => {
		(window as unknown as { beforeReload: boolean }).beforeReload = true;
		window.dispatchEvent(new Event('focus'));
	});
	await notice.getByRole('button', { name: 'Obnoviť' }).click();
	await page.waitForFunction(() => !('beforeReload' in window));
	await expect(page.getByRole('link', { name: 'Knižnica' }).first()).toBeVisible();
});

test('fill in the library from Obálky knih with progress and undo', async ({ page }) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	// The test server has no access to obalkyknih.cz: the answers are made up here.
	let body: unknown = null;
	await page.route(`**/api/v1/libraries/${lib}/enrich/obalky-knih`, (route) => {
		if (route.request().method() === 'GET')
			return route.fulfill({ json: { enabled: true, editions: 3 } });
		body = route.request().postDataJSON();
		const result = {
			checked: 3,
			found: 2,
			updated: 2,
			covers: 1,
			ratings: 2,
			descriptions: 1,
			tocs: 1,
			skipped: [{ work_id: '00000000-0000-4000-8000-000000000002', title: 'Chybná kniha' }],
			group_id: '00000000-0000-4000-8000-000000000001'
		};
		return route.fulfill({
			contentType: 'text/event-stream',
			body:
				'event: progress\ndata: {"done": 3, "total": 3}\n\n' +
				`event: result\ndata: ${JSON.stringify(result)}\n\n`
		});
	});
	let reverted = false;
	await page.route('**/history/00000000-0000-4000-8000-000000000001/revert', (route) => {
		reverted = true;
		return route.fulfill({ json: { reverted: 0 } });
	});

	await page.goto(`/l/${lib}/settings`);
	await expect(page.getByText('Kníh s ISBN: 3.')).toBeVisible();
	await page.getByRole('button', { name: 'Doplniť z Obálok knih' }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog).toContainText('nič sa neprepíše');
	await dialog.getByRole('button', { name: 'Doplniť', exact: true }).click();
	await expect(dialog.getByText('Nájdené na Obálkach knih')).toBeVisible();
	await expect(dialog.getByText('Nové obálky')).toBeVisible();
	await expect(dialog.getByRole('link', { name: 'Chybná kniha' })).toBeVisible();
	expect(body).toEqual({ work_ids: null });

	await dialog.getByRole('button', { name: 'Vrátiť späť' }).click();
	await expect.poll(() => reverted).toBe(true);
	await dialog.getByRole('button', { name: 'Zavrieť' }).last().click();
	await expect(dialog).toHaveCount(0);
});

test('the book page has tabs and steps to the previous and next book of the list', async ({
	page
}, info) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	const series = `Kroniky ostrova ${info.project.name}`;
	for (const [part, title] of [
		[1, 'Prístav'],
		[2, 'Maják'],
		[3, 'Búrka']
	] as const) {
		const res = await page.request.post(`/api/v1/libraries/${lib}/books`, {
			headers: { 'X-CSRF-Token': await csrf(page) },
			data: {
				work: {
					title: `${title} ${info.project.name}`,
					authors: [`Ota Morský ${info.project.name}`],
					series_name: series,
					series_position: part
				},
				edition: { format: 'print_book' }
			}
		});
		expect(res.ok()).toBe(true);
	}
	// open the middle book from the library filtered by the author, sorted by title
	await page.goto(`/l/${lib}?q=${encodeURIComponent(`Ota Morský ${info.project.name}`)}`);
	await page
		.getByRole('link', { name: `Maják ${info.project.name}` })
		.first()
		.click();
	await page.waitForURL(/\/works\//);
	const nav = page.getByRole('navigation', { name: 'Listovanie knihami' });
	await expect(nav).toContainText('2 z 3');
	// the others of the series are offered below the overview
	await expect(page.getByRole('heading', { name: `Ďalšie zo série ${series}` })).toBeVisible();

	// the tab stays while stepping with the arrows and the keyboard
	await page.getByRole('tab', { name: /Poznámky/ }).click();
	await nav.getByRole('button', { name: 'Ďalšia kniha' }).click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(`Prístav ${info.project.name}`);
	await expect(page).toHaveURL(/tab=notes/);
	await expect(nav).toContainText('3 z 3');
	await expect(nav.getByRole('button', { name: 'Ďalšia kniha' })).toBeDisabled();
	await page.locator('body').press('ArrowLeft');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(`Maják ${info.project.name}`);
	await expect(nav).toContainText('2 z 3');
	await page.locator('body').press('ArrowLeft');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(`Búrka ${info.project.name}`);
	await expect(nav).toContainText('1 z 3');

	// "back" returns to the library, not through every book on the way
	await page.getByRole('link', { name: 'Späť do knižnice' }).click();
	await expect(page).toHaveURL(new RegExp(`/l/${lib}\\?q=`));
});

test('the instance administrator sets the catalogues in the UI', async ({ page }, info) => {
	await signIn(page);
	await page.goto('/admin');
	const section = page.locator('section', {
		has: page.getByRole('heading', { name: 'Integrácie' })
	});
	await expect(section).toBeVisible();
	// the test server turns all catalogues off in its environment: locked here
	await expect(section.getByText('nastavené na serveri')).toHaveCount(3);
	await expect(section.getByRole('checkbox', { name: /Obálky knih/ })).toBeDisabled();

	// the Google Books key is write-only: only its last characters come back
	const key = section.getByLabel('Kľúč API');
	await key.fill('AIzaE2eTestKey-000000wxyz');
	await section.getByRole('button', { name: 'Uložiť' }).first().click();
	await expect(page.getByText('Kľúč je uložený.')).toBeVisible();
	await expect(key).toHaveValue('');
	await expect(key).toHaveAttribute('placeholder', /…wxyz/);
	await page.reload();
	await expect(section.getByLabel('Kľúč API')).toHaveAttribute('placeholder', /…wxyz/);
	await section.getByRole('button', { name: 'Vymazať' }).click();
	await expect(page.getByText('Kľúč je odstránený.')).toBeVisible();
	await expect(section.getByLabel('Kľúč API')).toHaveAttribute(
		'placeholder',
		'Kľúč nie je nastavený'
	);

	// the contact for Open Library
	await section
		.getByLabel('Kontakt pre Open Library')
		.fill(`kniznica-${info.project.name}@example.org`);
	await section.getByRole('button', { name: 'Uložiť' }).last().click();
	await expect(page.getByText('Uložené', { exact: true })).toBeVisible();
});

test('after signing out, going back to a library page asks to sign in again', async ({ page }) => {
	await signIn(page);
	// in-app navigations: the page signed out from replaces the about page
	await page.getByRole('button', { name: 'Účet' }).click();
	await page.getByRole('menuitem', { name: 'O aplikácii' }).click();
	await page.waitForURL(/\/about$/);
	await page.getByRole('button', { name: 'Účet' }).click();
	await page.getByRole('menuitem', { name: 'Odhlásiť sa' }).click();
	await page.waitForURL(/\/login$/);
	await expect(page.getByRole('button', { name: 'Prihlásiť sa' })).toBeVisible();
	await page.goBack();
	await expect(page.getByRole('button', { name: 'Prihlásiť sa' })).toBeVisible();
	await expect(page.getByRole('button', { name: 'Účet' })).toHaveCount(0);
});

test('phone: adding from the bottom bar, filters in a sheet, the rest under More', async ({
	page
}, info) => {
	test.skip(info.project.name !== 'mobile', 'the bottom bar is for phones');
	await signIn(page);
	const bar = page.getByRole('navigation', { name: 'Hlavná navigácia' });
	const sheet = page.getByRole('dialog');

	// adding: every way in one sheet; the search takes an ISBN too
	await bar.getByRole('button', { name: 'Pridať' }).click();
	await expect(sheet.getByRole('button', { name: /Naskenovať čiarový kód/ })).toBeVisible();
	await sheet.getByRole('button', { name: /Odfotiť celú policu/ }).click();
	await page.waitForURL(/\/add\?mode=shelf$/);
	await expect(page.getByRole('tab', { name: 'Fotka police' })).toHaveAttribute(
		'aria-selected',
		'true'
	);
	// the sheet works on the add page itself
	await bar.getByRole('button', { name: 'Pridať' }).click();
	await sheet.getByRole('button', { name: /Zadať názov alebo ISBN/ }).click();
	const lookup = page.waitForRequest(/\/holdings\/isbn\/9788000000022$/);
	await page.getByRole('textbox', { name: 'Zadať názov alebo ISBN' }).fill('978-80-000-0002-2');
	await page.getByRole('main').getByRole('button', { name: 'Hľadať' }).click();
	await lookup;

	// filters
	await bar.getByRole('link', { name: 'Knižnica' }).click();
	await page.getByRole('button', { name: 'Filtre' }).click();
	await sheet.getByRole('button', { name: 'E-kniha' }).click();
	await expect(page).toHaveURL(/format=ebook/);
	await sheet.getByRole('button', { name: 'Čítanie' }).click();
	await expect(page.getByRole('button', { name: 'Prečítané', exact: true })).toBeVisible();
	await page.keyboard.press('Escape');
	await sheet.getByRole('button', { name: /^Zobraziť/ }).click();
	await expect(page.getByRole('button', { name: 'Filtre (1)' })).toBeVisible();
	await page.getByRole('button', { name: 'Zrušiť filtre' }).first().click();
	await expect(page).not.toHaveURL(/format=/);

	// More
	await bar.getByRole('button', { name: 'Viac' }).click();
	await sheet.getByRole('link', { name: 'Mapa' }).click();
	await page.waitForURL(/\/map$/);
	await expect(sheet).toBeHidden();
	const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
	expect(wide).toBeLessThanOrEqual(0);
});
