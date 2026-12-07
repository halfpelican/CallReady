"""``python manage.py after_restore --confirm``: sign every phone and browser out after a restore (CallReady S3-4a).

C-02 ("What later tickets pick up", the row for S3-2, S3-4 and S3-5) and C-03 ("What later tickets
carry from this"): every device token is deleted after a database restore. A restored database
carries the tokens and sessions the backup held, and a phone or browser that held one could then
reach the restored server, which may be a different machine (S3-6). A default taken under
Benjamin's go-ahead for S3-4a on 7 December 2026 (C-22) deletes the session rows as well: a session
is a credential too.

One transaction deletes every row of ``device_tokens`` and of ``django_session``. Each phone then
signs in again with the account's password, and each browser signs in again. The phone keeps its
cache when its token is refused (C-02, ruling 8).

**A set made by ``deploy/ops.py backup`` holds neither table's rows:** its dump leaves them out, so
after such a restore both counts are 0. The command still runs, first after the database is
loaded, so that a dump made any other way cannot leave a token or a session live.

**``--confirm`` is required.** Run without it, the command refuses and deletes nothing: it signs
everyone out, which is right only after a restore. ``deploy/ops.py restore`` passes it, with
``--skip-checks``, so that it runs even on a database the start-up checks would refuse.

**What it prints:** the database's name first, then the two counts. No address, token, device name
or session key.
"""

from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.applications.models import DeviceToken


class Command(BaseCommand):
    help = (
        "After a database restore, delete every device token and every session (C-02; CallReady "
        "S3-4a). Refuses without --confirm."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Delete every device token and every session. Only after a restore.",
        )

    def handle(self, *args, **options):
        if not options["confirm"]:
            raise CommandError(
                "This deletes every device token and every session, signing out every phone and "
                "browser. It is the step after a database restore (C-02). Nothing was deleted; run "
                "it again with --confirm after a restore."
            )
        self.stdout.write(f"database: {connection.settings_dict['NAME']}")
        with transaction.atomic():
            _, tokens = DeviceToken.objects.all().delete()
            _, sessions = Session.objects.all().delete()
        self.stdout.write(f"device tokens deleted: {tokens.get(DeviceToken._meta.label, 0)}")
        self.stdout.write(f"sessions deleted: {sessions.get(Session._meta.label, 0)}")
