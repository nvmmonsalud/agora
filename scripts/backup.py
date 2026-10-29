"""Backup CLI. Exit codes are the interface: 0 on success, 2 on any refusal.

The contract in docs/milestones/2026-10-29-backup-restore.md requires one human-readable line
and nothing written on refusal, so this wrapper does no work of its own: every decision lives in
agora.backup, which raises BackupError.
"""

import argparse
import sys

from agora.backup import BackupError, create_backup, restore_backup, verify_backup


def _parser():
    parser = argparse.ArgumentParser(
        prog="backup", description="Create, verify and restore an Agora database archive."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create", help="snapshot a database into an archive directory")
    create.add_argument("--db", required=True, help="source database file")
    create.add_argument("--out", required=True, help="archive directory to create")

    verify = commands.add_parser("verify", help="refuse an incomplete or altered archive")
    verify.add_argument("archive")

    restore = commands.add_parser("restore", help="restore a verified archive to a new path")
    restore.add_argument("archive")
    restore.add_argument("--target", required=True, help="path that must not already exist")
    return parser


def main(argv=None):
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            print(f"created {create_backup(arguments.db, arguments.out)}")
        elif arguments.command == "verify":
            report = verify_backup(arguments.archive)
            print(
                f"verified {arguments.archive}: version={report['version']} "
                f"sessions={report['sessions']}"
            )
        else:
            print(f"restored {restore_backup(arguments.archive, arguments.target)}")
    except BackupError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
