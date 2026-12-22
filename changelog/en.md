# Changelog

Versions are named by their release date (YYYY.MM.DD).

## 2026.12.22.1

### Improved
- Books without a cover: tap the empty cover on the book page to add a picture from the camera, the gallery or your files. On a computer it opens the file picker.
- Books unknown to Google Books and Open Library are now filled in from Obálky knih when you scan them: title, authors, publisher, year and page count, not only the cover.
- Fast adding by scanning: once a code is read, the book with its cover and basic details takes the place of the camera. “Add and scan next” saves it and the camera continues without a wait. The chosen shelf stays for the next books.
- When the first cover offered cannot be downloaded, scanning uses the next one.

### Fixed
- Filling in from Obálky knih is no longer stopped by one book with faulty data in the catalogue. Links with a space are repaired, and the result names any book that could not be filled in.
- Covers and tables of contents of Slovak books from Obálky knih are downloaded now. Their files are on a Slovak server (CVTI SR) that Polica did not know.
- Adding a book by its title also brings the annotation, contents and rating from Obálky knih, not only the cover, and for all results.
- When the contents of a book cannot be downloaded, the cover and other details are no longer lost.

## 2026.12.22

### New
- First run: create the administrator account; no default passwords.
- Sign in, sign out, list of signed-in devices and password change.
- Libraries with owner, manager, editor and viewer roles; invitations by link.
- Household members (also without an account, e.g. children) and contacts.
- Catalogue: works, editions and copies, authors, series, wishes, rooms, bookcases and shelves.
- Extra details for each copy: condition, signature, inscription, acquisition, price and value.
- Book lookup by ISBN or title (Google Books, Open Library, Obálky knih) and adding a book in one step, including its cover.
- "Do we have it?" – check by ISBN and warnings about possible duplicates.
- Change history with undo of a whole operation, and a trash with restore.
- Web interface for phones and computers in Slovak, English, German and Spanish, with light and dark appearance.
- Library as a grid of covers or a table with selectable columns; filters by format, room and shelf, sorting, and search that ignores diacritics.
- Add a book by scanning the ISBN with the camera, by searching for the title, or by hand.
- Book page with editions and copies, editing, and moving to the trash with undo.
- Library map: rooms, bookcases and shelves with the number of books.
- “Want to read” and “Want to buy” wishes with priority.
- Library settings (members, invitations, people) and account settings (language, appearance, password, signed-in devices).
- “About” page with this list of changes.
- More filters: any conditions over all fields, groups of “all” (AND) / “any” (OR) and “is not” (NOT).
- Quick filters by author, genre and lists (on all / on any, exclude a list).
- Book lists – shared with the library or personal, in your own order; add books from the book page or in bulk.
- Views: save filters, sorting, display and columns and get back to them with one tap.
- Quick search (Ctrl+K): books, authors, series, shelves and lists as you type.
- Bulk actions on selected books: move to a shelf, add to or remove from a list, change details and move to trash – all of it can be undone.
- Readings: who is reading or has read a book (also together with children, aloud or listening), from when to when – even with an imprecise date (month or year only) – page, thoughts and a 1–5 forget-me-not rating.
- “Start reading” and “Finished” with one tap on the book page.
- Reading calendar (month and year with covers of finished books) and a timeline per person, with filters.
- Calendar subscription (iCal) for Google, Apple or Outlook with a private link you can revoke any time, plus an .ics download.
- Loans in both directions: who we lent a book to and who we borrowed one from, with a due date; overview of current, overdue and past loans.
- Reminders for loans that are due soon or overdue.
- Reading filter: read, in progress and unread – for anyone or a specific person; more filters also by rating.
- Connect Claude (claude.ai, including the mobile app) as a custom connector: Claude can read the library – books, shelves, readings, loans – and look up book data.
- Change proposals from Claude: nothing changes until an owner or manager approves them. Before → after comparison, warnings about duplicates and conflicts, bulk approval (including “everything above X % confidence”), editing before approval and a comment for Claude.
- Number of waiting proposals in the menu; approved changes are marked as made by Claude in the history and can be undone.
- The connector address and a list of connected apps you can disconnect, in your account settings.
- Bookcase page: a diagram of the shelves with book spines in order, and a switch to the bookcase photo.
- Photos of bookcases and shelves (also straight from the phone camera): straighten by four corners, balance colours and mark the shelves in the photo; the original is kept.
- Photos for Claude to process: Claude recognises the books in a photo and proposes new copies, moves and the order on the shelf, with the spine outlined in the photo – you see the crop when approving.
- “Where is it?” from a book page and from a scan result: the bookcase with the book highlighted in the diagram and in the photo.
- A new bookcase can be created with its number of shelves; the map shows a thumbnail of the bookcase photo and how many photos wait for Claude.
- On phones the app no longer zooms – neither on double tap nor when typing into a field.
- Notes, quotes and highlights for books – with page, person, tags and photos of pages; personal notes are visible only to you.
- Text from a photographed page (OCR in Slovak, Czech, English, German and Spanish): mark a paragraph with your finger or the mouse and the text goes into the quote.
- Notes page: all quotes and notes in one place, search that ignores diacritics, filters by kind, person and tag, and download as Markdown.
- Claude can read notes and quotes and propose new ones (e.g. a transcript of a photographed page) – as a proposal to approve.
- Statistics: what your library holds (formats, languages, genres, authors, rooms, decades, growth, loans) and who read how much – by year and month, pages, average rating, most read authors and genres. Narrow them with the same filter as the library; Claude can summarise them too.
- Export the books you're looking at (with their filter and order): a CSV spreadsheet with the columns you pick, for Excel or Google Sheets, or a page to print or save as PDF – as a list or a catalogue with covers. Statistics can be printed too; printing always uses the light theme.
- Automatic daily backups (database and images in one ZIP file you can open without Polica), rotated to keep 7 daily, 4 weekly and 12 monthly. The server administrator finds "Server administration" in the account menu: back up now, download, verify a restore, delete, and how to restore. A failed backup or a missing disk shows up there.
- Notifications in one place (the bell in the header, across all your libraries): loans before and after their due date, proposals to review for managers, and backup problems for the server administrator.
- Email (optional, once the server administrator sets up SMTP): a daily summary of what is new – each thing is sent only once; you can turn it off in your account settings. An invitation with an email address is sent by Polica straight away. The server administrator sees the email settings and can send a test email.
- Export the whole library in the library settings: one ZIP with all records (JSON and CSV tables) and images that you can open without Polica. When you create a new library you can import it – for example to move to another server; the whole import can be undone in the history.
- Import books from a CSV table (Excel, Google Sheets, another app): map the columns to book fields (Polica suggests a mapping from the headers), check how many books will be added, what is skipped as a duplicate and which rows have errors, then add them. Authors, series and shelves are found by name; the whole import can be undone in one step.
- Add a book by its cover: take a photo of the front, Polica reads the title and author, looks the book up, and your photo becomes its cover.
- Take a cover with your phone, choose a file, drag it in or paste it with Ctrl+V. Just mark its four corners – a cover photographed at an angle is straightened.
- ISBN scanning works on iPhone and iPad too, and in browsers without their own barcode reader.
- Select several books: Ctrl (Cmd on a Mac) + click, Shift + click for a range, a long press on phones; “Select all” (Ctrl+A) selects every book found, Esc clears the selection.
- The library table has more columns – genres, publisher, ISBN, language, pages, place, read by, last finished, rating and date added; sort by clicking a column.
- Proposals from Claude can be filtered by kind of record, source and confidence, and decided with the keyboard: J/K next and previous, X select, A approve, R reject, E edit and approve.
- When a new version of Polica is on the server, the app tells you and reloads with one tap.
- Obálky knih: readers' rating (separate from the household's ratings, also as a table column and sort), the annotation as the book's description, the table of contents (searchable text and PDF) and links to the book's page on Obálky knih and in other catalogues (e.g. Databáze knih). "Fill in from Obálky knih" on a book, for selected books and in the settings for the whole library finds missing covers and details with a progress bar; nothing is overwritten and it can be undone.
- Server administration → Integrations: the instance administrator turns Obálky knih, Google Books and Open Library on, enters the Google Books key and the contact for Open Library right in the app and tests the connection. The key is stored encrypted and never shown in full again; settings set on the server take precedence. Changes apply at once, without a restart.
- Ebooks and audiobooks: upload an EPUB, PDF, MP3 or M4B and Polica reads the title, author, cover and chapters, completes the details from the catalogues and adds the book to the library.
- The Files page: upload progress, and files where the book is uncertain, that are damaged or that you already have.
- A folder on the server: files you copy there (also a Calibre export or an audiobook split into CDs) move into the library by themselves.
- Files on the disk have readable folders by author and title, with the cover and a metadata.json file; the naming template can be changed in the library settings.
- Files on the page of a book: download, add another format, trash. Only the owner or a manager can delete them for good.
- Read books right in Polica: open an EPUB or a PDF with **Read** on the book page. Turn pages by tapping, swiping or with the arrow keys, search the book, move through its contents and choose the paper (white, sepia, dark, black), text size, font, line spacing and margins.
- Polica remembers where you stopped, for each person and across devices. Books in progress are also at the top of the Reading page. When you start a book you have no reading of, it is recorded as being read (you can undo it), and at the end you are offered to finish it with a rating.
- In the reader you can highlight text in four colours, add your own comment and set bookmarks. Highlights are among the notes of the book, and “Open in the book” takes you back to the exact place.
- Audiobook player: start an MP3 or M4B with **Listen** on the book page and it keeps playing while you move around Polica or read. It has chapters, skipping 15 seconds back and 30 forward, speed from 0.75× to 2.5×, a sleep timer (also at the end of the chapter), bookmarks and controls on the lock screen and headphones. Place and speed are remembered for each person.
- Genres: a book has one or more genres from a fixed list of 43, shown in your language. You can filter by them, change them in bulk and see them in statistics and exports. Polica takes them from the catalogues when you add a book and can fill them in for older books in the library settings; Claude can propose the rest. Topics stay as free tags.
- Polica can be installed on a phone or computer as an app named “Polica”, with a new icon: a book with a daisy.

### Improved
- The book page has tabs: Overview, Readings, Notes, and Editions and copies (the tab stays in the address). The arrows or the ← → keys go to the previous and next book in the order you opened it from the library, and the overview shows more books in the series and by the author.
- Clearer screens: content starts higher up, a phone shows three covers side by side, rare actions are in the “…” menu and buttons are larger for fingers.
- The “Add” button on a phone offers every way: scan the barcode, type a title or ISBN, photograph the cover, photograph a whole shelf or fill in by hand.
- The book page shows at once where the book stands, who has borrowed it and who is reading or has read it.
- Switch libraries in the account menu at the top right; search gets the full row on a phone.
- The full library export can include ebooks and audiobooks.
- The “Subjects” field when editing a book is now called “Genres and subjects”, so it is clear that the genre goes there.
- On large monitors the library, lists, wishes, loans and notes use the whole width; on very wide screens a book's notes get a column of their own.
- Pages no longer jump while loading: the book count and filters have their place reserved, placeholders show where books will appear, and the scrollbar does not change the page width.
- Smooth transitions between pages and gentler animations (they respect “reduce motion”).
- Selection ticks no longer cover the covers; a selected book shrinks slightly and gets a frame. Bulk actions are in a floating bar at the bottom.
- Consistent rounded corners on switches and menus (inner and outer corners match).
- The scanner confirms a read barcode: the frame turns green, shows the ISBN and a short tone plays. The sound can be turned off with the button in the corner of the camera.
- Notifications appear above the floating action bar instead of covering it.
- CSV book import and full library import show their progress and no longer time out on large files (also behind Cloudflare Tunnel).
- Faster import of many books: the search index is updated once at the end instead of after every book.
- The app runs on the latest versions of Python (3.15), Debian (13) and the libraries it uses.
- Accessibility: every screen passes an automatic WCAG 2.2 AA check in the light and dark look, and the main things work with the keyboard. Thin spines in the bookcase drawing are a little wider, so a finger can hit them.

### Fixed
- Opening a book and stepping with the arrows are fast again: moving to another book no longer reloads the whole library, the books around the open one are loaded ahead and the content no longer cross-fades between books, so the arrows switch at once.
- ISBN scanning on iPhone: a new Polica reader, which works in every browser, now reads the code in the live picture and in photos. There is also a “Photograph the barcode” button – the phone's camera focuses up close – and a tip when a code cannot be read for a while.
- Book lookups in Google Books work again. Until now every search came back empty.
- Obálky knih is off by default because it answers only registered libraries, so searches no longer wait for it. A server with a registered IP address can turn it on.

### Security
- Passwords protected with Argon2id; protection against repeated sign-in attempts.
- Protection against forged requests (CSRF) and strict security headers.
- Uploaded images are re-encoded and stripped of hidden data (e.g. GPS).
- Covers from external sources are loaded through the server – the browser does not contact third-party servers.
- The calendar subscription link is stored only as a hash and stops working when you revoke it or when the person is no longer a library member.
- Claude connects via OAuth with a confirmation in Polica: you choose the library and the access (read, propose). Credentials are stored only as hashes, can be revoked at any time and stop working once you are no longer a library member.
- The first account needs a one-time code from the server log, so nobody else can take over a new installation. Whoever runs the server can reset a forgotten password with the reset-password command.
- When you change your password you can also disconnect Claude and calendar links. Personal notes no longer get into proposals that others see, and invitations made by someone who left the library stop working.
