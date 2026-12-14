# Changelog

Versions are named by their release date (YYYY.MM.DD).

## Upcoming

### New
- First run: create the administrator account; no default passwords.
- Sign in, sign out, list of signed-in devices and password change.
- Libraries with owner, manager, editor and reader roles; invitations by link.
- Household members (also without an account, e.g. children) and contacts.
- Catalogue: works, editions and copies, authors, series, wishes, rooms, bookcases and shelves.
- Extra details for each copy: condition, signature, dedication, acquisition, price and value.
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

### Security
- Passwords protected with Argon2id; protection against repeated sign-in attempts.
- Protection against forged requests (CSRF) and strict security headers.
- Uploaded images are re-encoded and stripped of hidden data (e.g. GPS).
- Covers from external sources are loaded through the server – the browser does not contact third-party servers.
