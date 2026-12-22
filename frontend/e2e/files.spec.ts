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
