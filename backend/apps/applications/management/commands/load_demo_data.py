"""``python manage.py load_demo_data --owner <email>``: the synthetic demo set into one account (CR-13).

Loads ``demo-data/`` at the repository root into an account that already exists and has never been
used, in one transaction: the applications with their contacts, numbers and status histories, the
job ads and the resume through the platform's ingestion, and each call log as a meeting, every
document and meeting visible to the owner's role only and linked to its application. Prep cards and
match scores are not loaded, and the output says so. Run it only against a database that holds no
real material (``backend/README.md``).

There is no option for another folder: the command loads the repository's own set, which the
fiction-number guards cover (C-13), and is not a general importer. The logic, and every rule it
follows, is ``apps/applications/demo_data.py``; this command parses the options, prints the report,
and turns a refusal into a ``CommandError`` (exit status 1). ``--allow-unindexed`` loads the set
even if the AI provider cannot index an item, reporting each item's status; without it the provider
must answer its health check first, and a load in which an item is not indexed fails and leaves
nothing in the database.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.applications.demo_data import DemoLoadError, load_demo_data


class Command(BaseCommand):
    help = (
        "Load the synthetic demo set from demo-data/ into an existing account that has never been "
        "used (CR-13). Everything is owned by that account and visible to its role only. Only for a "
        "database that holds no real material."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--owner", required=True, metavar="EMAIL",
            help="The address of an existing account that has never been used. The loader never creates one.",
        )
        parser.add_argument(
            "--allow-unindexed", action="store_true",
            help="Load even if a document or meeting could not be indexed, and report each one's status.",
        )

    def handle(self, *args, **options):
        try:
            report = load_demo_data(owner_email=options["owner"], allow_unindexed=options["allow_unindexed"])
        except DemoLoadError as error:
            raise CommandError(f"{error} Nothing was loaded.") from error
        for line in report.lines():
            self.stdout.write(line)
