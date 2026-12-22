import { expect, test } from '@playwright/test';
import { signIn } from './helpers.ts';

test('upload an ebook, check a doubtful file and delete one for good', async ({ page }) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	await page.goto(`/l/${lib}/add?mode=file`);
	await page
		.getByLabel('Vybrať súbory')
		.first()
		.setInputFiles(['e2e/fixtures/book.epub', 'e2e/fixtures/broken.epub']);
	await page.waitForURL(/\/files$/);
	await expect(page.getByText('Súbor nie je platný EPUB')).toBeVisible({ timeout: 15_000 });
	await page.getByRole('button', { name: 'Zahodiť: broken.epub' }).click();
	const book = page.getByRole('main').getByRole('link', { name: /Hvezdár z prístavu/ });
	await book.click();
	await expect(page.getByRole('heading', { level: 1, name: 'Hvezdár z prístavu' })).toBeVisible();
	await expect(page.getByText('book.epub')).toBeVisible();

	// the same file again: nothing is added
	await page.goto(`/l/${lib}/files`);
	await page.getByLabel('Vybrať súbory').first().setInputFiles('e2e/fixtures/book.epub');
	await expect(page.getByText('Presne tento súbor už v knižnici máš.')).toBeVisible({
		timeout: 15_000
	});
	await page.getByRole('button', { name: /^Zahodiť/ }).click();
	await expect(page.getByText('Presne tento súbor už v knižnici máš.')).toBeHidden();

	await book.first().click();
	await page.getByRole('button', { name: 'Presunúť súbor do koša: book.epub' }).click();
	await expect(page.getByText('book.epub')).toBeHidden();
	await page.goto(`/l/${lib}/trash`);
	await page.getByRole('button', { name: 'Vymazať natrvalo' }).click();
	await page.getByRole('dialog').getByRole('button', { name: 'Vymazať natrvalo' }).click();
	await expect(page.getByText('Súbor je vymazaný.')).toBeVisible();
});

test('read a book: place, bookmark and highlight stay', async ({ page }) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	await page.goto(`/l/${lib}/add?mode=file`);
	await page.getByLabel('Vybrať súbory').first().setInputFiles('e2e/fixtures/book.epub');
	await page.waitForURL(/\/files$/);
	await page
		.getByRole('main')
		.getByRole('link', { name: /Hvezdár z prístavu/ })
		.first()
		.click({ timeout: 15_000 });
	await page.getByRole('link', { name: 'Čítať', exact: true }).click();
	const place = page.getByRole('slider', { name: 'Miesto v knihe' });
	await expect(place).toBeVisible();
	await page.keyboard.press('Escape'); // whatever the bars did meanwhile, the user decides now
	if (!(await place.isVisible())) await page.keyboard.press('Escape');

	const start = Number(await place.inputValue());
	await page.getByRole('button', { name: 'Ďalšia strana' }).click();
	await expect.poll(async () => Number(await place.inputValue())).toBeGreaterThan(start);
	await page.getByRole('button', { name: 'Záložka', exact: true }).click();
	await expect(page.getByRole('button', { name: 'Záložka', exact: true })).toHaveAttribute(
		'aria-pressed',
		'true'
	);

	// select words in the shown chapter
	const chapter = page.frames().findLast((f) => f.url().startsWith('blob:'))!;
	await chapter.evaluate(() => {
		const p = [...document.querySelectorAll('p')].find((x) => x.textContent.length > 20)!;
		const range = document.createRange();
		range.selectNodeContents(p);
		getSelection()!.removeAllRanges();
		getSelection()!.addRange(range);
	});
	await page.getByRole('button', { name: 'Zvýrazniť nazeleno' }).click();
	await expect(page.getByRole('toolbar')).toBeHidden();
	const saved = Number(await place.inputValue());

	await page.getByRole('link', { name: 'Zavrieť knihu' }).click();
	await expect(page.getByRole('link', { name: /^Pokračovať · \d+ %/ })).toBeVisible();
	await page.getByRole('tab', { name: /^Poznámky/ }).click();
	await expect(page.getByRole('link', { name: 'Otvoriť v knihe' })).toBeVisible();

	await page.getByRole('link', { name: /^Pokračovať/ }).click();
	await expect(place).toBeVisible();
	await expect.poll(async () => Number(await place.inputValue())).toBeCloseTo(saved, 2);
	await page.getByRole('button', { name: 'Obsah a záložky' }).click();
	await page.getByRole('tab', { name: 'Záložky' }).click();
	await expect(page.getByRole('dialog').getByRole('button', { name: /%/ })).toBeVisible();
	await page.getByRole('tab', { name: 'Zvýraznenia' }).click();
	await expect(page.getByRole('dialog').getByRole('listitem')).toHaveCount(1);
});

test('listen to an audiobook: chapters, speed and the place stay', async ({ page }) => {
	await signIn(page);
	const lib = page.url().match(/\/l\/([0-9a-f-]+)/)![1];
	await page.goto(`/l/${lib}/add?mode=file`);
	await page.getByLabel('Vybrať súbory').first().setInputFiles('e2e/fixtures/audiobook.mp3');
	await page.waitForURL(/\/files$/);
	await page
		.getByRole('main')
		.getByRole('link', { name: /Ozveny údolia/ })
		.first()
		.click({ timeout: 15_000 });
	await page.getByRole('button', { name: 'Počúvať', exact: true }).click();
	const mini = page.getByRole('region', { name: 'Prehrávač' });
	await expect(mini).toContainText('Prvé stretnutie');
	await expect(mini.getByRole('button', { name: 'Pozastaviť' })).toBeVisible();

	await mini.getByRole('button', { name: /^Otvoriť prehrávač/ }).click();
	const large = page.getByRole('dialog');
	await large.getByRole('button', { name: 'Ďalšia kapitola' }).click();
	await expect(large.getByText('Cesta do hôr')).toBeVisible();
	await large.getByRole('button', { name: /^Rýchlosť/ }).click();
	await page.getByRole('menuitem', { name: '1,5×' }).click();
	await large.getByRole('button', { name: 'Záložka' }).click();
	await large.getByRole('button', { name: 'Kapitoly a záložky' }).click();
	await large.getByRole('button', { name: /^Návrat/ }).click();
	await large.getByRole('tab', { name: 'Záložky' }).click();
	await expect(large.getByRole('listitem')).toHaveCount(1);
	await large.getByRole('button', { name: 'Pozastaviť' }).click();
	await large.getByRole('button', { name: 'Zmenšiť prehrávač' }).click();

	// the player stays while moving around the app
	await page.goto(`/l/${lib}/reading`);
	await page.getByRole('button', { name: /Ozveny údolia/ }).click();
	await expect(mini).toContainText('Návrat');
	await mini.getByRole('button', { name: /^Otvoriť prehrávač/ }).click();
	await expect(large.getByRole('button', { name: 'Rýchlosť: 1,5×' })).toBeVisible();
	await large.getByRole('button', { name: 'Zmenšiť prehrávač' }).click();
	await page.getByRole('link', { name: 'Želania' }).first().click();
	await expect(mini).toContainText('Návrat');

	// heard to the end: written down as finished
	await mini.getByRole('button', { name: /^Otvoriť prehrávač/ }).click();
	await large.getByRole('slider').fill('49');
	await large.getByRole('button', { name: 'Áno, dočítané' }).click({ timeout: 10_000 });
	await expect(page.getByText('Zapísané ako dočítané.')).toBeVisible();
	await large.getByRole('button', { name: 'Zmenšiť prehrávač' }).click();
	await mini.getByRole('button', { name: 'Zavrieť prehrávač' }).click();
	await expect(mini).toBeHidden();
});
