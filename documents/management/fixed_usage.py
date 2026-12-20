"""A command whose usage errors never repeat what was typed.

The commands that read a real template take paths, and a path can hold a
person's name."""

import sys

from django.core.management.base import BaseCommand, CommandError


class FixedUsageCommand(BaseCommand):
    USAGE = ""  # one sentence saying how the command is used

    def create_parser(self, prog_name, subcommand, **kwargs):
        parser = super().create_parser(prog_name, subcommand, **kwargs)
        from_command_line = parser.called_from_command_line

        def error(message):
            # The message argparse builds repeats what was typed, which can
            # be part of a file name. Say how the command is used instead.
            if from_command_line:
                sys.stderr.write(self.USAGE + "\n")
                sys.exit(2)
            raise CommandError(self.USAGE)

        parser.error = error
        return parser
