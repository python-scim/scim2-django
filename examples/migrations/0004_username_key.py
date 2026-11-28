from django.db import migrations
from django.db import models

from scim2_django.storage import ComparisonKey

USERNAME_KEY = models.UniqueConstraint(
    ComparisonKey("username"), name="auth_user_username_comparison_key"
)


def add_username_key(apps, schema_editor):
    schema_editor.add_constraint(apps.get_model("auth", "User"), USERNAME_KEY)


def remove_username_key(apps, schema_editor):
    schema_editor.remove_constraint(apps.get_model("auth", "User"), USERNAME_KEY)


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("examples", "0003_login_key"),
    ]

    operations = [
        migrations.RunPython(add_username_key, remove_username_key),
    ]
