import json

from django.core.management.base import CommandError

from documents.filling.inspect import HIDDEN_NAME, shown
from documents.filling.package import NotOffice, kind_of
from documents.filling.recipe import RecipeError, prepare
from documents.filling.scan import scan, structure_problems
from documents.filling.validate import numbered_row_problems
from documents.management.fixed_usage import FixedUsageCommand


def _without_name(problem, parts):
    """A problem as scan words it, with the part's name taken out when
    Office did not make that name up."""
    for name in parts:
        if problem.startswith(f"{name}: ") and shown(name) != name:
            return HIDDEN_NAME + problem[len(name):]
    return problem


class Command(FixedUsageCommand):
    help = (
        "Apply a recipe to a real template and write a template with placeholders. "
        "Prints the names of the placeholders and no text of the template."
    )

    USAGE = (
        "Usage: prepare_template <source> <recipe> <output>. "
        "Put each path in quotes if it has spaces."
    )

    def add_arguments(self, parser):
        parser.allow_abbrev = False
        parser.add_argument("source")
        parser.add_argument("recipe")
        parser.add_argument("output")

    def handle(self, *args, source, recipe, output, **options):
        # Every error is reported in fixed words: a traceback could repeat a
        # path, a piece of the template or a value from the recipe.
        try:
            # Before anything is written: the output is read back as this kind.
            kind = kind_of(output)
        except NotOffice as error:
            raise CommandError(str(error)) from None
        try:
            with open(recipe, encoding="utf-8-sig") as handle:
                recipe = json.load(handle)
        except OSError:
            raise CommandError("The recipe could not be opened.") from None
        except (ValueError, RecursionError):
            # Not JSON, or not UTF-8.
            raise CommandError("The recipe is not a JSON file.") from None
        result = {}

        def scan_first(parts):
            # Scanned before the file is written: a file that cannot be
            # scanned is not left behind.
            scanned = scan(kind, parts)
            # The numbered-row rule is the upload's: a template it would
            # refuse is not produced.
            problems = (
                scanned.broken
                + structure_problems(kind, parts, scanned)
                + numbered_row_problems(scanned)
            )
            if problems:
                raise RecipeError(
                    "The prepared file would have these problems, so nothing was written. "
                    + " ".join(_without_name(problem, parts) for problem in problems)
                )
            result["scanned"] = scanned

        try:
            prepare(source, recipe, output, before_writing=scan_first)
            scanned = result["scanned"]
        except (RecipeError, NotOffice) as error:
            raise CommandError(str(error)) from None
        except OSError:
            raise CommandError("The template could not be opened, or the output could not be written.") from None
        except UnicodeDecodeError:
            raise CommandError("A part of this file is not written the way Word and Excel write it.") from None
        except Exception:
            raise CommandError("The template could not be prepared.") from None
        keys = sorted({found.placeholder.key for found in scanned.found})
        self.stdout.write(f"Wrote the template with {len(keys)} different placeholders:")
        for key in keys:
            self.stdout.write(f"  {key}")
        self.stdout.write(
            "Only what the recipe names was changed. This command does not report what else "
            "the file still holds: read it with inspect_template --show-text, and open it in Word or Excel."
        )
