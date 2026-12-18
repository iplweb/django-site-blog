import django.db.models.deletion
import model_utils.fields
from django.db import migrations, models

import siteblog.models


def _new_fields():
    # The migration state seen by ``database_operations`` predates these
    # fields, so build them here instead of reading them from the model.
    fields = [
        (
            "language",
            models.CharField(default=siteblog.models.default_language, max_length=15),
        ),
        ("show_untranslated", models.BooleanField(default=True)),
    ]
    for name, field in fields:
        field.set_attributes_from_name(name)
    return fields


def add_article_columns(apps, schema_editor):
    """Add ``language`` and ``show_untranslated`` to ``siteblog_article``.

    On SQLite ``AddField`` rebuilds the whole table from the migration state,
    and ``SplitField`` then injects ``_article_body_excerpt`` a second time
    (``duplicate column name``). SQLite can add these columns in place, so
    there we use plain ``ALTER TABLE``; other databases use the schema editor.
    """
    Article = apps.get_model("siteblog", "Article")
    if schema_editor.connection.vendor == "sqlite":
        table = schema_editor.quote_name(Article._meta.db_table)
        schema_editor.execute(
            f"ALTER TABLE {table} ADD COLUMN "
            f"{schema_editor.quote_name('language')} varchar(15) NOT NULL "
            f"DEFAULT {schema_editor.quote_value(siteblog.models.default_language())}"
        )
        schema_editor.execute(
            f"ALTER TABLE {table} ADD COLUMN "
            f"{schema_editor.quote_name('show_untranslated')} bool NOT NULL DEFAULT 1"
        )
        return
    for name, field in _new_fields():
        schema_editor.add_field(Article, field)


def remove_article_columns(apps, schema_editor):
    Article = apps.get_model("siteblog", "Article")
    if schema_editor.connection.vendor == "sqlite":
        table = schema_editor.quote_name(Article._meta.db_table)
        for name in ("show_untranslated", "language"):
            schema_editor.execute(
                f"ALTER TABLE {table} DROP COLUMN {schema_editor.quote_name(name)}"
            )
        return
    for name, field in reversed(_new_fields()):
        schema_editor.remove_field(Article, field)


class Migration(migrations.Migration):
    dependencies = [
        ("siteblog", "0001_initial"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(add_article_columns, remove_article_columns),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="article",
                    name="language",
                    field=models.CharField(
                        default=siteblog.models.default_language,
                        help_text="Language of the title and the body above.",
                        max_length=15,
                        verbose_name="Language",
                    ),
                ),
                migrations.AddField(
                    model_name="article",
                    name="show_untranslated",
                    field=models.BooleanField(
                        default=True,
                        help_text="When the site is displayed in a language this article has no translation for, show the original text. Uncheck to hide the article in that language.",
                        verbose_name="Show in other languages when not translated",
                    ),
                ),
            ],
        ),
        # SplitField injects ``_article_body_excerpt`` at runtime; only the
        # migration state declares it, so the column is not created twice
        # (same approach as in 0001_initial).
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.CreateModel(
                    name="ArticleTranslation",
                    fields=[
                        (
                            "id",
                            models.BigAutoField(
                                auto_created=True,
                                primary_key=True,
                                serialize=False,
                                verbose_name="ID",
                            ),
                        ),
                        (
                            "language",
                            models.CharField(max_length=15, verbose_name="Language"),
                        ),
                        ("title", models.TextField(verbose_name="Title")),
                        (
                            "slug",
                            models.SlugField(
                                help_text="Address of the article in this language.",
                                unique=True,
                            ),
                        ),
                        (
                            "article_body",
                            model_utils.fields.SplitField(
                                help_text='Use the split marker "&lt;!-- split --&gt;" in case you want to display the shorter version of the article body',
                                verbose_name="Article body",
                            ),
                        ),
                        (
                            "article",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="translations",
                                to="siteblog.article",
                                verbose_name="Article",
                            ),
                        ),
                    ],
                    options={
                        "verbose_name": "Article translation",
                        "verbose_name_plural": "Article translations",
                        "ordering": ("language",),
                        "constraints": [
                            models.UniqueConstraint(
                                fields=("article", "language"),
                                name="siteblog_translation_unique_language",
                            )
                        ],
                    },
                ),
            ],
            state_operations=[
                migrations.CreateModel(
                    name="ArticleTranslation",
                    fields=[
                        (
                            "id",
                            models.BigAutoField(
                                auto_created=True,
                                primary_key=True,
                                serialize=False,
                                verbose_name="ID",
                            ),
                        ),
                        (
                            "language",
                            models.CharField(max_length=15, verbose_name="Language"),
                        ),
                        ("title", models.TextField(verbose_name="Title")),
                        (
                            "slug",
                            models.SlugField(
                                help_text="Address of the article in this language.",
                                unique=True,
                            ),
                        ),
                        (
                            "article_body",
                            model_utils.fields.SplitField(
                                help_text='Use the split marker "&lt;!-- split --&gt;" in case you want to display the shorter version of the article body',
                                verbose_name="Article body",
                            ),
                        ),
                        ("_article_body_excerpt", models.TextField(editable=False)),
                        (
                            "article",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="translations",
                                to="siteblog.article",
                                verbose_name="Article",
                            ),
                        ),
                    ],
                    options={
                        "verbose_name": "Article translation",
                        "verbose_name_plural": "Article translations",
                        "ordering": ("language",),
                        "constraints": [
                            models.UniqueConstraint(
                                fields=("article", "language"),
                                name="siteblog_translation_unique_language",
                            )
                        ],
                    },
                ),
            ],
        ),
    ]
