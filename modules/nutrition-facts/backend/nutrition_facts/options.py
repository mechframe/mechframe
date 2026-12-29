"""What the site's code gives nutrition-facts (hook 12, decision 0082): the
types of thing a panel may be for, `Options(about=("dishes.version",))`. Left
out, staff choose among everything the modules on offer through `kernel.refs`.
"""

from __future__ import annotations

from dataclasses import dataclass

from kernel import refs, site_options


@dataclass(frozen=True)
class Options:
    """The types a panel may be for, as item references name them; None for any."""

    about: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.about is None:
            return
        if (
            not isinstance(self.about, tuple)
            or not self.about
            or not all(
                isinstance(each, str)
                and len(each) <= refs.MAX_TYPE
                and refs.TYPE.fullmatch(each) is not None
                for each in self.about
            )
        ):
            raise ValueError(
                "nutrition-facts' about is a tuple of the types a panel may be for, such as "
                f'("dishes.version",): not {self.about!r}.'
            )
        if len(set(self.about)) != len(self.about):
            raise ValueError(f"nutrition-facts' about names a type twice: {self.about!r}.")


def given() -> Options:
    """The site's options, or the defaults when it gives none."""
    found = site_options("nutrition-facts")
    return found if isinstance(found, Options) else Options()
