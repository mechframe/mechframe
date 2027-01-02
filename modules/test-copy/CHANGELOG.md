# Changelog: test-copy

## 0.1.0

The first version (`dev plans/contracts/test-copy.md`, decision 0168).

- `python -m test_copy make --into <DATABASE_URL> --owner <email>`, run where the live site runs: a copy of its database with the content real and the people made up, in an empty database of its own.
- Everyone is made up on the live site's own server, before anything leaves it, by what each module says of its own tables (hook 21).
- It ends with what's left for a person to do, which tables came along empty, and where the site's own words still hold a real person's address.
- It requires the kernel `^0.1.0-dev.39`, which keeps a copy's mail, its live payments and the live site's files as they should be, and `backups` `^0.1.4`.
