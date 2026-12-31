"""hours: when a place is open, for people and for search engines
(`dev plans/contracts/hours.md`, decision 0162).

`when` works out a day and this minute, `say` puts them in words, `holidays` knows the
US ones, and `service` keeps what staff say. A module that needs to know if the place
is open asks `public`.
"""
