# Changelog: review-requests

## 0.1.0

- The first build (`dev plans/contracts/review-requests.md`, decision 0152):
  - one email to each customer staff add, three days after the work was done, with a link to the business's Google reviews and, if the owner wants, one other place and one reminder;
  - nothing goes out until the site's owner switches it on, on the module's own page, and only once there's a link, a postal address and mail that works;
  - customers whose day passed while nothing could go are held for a person to decide, never let go at once; a restored site is switched off and holds everyone;
  - the same words for everybody, with no question before the link; a Yelp link refused;
  - Stop by a link or a mail app's one click, with no sign-in, for good; bounces and spam reports on the same Don't ask list, which outlives the customer's row;
  - at most one ask in 180 days, 50 emails a day, and none at night;
  - Content › Review requests (To ask, Asked, Don't ask, The email) and Settings › Review requests;
  - `public.py`'s `ask`, for a module that knows when work is done.
