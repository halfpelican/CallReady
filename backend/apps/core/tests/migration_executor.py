"""The one way a test moves an app through the migration executor (S3-0b).

The migration tests of ``documents`` and ``accounts`` each had a copy of a helper that targeted every
other app's leaf plus the node. Since ``applications 0004_rename_employee_to_applicant`` (C-18), the
``applications`` leaf depends on ``accounts 0013`` and ``documents 0015``. With that leaf among the
targets, stepping ``accounts`` or ``documents`` forward to a node below what the rename needs makes
Django plan the rename's dependencies forward for the leaf and back again for the node, and it refuses
the mixed plan with ``InvalidMigrationPlan``.

So the node alone is the target, unless it is a leaf of its app. Then every other app's leaf is a
target too, as before, so a test that ends at its app's leaf leaves the whole database migrated, the
rename included, for the tests after it. In between, an app whose migrations were reversed because
they depend on the moved app stays reversed until the test returns to the leaf.

It runs in the ordinary per-test transaction, as the copies it replaces did, and for their reason: the
``django_migrations`` rows and the data roll back when the test ends, and the seeded roles that a
transactional test's flush would wipe are never touched. Since S3-0b's review it asserts that it is
inside that transaction, so a test marked ``transaction=True`` cannot commit a half-applied rename
into the test database.

**What moving an app back below the rename does.** Any move of ``accounts`` below 0013 or of
``documents`` below 0015 reverses the rename first, with its refusals: it refuses if a chunk whose
source exists differs from its source's list, or a row already carries "Employee". So a test that
moves the executor that far writes no such chunk (the conftest ``content_chunk`` fixture is ``[]`` beside
its document's list, so such a test does not request it), and writes role names as the ``roles`` table
holds them at the time (``frozen_role_names.stored_name``).
"""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def migrate_app_to(node):
    """Move ``node``'s app to ``node``, through a fresh executor, because one that has migrated keeps a
    stale view of what is applied.

    Returns the historical app registry for what the database then holds: the state of every applied
    migration, which, between the leaves, is not every other app at its leaf."""
    assert connection.in_atomic_block, (
        "migrate_app_to runs only inside the test's own transaction (pytest.mark.django_db without "
        "transaction=True). Outside one, each migration it applies or reverses commits, so a test that "
        "stops between the leaves, or fails, leaves the test database half-migrated, the role's rename "
        "(applications 0004) included, for every test after it."
    )
    executor = MigrationExecutor(connection)
    leaves = executor.loader.graph.leaf_nodes()
    if node in leaves:
        targets = [leaf for leaf in leaves if leaf[0] != node[0]] + [node]
    else:
        targets = [node]
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(sorted(executor.loader.applied_migrations)).apps
