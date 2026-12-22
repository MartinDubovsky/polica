// @ts-nocheck – runs in Node, the project has no Node types
import { cpSync, mkdirSync, readdirSync } from 'node:fs';

// What pdf.js loads at run time (character maps, fonts, image decoders): served from
// /pdfjs/. The WebAssembly decoders are left out, our CSP allows only their JS twins.
const PDFJS = 'node_modules/pdfjs-dist';
mkdirSync('static/pdfjs/wasm', { recursive: true });
for (const dir of ['cmaps', 'standard_fonts', 'iccs'])
	cpSync(`${PDFJS}/${dir}`, `static/pdfjs/${dir}`, { recursive: true });
for (const file of readdirSync(`${PDFJS}/wasm`))
	if (/_nowasm_fallback\.js$|^LICENSE_(PDFJS_)?(JBIG2|OPENJPEG)$/.test(file))
		cpSync(`${PDFJS}/wasm/${file}`, `static/pdfjs/wasm/${file}`);
