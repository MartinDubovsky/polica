# Backup and restore

Polica makes a backup every night into `/backups`. It keeps 7 daily, 4 weekly and 12 monthly
ones ([settings](configuration.md#backups)). Put that directory on another disk or a NAS: a
backup on the same disk does not survive the disk.

*Server administration* (account menu) lists the backups. There you can make one now,
download it and **verify** it: Polica unpacks it aside and checks the database and images. If
a backup fails, the administrator sees a notification and gets an email if email is set up.

## What is in it

A ZIP file named `polica-<time>-auto.zip` with `manifest.json`, the database `polica.db`
(SQLite) and `media/` with covers and photos. Not included:

- **ebook and audiobook files**, unless you set `POLICA_BACKUP_INCLUDE_LIBRARY: "true"`.
  They are ordinary files in `library`; any backup program can save them.
- **`data/config/secret.key`**, which decrypts the catalogue keys entered in the app. Leaving
  it out keeps those keys safe if a backup gets lost. Copy the file separately, or enter the
  keys again after a restore.

## Restoring

```sh
docker compose stop polica
cd data
mv polica.db polica.db.old; mv media media.old
rm -f polica.db-wal polica.db-shm
unzip ../backups/polica-20261222T033000Z-auto.zip polica.db 'media/*'
cd ..
docker compose up -d
```

If the backup contains `library/`, unzip that into `library`. A backup from an older version
is upgraded on start. Delete the `.old` files once everything is in order.

## Moving to another server

Stop Polica and copy `data`, `library` and the compose files. Or start with an empty
installation and restore a backup as above.

To move only one library, export it (Library settings → *Export the whole library*) and import it when
creating a new library elsewhere. The export has the shared records and your own personal
ones, but not the history, members or ebook files unless you include them.
