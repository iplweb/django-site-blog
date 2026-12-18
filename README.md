# django-site-blog

[![Tests](https://github.com/iplweb/django-site-blog/actions/workflows/tests.yml/badge.svg)](https://github.com/iplweb/django-site-blog/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue)](https://github.com/iplweb/django-site-blog)
[![Django](https://img.shields.io/badge/django-5.2%20LTS%20%7C%206.0%20%7C%206.1-0c4b33)](https://github.com/iplweb/django-site-blog)
[![License](https://img.shields.io/github/license/iplweb/django-site-blog)](LICENSE)

Small Django blog / news app with multi-site support
(`django.contrib.sites`).

Lets editors restrict an article to one or more `Site` objects, or
leave the assignment empty so the article appears on every site that
runs the same Django project.

## Why?

Many Django projects host multiple sites — a corporate front page, a
research portal, project subsites — from a single codebase using
`django.contrib.sites`. Most blog/news apps either ignore that scenario
or expect a separate deployment per site.

`django-site-blog` keeps one article store and lets editors say, per
article, whether it should appear on _every_ site (the default) or be
restricted to a chosen subset. One schema, one query, no middleware
gymnastics.

## Features

- Per-article site assignment via M2M to `django.contrib.sites.models.Site`.
- "Empty M2M = visible everywhere" default — restrict only when you need to.
- `draft`/`published` status via `model_utils.StatusModel`; admin-aware
  `get_absolute_url` so drafts link back into the admin.
- Split-marker excerpts via `model_utils.SplitField`
  (marker configurable through the `SPLIT_MARKER` setting).
- Multi-site-aware `ArticleDetailView` (slug-based, resolves the active
  site via `django.contrib.sites.shortcuts.get_current_site(request)` —
  honors `CurrentSiteMiddleware` for per-Host deployments and falls back
  to `settings.SITE_ID` for single-site projects).
- `Article.on_site` `CurrentSiteManager` for pure
  "current-site only" semantics when the empty-equals-all default isn't
  what you want.
- Per-article language support: the article is written in one language
  (`Article.language`), with optional translations (title, slug, body) into
  other languages and a per-article switch whether to show the original in
  languages it is not translated into.
- Polish translation included; rest of the UI is `gettext_lazy`-ready.
- Admin with `filter_horizontal`, `list_filter`, slug prepopulation.

## Supported versions

### Django × Python

| Django  | 3.10 | 3.11 | 3.12 | 3.13 | 3.14 | Status                                  |
|---------|------|------|------|------|------|-----------------------------------------|
| 5.2 LTS | ✓    | ✓    | ✓    | ✓    | ✓    | Active LTS (extended support Apr 2028)  |
| 6.0     | —    | —    | ✓    | ✓    | ✓    | Mainstream Aug 2026, extended Apr 2027  |
| 6.1     | —    | —    | ✓    | ✓    | ✓    | Latest feature release (Python >= 3.12) |

Verified against the CI matrix in
[`.github/workflows/tests.yml`](.github/workflows/tests.yml). Also
requires [django-model-utils](https://pypi.org/project/django-model-utils/)
`>=5,<6` (for `SplitField`, `TimeStampedModel`, `StatusModel`). The 5.x
release changed how `SplitField` auto-injects its `_article_body_excerpt`
column at runtime; the shipped `0001_initial` migration uses
`SeparateDatabaseAndState` to keep the migration **state** and the
**database** in sync without emitting the column twice on a fresh
`migrate`.

## Installation

```bash
uv add django-site-blog
```

or with pip:

```bash
pip install django-site-blog
```

Add the app and `django.contrib.sites` to `INSTALLED_APPS`:

```python
INSTALLED_APPS = [
    # ...
    "django.contrib.sites",
    "siteblog",
]

SITE_ID = 1  # required by django.contrib.sites
```

Include the URLs in your project's `urls.py`:

```python
urlpatterns = [
    # ...
    path("articles/", include("siteblog.urls")),
]
```

Run migrations:

```bash
python manage.py migrate
```

## How site assignment works

Each `Article` has a `sites` M2M to `django.contrib.sites.models.Site`.

- **Empty M2M** → article visible on every site (the default).
- **One or more sites set** → article only visible on the listed sites.

The included `ArticleDetailView` resolves the active site via
`django.contrib.sites.shortcuts.get_current_site(request)` and then runs
the inverted-default query through the chainable `ArticleQuerySet`:

```python
from django.contrib.sites.shortcuts import get_current_site

site = get_current_site(request)
Article.objects.published().visible_on_site(site)
```

`get_current_site()` honors `request.site` set by `CurrentSiteMiddleware`
(per-Host multi-site deployments) and transparently falls back to
`settings.SITE_ID` for single-site projects — so the same view works in
both modes without configuration. `visible_on_site()` accepts either a
`Site` instance or its primary key.

For list / feed views in your own project, prefer this method over
`Article.on_site` — the latter is a plain `CurrentSiteManager` and treats
empty-M2M articles as invisible everywhere, which silently drops your
"visible on every site" default.

## Languages and translations

Every article is written in one language — `Article.language`, defaulting
to the primary subtag of `settings.LANGUAGE_CODE`. In the admin the
"Article translations" inline adds a version in another language from
`settings.LANGUAGES`: its own title, **its own slug** and its own body
(split marker works the same way).

`Article.show_untranslated` (default `True`) decides what happens in a
language the article is not translated into:

| `language` | translation | `show_untranslated` | shown in PL | shown in EN |
|------------|-------------|---------------------|-------------|-------------|
| `pl`       | —           | `True`              | Polish      | Polish      |
| `pl`       | `en`        | any                 | Polish      | English     |
| `pl`       | —           | `False`             | Polish      | hidden      |
| `en`       | —           | `False`             | hidden      | English     |

Language codes are compared by their primary subtag (`en-us` == `en`).

API:

- `Article.objects.visible_in_language(lang=None)` — articles to show in
  `lang` (default: the active language). Chain it with `.published()` and
  `.visible_on_site(site)`.
- `Article.objects.with_slug(slug)` — match the article's slug or the slug of
  any of its translations.
- `article.localized(lang=None)` — a `LocalizedArticle` with `title`,
  `slug`, `article_body`, `language` and `is_translation`: the translation
  when there is one, otherwise the original.
- `article.local_title`, `article.local_slug`, `article.local_body` — the
  same for the active language, handy in templates
  (`{{ article.local_body.excerpt|safe }}`).
- `article.get_absolute_url(language=None)` uses the slug of that language.
- `article.is_visible_in_language(lang=None)`.

`ArticleDetailView` filters by the active language (so enable
`LocaleMiddleware` or activate the language yourself) and accepts the slug
of any language version; a slug of a version other than the one shown
redirects (302) to the address in the active language. Prefetch
`translations` when listing many articles.

Slugs are unique across articles and translations together (validated in
`clean()`, so in the admin and any `full_clean()` call).

## Settings

| Setting | Default | Purpose |
|---|---|---|
| `SITE_ID` | — | Required by `django.contrib.sites`. Drives the per-site filtering. |
| `SPLIT_MARKER` | `"<!-- split -->"` | Marker shown in the admin help text for `Article.article_body` to indicate the split-point between excerpt and full article. The actual splitting is performed by `model_utils.fields.SplitField` per its own settings. |

## Templates

The package ships two minimal templates:

- `siteblog/article_detail.html` — uses `{% extends "siteblog/base.html" %}`.
- `siteblog/base.html` — a bare HTML skeleton; override it in your
  project by placing a `siteblog/base.html` ahead of the package's
  in your `TEMPLATES` `DIRS`.

## Security — trust boundary on `article_body`

`siteblog/article_detail.html` renders `article.article_body.content`
through Django's `|safe` filter, so HTML written by editors is emitted
verbatim. This is deliberate — the field is intended for authoring
formatted content (`<strong>`, `<h2>`, `<a>`, `<blockquote>`, etc.) —
**but it makes the admin a trusted authoring surface.**

If everyone with `change_article` permission is trusted to author HTML
(the default Django-admin assumption), no extra work is required. If
that is not the case in your deployment, either:

- sanitize on save (e.g. a `clean_article_body` that runs
  [`bleach`](https://pypi.org/project/bleach/) over the value), or
- override `siteblog/article_detail.html` in your project and drop
  `|safe` (renders the raw markup as text).

The same caveat applies to any list / excerpt view you build on top of
`article_body.excerpt`.

## Example / demo project

The repository ships with a runnable demo at [`example/`](./example/)
that wires `siteblog` together with four `django.contrib.sites` rows
(`example.com`, `mac-mini`, `localhost`, `127.0.0.1`) so you can see
per-host filtering in action from a single dev server. The seeded
articles use the `<!-- split -->` marker, so the homepage shows just
the excerpt with a "Read more →" link, while the detail page renders
the full body with `<strong>` / `<em>` / `<h2>` / lists / blockquotes /
`<code>` to illustrate the package's `|safe` rendering path.

Quick start:

```bash
cd example
DJANGO_SETTINGS_MODULE=example_project.settings uv run python manage.py migrate
DJANGO_SETTINGS_MODULE=example_project.settings uv run python manage.py seed_demo
DJANGO_SETTINGS_MODULE=example_project.settings uv run python manage.py createsuperuser
DJANGO_SETTINGS_MODULE=example_project.settings uv run python manage.py runserver
```

Then visit <http://localhost:8000/>. The header shows a **"Sign in to
admin"** link pointing at `/admin/login/`, which switches to **"Admin
(username)"** once you sign in.

### Optional: TinyMCE rich text editor in the admin

The package ships with a plain `<textarea>` for `article_body`. The
example project can swap that for a [TinyMCE](https://www.tiny.cloud/)
editor via the `rich-editor` extras dependency:

```bash
# from the repository root:
uv sync --extra rich-editor                   # installs django-tinymce

cd example
RICH_EDITOR=1 DJANGO_SETTINGS_MODULE=example_project.settings \
    uv run python manage.py runserver
```

When `RICH_EDITOR=1` is set, the example's `settings.py` adds
`tinymce` to `INSTALLED_APPS`, the URLconf mounts `tinymce.urls`, and
`example_project/admin.py` (auto-loaded by Django's admin
autodiscover) unregisters the package's `ArticleAdmin` and
re-registers it with a TinyMCE widget on `article_body`. The model,
migrations, and public view are unchanged — only the admin form
widget differs, so the rich editor is purely a demo-side overlay you
can opt into in your own project.

If `RICH_EDITOR=1` is set but `django-tinymce` is missing,
`settings.py` raises a clear `ImproperlyConfigured` at startup with
the exact install command, instead of a `ModuleNotFoundError` from
deep in Django's app registry.

See [`example/README.md`](./example/README.md) for the multi-host
testing recipe (`/etc/hosts` vs. `curl --resolve`) and a full
breakdown of which articles are visible on which hostnames.

## Development

```bash
git clone https://github.com/iplweb/django-site-blog.git
cd django-site-blog
uv sync --all-extras --all-groups
DJANGO_SETTINGS_MODULE=tests.settings uv run pytest
```

Dependency layout: the user-facing `rich-editor` opt-in lives under
`[project.optional-dependencies]` (published in PyPI metadata), while
the local-only tooling (`pre-commit`, `ruff`, `pytest`, `pytest-django`)
is declared under PEP 735 `[dependency-groups]` so it never reaches
published metadata. CI installs them targeted (`uv sync --group test`
for the matrix, `uv sync --group dev` for lint).

`pre-commit install` to wire ruff + pyupgrade + django-upgrade.

## License

MIT — see [LICENSE](./LICENSE).
