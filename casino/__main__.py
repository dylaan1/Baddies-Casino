from __future__ import annotations

import argparse

from . import terminal
from .floor import run


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="casino", description="Baddie's Casino: the casino floor, where every game starts."
    )
    # What the Baddie's Casino app passes (bin/build-app): it opened this
    # Terminal window just for the casino, so the window closes when the
    # casino does. Left out of --help, since it's not for typing.
    parser.add_argument("--app", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    run()
    if args.app:
        terminal.close_window_after_exit()


if __name__ == "__main__":
    main()
