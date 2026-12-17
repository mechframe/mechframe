/**
 * The rules a person's name is held to (decision 0061), where a form asks for
 * one: the Profile page and Create an account. The server cleans what's typed
 * (spaces, the ends), then counts.
 */

/** The column's length, counted after cleaning. */
export const NAME_MAX = 120;

/** What a form says when the server refuses a name. */
export const NAME_REFUSED = "A name is up to 120 characters, on one line.";
