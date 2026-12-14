---
name: "Polica — Forget-Me-Not Home Library"
description: "A calm, sunlit pastel-blue design system for a family home library manager, pairing warm editorial serifs with rounded humanist sans-serif typography and delicate forget-me-not accents."
---

## Overview

Polica is designed to feel like a quiet, sunlit reading corner at home—warm, inviting, and thoughtfully organized without ever feeling corporate or clinical. The interface balances editorial warmth with clear data structure so a family of readers can browse book covers, track reading progress across household members, manage loans, and locate any volume down to its exact shelf.

The visual style blends **Editorial Minimalism** with **Soft Tactile Warmth**: generous whitespace over a pale blue-white canvas, crisp white book-card surfaces lifted by diffuse pastel-tinted shadows, and subtle forget-me-not flower ornaments (five rounded periwinkle petals with a soft butter-yellow center) used sparingly for brand charm and 1–5 flower ratings.

## Colors

The palette is anchored in calm, desaturated pastel blues inspired by forget-me-not petals, grounded by deep navy slate typography for effortless reading contrast, and punctuated very sparingly by soft butter-yellow centers.

- **Background (`#F6F9FC`):** A very light blue-white canvas that evokes daylight on linen paper.
- **Surface (`#FFFFFF`):** Crisp white cards and panels where colorful book covers act as the visual hero.
- **Primary (`#8FB3E0`):** Soft periwinkle blue for active navigation pills, primary action buttons, and progress bars, paired with deep navy slate text (`#2C3A52`) for high contrast.
- **Secondary (`#C9DCF2`):** Misty blue for subtle pill containers, hover washes, and soft dividers.
- **Accent (`#F5D77A`):** Soft butter yellow used sparingly for forget-me-not flower centers, active notification badges, and subtle highlights.
- **On-Surface (`#2C3A52`):** Deep navy slate for primary headings, book titles, and body copy.

```yaml
colors:
  background: "#F6F9FC"
  on-background: "#2C3A52"
  surface: "#FFFFFF"
  on-surface: "#2C3A52"
  surface-container: "#E8F2FF"
  on-surface-container: "#2C3A52"
  surface-container-low: "#F1F6FC"
  on-surface-container-low: "#2C3A52"
  on-surface-variant: "#515F79"
  primary: "#8FB3E0"
  on-primary: "#2C3A52"
  primary-deep: "#3C6189"
  on-primary-deep: "#FFFFFF"
  primary-tint: "#EAF1FF"
  on-primary-tint: "#224970"
  secondary: "#C9DCF2"
  on-secondary: "#2C3A52"
  accent: "#F5D77A"
  on-accent: "#3C2F00"
  outline: "#9AADC2"
  outline-variant: "#D1E4FB"
  success: "#3B7A57"
  on-success: "#FFFFFF"
  success-container: "#E7F3EC"
  on-success-container: "#1F4B32"
  warning-container: "#FFF0C9"
  on-warning-container: "#3C2F00"
  error: "#BA1A1A"
  on-error: "#FFFFFF"
  error-container: "#FFDAD6"
  on-error-container: "#690005"
  violet-container: "#EDE8FA"
  on-violet-container: "#432C7A"
  dark-background: "#111824"
  dark-on-background: "#EBF2FA"
  dark-surface: "#182232"
  dark-on-surface: "#EBF2FA"
  dark-surface-container: "#202D42"
  dark-on-surface-container: "#EBF2FA"
  dark-surface-container-low: "#141D2B"
  dark-on-surface-container-low: "#EBF2FA"
  dark-on-surface-variant: "#A8B9D0"
  dark-primary-tint: "#22324A"
  dark-on-primary-tint: "#C9DCF2"
  dark-outline: "#536884"
  dark-outline-variant: "#2D4059"
  dark-success-container: "#1B3B2B"
  dark-on-success-container: "#A7E0BE"
  dark-warning-container: "#3B3116"
  dark-on-warning-container: "#F5D77A"
```

## Typography

Polica pairs **Fraunces**—a warm, expressive old-style serif—for headings, page titles, and book titles with **Nunito Sans**—a clean, rounded humanist sans-serif—for navigation, filter chips, metadata, and dense table views.

- **Headlines & Titles:** `Fraunces` with soft optical warmth (`text-balance` on multi-line headings).
- **UI & Metadata:** `Nunito Sans` with `tabular-nums` on reading percentages, shelf indices, and counts.

```yaml
typography:
  display-lg:
    fontFamily: "Fraunces"
    fontSize: 36px
    fontWeight: 600
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Fraunces"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 36px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Fraunces"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Fraunces"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Fraunces"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Nunito Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-md:
    fontFamily: "Nunito Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Nunito Sans"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Nunito Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Nunito Sans"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Nunito Sans"
    fontSize: 11px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.3px
```

## Layout & Spacing

Polica uses a desktop-first **Three-Zone App Shell** on `1280px+` viewports:
1. **Left Navigation Rail (`240px` fixed):** Brand mark ("Polica" with a delicate forget-me-not), primary navigation links, and settings anchored at the bottom.
2. **Center Library Workspace (fluid `1fr`):** Sticky top header with library switcher, global search (`Ctrl+K`), and user avatar; followed by filter chips, saved view pills, view-mode/sort controls, and a responsive book-cover grid (3–4 columns) or data table.
3. **Right Activity Rail (`296px` fixed on desktop):** The "Práve čítame" family reading panel with individual progress bars and subtle empty-state ornaments.

On tablet and mobile viewports, the right panel stacks below the main grid and the left rail collapses into a drawer. Spacing follows a strict `4px` / `8px` grid.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 28px
```

## Elevation & Depth

Hierarchy is established primarily through **tonal contrast** between the `#F6F9FC` canvas and crisp `#FFFFFF` cards, reinforced by **soft diffuse pastel shadows** (`0 8px 24px -6px rgba(44, 58, 82, 0.07)`) and hairline `1px` borders in `outline-variant` (`#D1E4FB`) rather than heavy drop shadows. Book covers receive their own subtle elevation (`0 6px 16px -4px rgba(44, 58, 82, 0.14)`) so they feel tactile and physical on the white card.

## Shapes

Corners are generous and welcoming—`12px` (`md`) for filter pills, inputs, and buttons, `16px` (`lg`) for book cards, sidebar panels, and modals, and `9999px` (`full`) for status badges, saved-view pills, and avatars. Book covers use a crisp `8px` (`DEFAULT`) radius to preserve their physical jacket silhouette.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 20px
  full: 9999px
```

## Motion & Micro-interaction

Motion is gentle and unhurried, like turning a page. Hovering a book card lifts it subtly (`-2px` on Y) over `180ms`, while filter chips and view toggles respond in `120ms`. Nothing loops or bounces playfully.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  card-lift:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

Polica speaks in warm, natural **Slovak**, using friendly, everyday family library terminology rather than technical database jargon.

- **Tone:** Calm, affectionate, clear ("Knižnica", "Práve čítame", "Požičané von").
- **Capitalisation:** Sentence case across navigation, buttons, and filter chips.
- **Shelf Breadcrumbs:** Always formatted with chevron separators: `Miestnosť › Regál N › Polica N`.
- **Numbers:** Tabular numerals (`tabular-nums`) for reading percentages (`45 %`), book counts, and shelf numbers.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Searchbar** → `@components/searchbar.html` — `searchbar-standard`, `searchbar-with-suggestions`
