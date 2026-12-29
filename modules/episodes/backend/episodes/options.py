"""What the site's code gives episodes (hook 12, decision 0082): the types of
thing an episode may be about, `Options(about=("dishes.dish",))`. Left out,
staff choose among everything the modules on offer through `kernel.refs`;
`about=()` means an episode is about nothing, and the admin doesn't ask.
"""

from __future__ import annotations

from dataclasses import dataclass

from kernel import refs, site_options


@dataclass(frozen=True)
class Options:
    """The types an episode may be about, as item references name them; None for any."""

    about: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.about is None:
            return
        if not isinstance(self.about, tuple) or not all(
            isinstance(each, str)
            and len(each) <= refs.MAX_TYPE
            and refs.TYPE.fullmatch(each) is not None
            for each in self.about
        ):
            raise ValueError(
                "episodes' about is a tuple of the types an episode may be about, such as "
                f'("dishes.dish",): not {self.about!r}.'
            )
        if len(set(self.about)) != len(self.about):
            raise ValueError(f"episodes' about names a type twice: {self.about!r}.")


def given() -> Options:
    """The site's options, or the defaults when it gives none."""
    found = site_options("episodes")
    return found if isinstance(found, Options) else Options()
