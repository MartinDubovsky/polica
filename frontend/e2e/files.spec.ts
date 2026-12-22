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
