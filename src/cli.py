"""md2docs CLI — Interface for syncing markdown files with Google Docs."""

import argparse
import sys

from md2docs import cmd_pull, cmd_push, cmd_sync


def main():
    parser = argparse.ArgumentParser(
        prog="md2docs",
        description="Sync local markdown files to/from Google Docs via the Drive API.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # md2docs push
    push_parser = subparsers.add_parser("push", help="Push markdown to Google Docs")
    push_parser.add_argument("file", nargs="?", help="Path to a markdown file")
    push_parser.add_argument("doc_id", nargs="?", help="Google Docs document ID (omit to create new)")
    push_parser.set_defaults(func=cmd_push)

    # md2docs pull
    pull_parser = subparsers.add_parser("pull", help="Pull Google Doc as markdown")
    pull_parser.add_argument("doc_id", nargs="?", help="Google Docs document ID")
    pull_parser.add_argument("file", nargs="?", help="Local file path to write to")
    pull_parser.set_defaults(func=cmd_pull)

    # md2docs sync
    sync_parser = subparsers.add_parser("sync", help="Two-way sync between local files and Google Docs")
    sync_parser.add_argument("file", nargs="?", help="Path to a markdown file")
    sync_parser.add_argument("doc_id", nargs="?", help="Google Docs document ID")
    sync_parser.set_defaults(func=cmd_sync)

    args = parser.parse_args()

    if not args.command:
        # Default behavior: sync all from settings (backward compatible)
        args.file = None
        args.doc_id = None
        cmd_sync(args)
        return

    args.func(args)


def execute_via_cli():
    main()


if __name__ == "__main__":
    main()
