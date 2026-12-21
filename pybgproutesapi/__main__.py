"""The bgproutes command is also available as python -m pybgproutesapi."""

import argparse
import os
import sys

from . import oauth
from .utils.errors import OAuthError


def main():
    parser = argparse.ArgumentParser(
        prog="bgproutes", description="Manage your local Data API login."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    login = commands.add_parser("login", help="Sign in and select a historical API key")
    mode = login.add_mutually_exclusive_group()
    mode.add_argument(
        "--device", action="store_true", help="Sign in on a separate device without a callback port"
    )
    mode.add_argument(
        "--no-browser", action="store_true", help="Print the login URL instead of opening it"
    )
    login.add_argument(
        "--port", type=int, default=0, help="Local callback port (default: automatically chosen)"
    )
    commands.add_parser("status", help="Show the local OAuth login status")
    commands.add_parser("logout", help="Revoke the grant and clear the local OAuth login")
    args = parser.parse_args()
    try:
        if args.command == "login":
            if not 0 <= args.port <= 65535:
                parser.error("--port must be between 0 and 65535")
            if args.device and args.port:
                parser.error("--device does not use a callback port")
            oauth.login(open_browser=not args.no_browser, port=args.port, device=args.device)
            print("Signed in to", oauth.api_url())
        elif args.command == "logout":
            oauth.logout()
            print("Signed out of", oauth.api_url())
        else:
            print(f"{oauth.status()} ({oauth.api_url()})")
        if os.getenv("BGP_API_KEY"):
            print("BGP_API_KEY is set and takes precedence over OAuth.", file=sys.stderr)
    except OAuthError as error:
        print(error, file=sys.stderr)
        return 1
    except OSError:
        print("Cannot open the local callback or access the login lock.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
