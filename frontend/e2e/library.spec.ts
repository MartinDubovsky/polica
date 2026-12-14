import { expect, test, type Page } from '@playwright/test';

// One shared instance: the first test creates the administrator, later tests sign in.
const EMAIL = 'eva@example.org';
const PASSWORD = 'modré nezábudky kvitnú';

async function signIn(page: Page) {
	await page.goto('/');
	await page.waitForURL(/\/(login|setup|l\/)/);
	if (page.url().includes('/setup')) {
		await page.fill('#name', 'Eva Vzorová');
		await page.fill('#email', EMAIL);
		await page.fill('#password', PASSWORD);
		await page.fill('#password2', PASSWORD);
		await page.getByRole('button', { name: 'Vytvoriť účet' }).click();
		await page.waitForURL(/libraries\/new/);
		await page.fill('#name', 'Testovacia knižnica');
		await page.getByRole('button', { name: 'Vytvoriť knižnicu' }).click();
	} else if (page.url().includes('/login')) {
		await page.fill('#email', EMAIL);
		await page.fill('#password', PASSWORD);
		await page.getByRole('button', { name: 'Prihlásiť sa' }).click();
	}
	await page.waitForURL(/\/l\/[0-9a-f-]+/);
}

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

	await page.getByRole('button', { name: 'Presunúť do koša' }).first().click();
	await page.getByRole('dialog').getByRole('button', { name: 'Presunúť do koša' }).click();
	await page.waitForURL(new RegExp(`/l/${lib}$`));

	await page.goto(`/l/${lib}/trash`);
	await expect(page.getByText(title)).toBeVisible();
	await page.getByRole('button', { name: 'Obnoviť' }).first().click();
	await expect(page.getByText('Kôš je prázdny')).toBeVisible();

	await page.goto(`/l/${lib}?q=${encodeURIComponent('zahrada pod')}`);
	await expect(page.getByText(title).first()).toBeVisible();
});

test('map: room, bookcase and shelf', async ({ page }, info) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	const room = `Pracovňa ${info.project.name}`;
	await page.goto(`/l/${lib}/map`);
	await page.getByRole('button', { name: 'Pridať miestnosť' }).first().click();
	await page.fill('#loc-name', room);
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	const section = page.locator('section', { has: page.getByRole('heading', { name: room }) });
	await section.getByRole('button', { name: 'Pridať regál' }).click();
	await page.getByRole('dialog').getByRole('button', { name: 'Uložiť' }).click();
	await expect(section.getByText('Regál nemá police.')).toBeVisible();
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
	await page.getByRole('button', { name: 'Uložiť pohľad' }).click();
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

	// start, finish and rate a reading
	await page.getByRole('button', { name: 'Začať čítať' }).click();
	await expect(page.getByText('Čítanie začalo')).toBeVisible();
	await page.getByRole('button', { name: 'Dočítané', exact: true }).click();
	const dialog = page.getByRole('dialog');
	await dialog.getByRole('button', { name: 'Hodnotenie 4 z 5' }).click();
	await dialog.getByRole('button', { name: 'Uložiť' }).click();
	await expect(page.getByRole('img', { name: 'Hodnotenie 4 z 5' })).toBeVisible();

	// lend the copy to a new contact
	await page.getByRole('button', { name: 'Požičať' }).click();
	await dialog.getByRole('combobox', { name: 'Komu' }).selectOption({ label: 'Nový kontakt' });
	await dialog.getByLabel('Meno').fill(friend);
	await dialog.getByRole('button', { name: 'Uložiť' }).click();
	await expect(page.getByText(`Požičané: ${friend}`)).toBeVisible();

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
});
