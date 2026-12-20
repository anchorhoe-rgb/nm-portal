import sys

from django.core.management.base import BaseCommand, CommandError

from documents.filling.inspect import describe
from documents.filling.package import NotOffice


class Command(BaseCommand):
    help = (
        "List a template's parts, tables, text runs, shared strings and cells with the "
        "positions a recipe uses. Shows structure only: lengths and placeholders, no text. "
        "--show-text adds the text, which in an unprepared template is a past student's "
        "data: for the owner's own terminal only, never to be pasted anywhere."
    )

    USAGE = (
        "Usage: inspect_template <path> [--show-text]. "
        "Put the path in quotes if it has spaces."
    )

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

    def add_arguments(self, parser):
        # --show-text must be typed in full: a shortened form turns nothing on.
        parser.allow_abbrev = False
        parser.add_argument("path")
        parser.add_argument(
            "--show-text",
            action="store_true",
            help="Also print the text. Personal data: your own terminal only.",
        )

    def handle(self, *args, path, show_text, **options):
        # A Windows console may use a code page that cannot write Japanese.
        # Write UTF-8 whatever the console is set to.
        stream = getattr(self.stdout, "_out", None)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
        # An error is reported in fixed words: a traceback could repeat the
        # file's name or a piece of what is in it.
        try:
            lines = describe(path, show_text=show_text)
        except NotOffice as error:
            raise CommandError(str(error)) from None
        except OSError:
            raise CommandError("The file could not be opened.") from None
        except UnicodeDecodeError:
            raise CommandError("A part of this file is not written the way Word and Excel write it.") from None
        for line in lines:
            self.stdout.write(line)
