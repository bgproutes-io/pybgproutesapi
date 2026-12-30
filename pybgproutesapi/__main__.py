"""Delegate OAuth commands to the optional shared CLI."""

from .oauth import OAUTH_INSTALL_HINT, get_session


def main():
    if get_session is None:
        raise SystemExit(OAUTH_INSTALL_HINT)

    from bgproutes_auth.__main__ import main as auth_main

    return auth_main()


if __name__ == "__main__":
    raise SystemExit(main())
