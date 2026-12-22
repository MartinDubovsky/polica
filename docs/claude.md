# Connecting Claude

Polica has a connector (an MCP server) for [Claude](https://claude.ai). Claude can look
through your library and **propose** changes. A manager or the owner approves or rejects each
one in Polica; Claude cannot change the library by itself.

It is optional. Without a connection nothing is sent to Claude. With one, Claude sees what
you ask it to look up: books, places, readings, loans and notes that your account can see,
and the shelf photos you queue. Set `POLICA_MCP_ENABLED: "false"` to turn it off entirely.

## Setting it up

1. Polica must be reachable from the internet at an HTTPS address
   ([installation](installation.md)).
2. In claude.ai open *Settings → Connectors → Add custom connector* and enter
   `https://books.example.org/mcp` with your own address. Polica shows it in *Settings →
   Claude*.
3. Sign in to Polica and choose the library and whether Claude may propose changes.

The connection then works in the Claude mobile and desktop apps too. End it at any time in
Polica: *Settings → Claude → Disconnect*.

## What to ask

- “What do we have by Clara Winterfield, and where is it?”
- “Which books has nobody read yet? Pick three for a rainy weekend.”
- “Add these books” with a photo, a list or a link.

The connector also brings ready-made prompts: *Process new shelf photos*, *Assign genres*,
*Fill in missing data* and *Check duplicates*.

## A photo of a shelf

1. In *Map* open the bookcase and add a photo. Straighten it and mark the shelves: it makes
   the recognition much better.
2. Leave *Send to Claude for processing* on.
3. In Claude run the prompt *Process new shelf photos*.
4. Open *Proposals*. Each book shows its spine cut out of the photo, the reason and how sure
   Claude is. Approve one by one, or everything above a confidence you choose.

## Proposals

A set of proposals shows the values before and after, warns about duplicates and about
records changed in the meantime, and can be edited before approval. A comment on a rejected
proposal is visible to Claude, so it can do better next time. Approved changes are marked in
the history and can be undone. Undecided ones expire after 90 days.
