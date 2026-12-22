# User guide

## The idea

Polica distinguishes three things:

- a **book** (work): the text itself, with its author, genres and readings,
- an **edition**: one publication of it, with an ISBN, publisher, cover and format,
- a **copy**: the thing on your shelf, or a file. You can have several copies of one edition.

Usually you do not have to think about it: adding a book creates all three.

A **library** is a household. Everybody in it has a role:

| Role | Can |
|---|---|
| Viewer | browse, read and listen, write personal notes |
| Editor | add and change books, readings, places, loans and lists |
| Manager | also invite people, approve proposals, change the settings |
| Owner | also transfer or delete the library |

Children and others without an account are **people** of the library: you record their
reading for them (Library settings → People).

## Adding books

*Add book* offers several ways:

- **Scan** the ISBN barcode with the camera. The book appears at once, with a note if you
  already have it. *Add and scan next* saves it and returns to the camera; the chosen shelf
  stays for the next book.
- **Search** by title, author or ISBN.
- **Cover**: photograph the front; the title is read from it and your photo can stay as the
  cover.
- **By hand**, for anything the catalogues do not know.
- **Files**: upload EPUB, PDF, MP3 or M4B.
- **CSV**: map the columns of a spreadsheet, check the result, then import it. The whole
  import can be undone.
- **A photo of a whole shelf**, read by [Claude](claude.md).

## Genres and topics

Genres come from a fixed list, so that filters and statistics make sense. They are taken
from the catalogues when you add a book. For books without one use Library settings → *Fill
in genres*, or select books in the library and use the bulk actions. Topics are free tags.

## Finding things

The search box understands titles, authors, series, ISBN and genres and ignores accents;
<kbd>Ctrl</kbd>+<kbd>K</kbd> jumps to it. Above the library are quick filters; *More filters*
combines any conditions with *all*, *any* and *not*. Save a combination as a **view**.
**Lists** are hand-picked, shared or personal.

Select several books with <kbd>Ctrl</kbd> or <kbd>Shift</kbd> and click (long press on a phone)
to move, tag or change them together.

## The map

Under *Map* create rooms, bookcases and shelves. A bookcase shows its books as spines in
order. Add a photo, straighten it by its corners and mark the shelves. *Where is it?* on a
book's page highlights the book in the drawing and in the photo.

## Reading, loans and wishes

*Start reading* and *Finished* on a book's page record a reading. It can have several people
(read aloud, together), a rating of one to five flowers and an imprecise date. *Reading*
shows a calendar, the covers of a year and a timeline, and offers a link for your calendar app.

*Loans* go both ways: lent and borrowed. You are reminded before and after the due date.
*Wishes* hold what you want to read or buy.

## Notes and quotes

Notes belong to a book. A **personal** note is visible only to you. Photograph a page, mark
the paragraph, and its text goes into the quote.

## Ebooks and audiobooks

*Read* opens an EPUB or PDF, *Listen* an MP3 or M4B. The place, speed and look are remembered
for each person on all devices. Highlights become notes.

Files can also be copied into the `dropin` folder on the server. Clear matches are added by
themselves, uncertain ones wait under *Files*. Books with DRM cannot be opened.

On the disk the files look like this, and the pattern can be changed in the library settings:

```
library/Clara Winterfield/The Lighthouse Letters (2019)/
    The Lighthouse Letters - Clara Winterfield.epub
    cover.jpg
    metadata.json
```

## History and trash

Every change is in *History* and can be undone, including bulk changes and imports. Deleted
records wait in the *Trash*. Only an owner or manager can erase files for good.

## Taking data out

- *Export* above the library: a CSV of the filtered books with the columns you choose, or a
  page to print, as a list or a catalogue with covers.
- Library settings → *Export the whole library*: everything in one ZIP, as JSON and CSV tables with
  images. It can be imported as a new library in any Polica.

## Keyboard

| | |
|---|---|
| <kbd>Ctrl</kbd>+<kbd>K</kbd> | search |
| <kbd>←</kbd> <kbd>→</kbd> | previous and next book on a book's page; pages in the reader |
| <kbd>Ctrl</kbd>+<kbd>A</kbd>, <kbd>Esc</kbd> | select all found books, clear the selection |
| <kbd>J</kbd> <kbd>K</kbd> <kbd>X</kbd> <kbd>A</kbd> <kbd>R</kbd> <kbd>E</kbd> | proposals: next, previous, select, approve, reject, edit |
