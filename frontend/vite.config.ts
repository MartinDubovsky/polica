import { paraglideVitePlugin } from '@inlang/paraglide-js';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

// The backend serves the built SPA; in development Vite proxies the API to it.
declare const process: { env: Record<string, string | undefined> };
const backend = process.env.POLICA_BACKEND ?? 'http://127.0.0.1:8000';

export default defineConfig({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// Single-page app: every unknown path loads index.html and routes on the client.
			adapter: adapter({ fallback: 'index.html', strict: true }),
			// The SPA is served by the backend; no polling for new deployments.
			version: { pollInterval: 0 }
		}),
		paraglideVitePlugin({
			project: './project.inlang',
			outdir: './src/lib/paraglide',
			strategy: ['localStorage', 'preferredLanguage', 'baseLocale'],
			localStorageKey: 'polica.locale',
			emitTsDeclarations: true
		})
	],
	server: {
		proxy: { '/api': { target: backend, changeOrigin: false } }
	},
	build: { target: 'es2022' }
});
