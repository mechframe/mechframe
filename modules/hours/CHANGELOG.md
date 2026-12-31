# Changelog: hours

## 0.1.0

The first version (`dev plans/contracts/hours.md`, decision 0162).

- `/hours`: whether the place is open now and until when, the holidays and other days coming up, the week, and where it is. Search engines get the same as a `LocalBusiness`.
- `/admin/hours`: a switch for closed today that ends by itself at midnight, the week with its breaks and nights past midnight, days that aren't like it, and the place.
- US holidays are asked about on the Dashboard two weeks ahead, when the place would be open that day.
- `OpenNow`, `OpeningHours` and `useHours` for a site's own pages; `hours.public` for other modules.
- It requires the kernel `^0.1.0-dev.33`.
