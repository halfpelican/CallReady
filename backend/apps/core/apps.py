from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        # Importing the module registers the hosted configuration's check under the ``hosted``
        # tag (CallReady S3-2a), as AiConfig.ready() registers the ``ai`` checks.
        from apps.core import checks  # noqa: F401
