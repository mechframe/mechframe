# Changelog

## 0.1.0

- The channels (`dev plans/contracts/community.md`, decision 0085): channels read and posted by scope (everyone, members, roles, a plan's members), messages with replies, threads, @mentions, edits within 15 minutes and deletes; holds for the kernel's filters, a new member's link and repeats; slow mode; announcements on `kernel.content.published` (a blog post when its writer chose "Post to community"); reports to the kernel's queue; notices for replies and mentions; the live socket fanned out by Postgres `LISTEN`/`NOTIFY`, with typing and who's online; Admin › Community › Channels; the server copy; export, erase and the seed.
- The web: the Community page (a visitor's view to VM Website's Community board; the composer, picker, threads, typing, who's online, edit, delete and Report in the kit's look until the boards draw them) and the Channels screen to the AdminChannels board. The site template's Vite proxy carries the socket.
