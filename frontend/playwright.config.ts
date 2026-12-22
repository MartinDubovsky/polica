/**
 * End-to-end tests against the real backend serving the built frontend.
 * Run `npm run build` first; the backend gets a fresh, throw-away data directory.
 */
import { defineConfig, devices } from '@playwright/test';

declare const process: { env: Record<string, string | undefined> };

// another port and directory let two projects run side by side
const PORT = Number(process.env.POLICA_E2E_PORT ?? 8123);
const DATA = process.env.POLICA_E2E_DIR ?? '/tmp/polica-e2e';

export default defineConfig({
	testDir: 'e2e',
	fullyParallel: false,
	workers: 1,
	retries: process.env.CI ? 1 : 0,
	reporter: process.env.CI ? [['github'], ['list']] : 'list',
	use: {
		baseURL: `http://127.0.0.1:${PORT}`,
		locale: 'sk-SK',
		trace: 'off',
		// A Chromium installed apart from Playwright (e.g. a pre-installed one of another version).
		launchOptions: { executablePath: process.env.POLICA_E2E_CHROMIUM || undefined }
	},
	projects: [
		{ name: 'desktop', use: { ...devices['Desktop Chrome'] } },
		{ name: 'mobile', use: { ...devices['Pixel 7'] } }
	],
	webServer: {
		command: `rm -rf ${DATA} && mkdir -p ${DATA}/library ${DATA}/dropin && cd ../backend && uv run uvicorn polica.app:create_app --factory --host 127.0.0.1 --port ${PORT}`,
		url: `http://127.0.0.1:${PORT}/api/v1/health`,
		reuseExistingServer: false,
		timeout: 60_000,
		env: {
			POLICA_DATA_DIR: `${DATA}/data`,
			POLICA_LIBRARY_DIR: `${DATA}/library`,
			POLICA_BACKUP_DIR: `${DATA}/backups`,
			POLICA_DROPIN_DIR: `${DATA}/dropin`,
			POLICA_STATIC_DIR: '../frontend/build',
			POLICA_PUBLIC_URL: `http://127.0.0.1:${PORT}`,
			POLICA_COOKIE_SECURE: 'false',
			POLICA_GOOGLE_BOOKS_ENABLED: 'false',
			POLICA_OPEN_LIBRARY_ENABLED: 'false',
			POLICA_OBALKY_KNIH_ENABLED: 'false',
			POLICA_BACKUP_ENABLED: 'false'
		}
	}
});
