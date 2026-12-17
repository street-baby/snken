from django.db import migrations


def seed_environments(apps, schema_editor):
    Environment = apps.get_model("monitor", "Environment")
    defaults = [
        ("dev", "开发环境"),
        ("test", "测试环境"),
        ("prod", "生产环境"),
    ]
    for name, description in defaults:
        Environment.objects.get_or_create(name=name, defaults={"description": description})


def unseed_environments(apps, schema_editor):
    Environment = apps.get_model("monitor", "Environment")
    Environment.objects.filter(name__in=["dev", "test", "prod"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("monitor", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_environments, reverse_code=unseed_environments),
    ]
