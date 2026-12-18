import pytest
from django.contrib.auth.models import User
from django.test import override_settings
from django.utils import translation

from siteblog.models import Article, ArticleTranslation, normalize_language

LANGS = [("pl", "Polski"), ("en", "English")]


@pytest.fixture(autouse=True)
def _languages(settings):
    settings.LANGUAGES = LANGS
    settings.LANGUAGE_CODE = "pl"
    settings.USE_I18N = True


def _article(**kwargs):
    data = {
        "title": "Nowość",
        "slug": "nowosc",
        "status": "published",
        "article_body": "treść",
    }
    data.update(kwargs)
    return Article.objects.create(**data)


def _translate(article, **kwargs):
    data = {
        "language": "en",
        "title": "News",
        "slug": "news",
        "article_body": "body",
    }
    data.update(kwargs)
    return ArticleTranslation.objects.create(article=article, **data)


def test_normalize_language():
    assert normalize_language("en-US") == "en"
    assert normalize_language("pt_BR") == "pt"
    assert normalize_language(None) == ""


@pytest.mark.django_db
def test_new_article_defaults_to_project_language():
    article = _article()
    assert article.language == "pl"
    assert article.show_untranslated is True


@pytest.mark.django_db
def test_localized_uses_translation_or_original():
    article = _article()
    _translate(article)
    en = article.localized("en")
    assert (en.title, en.slug, en.language, en.is_translation) == (
        "News",
        "news",
        "en",
        True,
    )
    assert en.article_body.content == "body"
    pl = article.localized("pl")
    assert (pl.title, pl.slug, pl.is_translation) == ("Nowość", "nowosc", False)
    # A language without a translation falls back to the original.
    assert article.localized("de").title == "Nowość"


@pytest.mark.django_db
def test_local_properties_follow_active_language():
    article = _article()
    _translate(article)
    with translation.override("en"):
        assert article.local_title == "News"
        assert article.local_slug == "news"
        assert article.local_body.content == "body"
    with translation.override("pl"):
        assert article.local_title == "Nowość"


@pytest.mark.django_db
def test_visible_in_language():
    both = _article(slug="both")
    only_pl = _article(slug="only-pl", show_untranslated=False)
    only_en = _article(slug="only-en", language="en", show_untranslated=False)
    translated = _article(slug="translated", show_untranslated=False)
    _translate(translated, slug="translated-en")

    def slugs(lang):
        return set(
            Article.objects.visible_in_language(lang).values_list("slug", flat=True)
        )

    assert slugs("pl") == {"both", "only-pl", "translated"}
    assert slugs("en") == {"both", "only-en", "translated"}
    assert slugs("en-us") == slugs("en")
    assert only_pl.is_visible_in_language("en") is False
    assert only_en.is_visible_in_language("en") is True
    assert both.is_visible_in_language("de") is True


@pytest.mark.django_db
@override_settings(
    MIDDLEWARE=[
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.locale.LocaleMiddleware",
        "django.contrib.sites.middleware.CurrentSiteMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
    ]
)
def test_detail_view_in_english(client, settings):
    article = _article()
    _translate(article)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    response = client.get("/news/")
    assert response.status_code == 200
    assert b"News" in response.content
    assert b'lang="en"' in response.content

    # The Polish slug in the English version redirects to the English one.
    response = client.get("/nowosc/")
    assert response.status_code == 302
    assert response["Location"] == "/news/"
    assert article.get_absolute_url("en") == "/news/"
    assert article.get_absolute_url("pl") == "/nowosc/"


@pytest.mark.django_db
@override_settings(
    MIDDLEWARE=[
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.locale.LocaleMiddleware",
        "django.contrib.sites.middleware.CurrentSiteMiddleware",
    ]
)
def test_detail_view_hides_untranslated_article(client, settings):
    _article(show_untranslated=False)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    assert client.get("/nowosc/").status_code == 404
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pl"
    assert client.get("/nowosc/").status_code == 200


@pytest.mark.django_db
def test_slug_cannot_clash_between_article_and_translation():
    from django.core.exceptions import ValidationError

    first = _article()
    other = _article(slug="inna")
    translation_obj = ArticleTranslation(
        article=other, language="en", title="X", slug="nowosc", article_body="b"
    )
    with pytest.raises(ValidationError) as exc:
        translation_obj.full_clean()
    assert "slug" in exc.value.error_dict

    _translate(first, slug="news")
    other.slug = "news"
    with pytest.raises(ValidationError) as exc:
        other.full_clean()
    assert "slug" in exc.value.error_dict


@pytest.mark.django_db
def test_translation_language_must_differ_from_article():
    from django.core.exceptions import ValidationError

    article = _article()
    obj = ArticleTranslation(
        article=article, language="pl", title="X", slug="x", article_body="b"
    )
    with pytest.raises(ValidationError) as exc:
        obj.full_clean()
    assert "language" in exc.value.error_dict


@pytest.mark.django_db
def test_admin_saves_article_with_translation(client):
    User.objects.create_superuser("admin", "a@example.com", "pass" + "word")
    client.login(username="admin", password="pass" + "word")
    response = client.get("/admin/siteblog/article/add/")
    assert response.status_code == 200
    assert b"translations-TOTAL_FORMS" in response.content

    data = {
        "title": "Nowość",
        "article_body": "treść",
        "language": "pl",
        "show_untranslated": "on",
        "status": "published",
        "published_on_0": "2026-12-18",
        "published_on_1": "10:00:00",
        "slug": "nowosc",
        "translations-TOTAL_FORMS": "1",
        "translations-INITIAL_FORMS": "0",
        "translations-MIN_NUM_FORMS": "0",
        "translations-MAX_NUM_FORMS": "1000",
        "translations-0-language": "en",
        "translations-0-title": "News",
        "translations-0-slug": "news",
        "translations-0-article_body": "body",
    }
    response = client.post("/admin/siteblog/article/add/", data)
    assert response.status_code == 302, response.content.decode()[:2000]
    article = Article.objects.get(slug="nowosc")
    assert article.translations.get().slug == "news"

    # A translation in the article's own language is rejected.
    data["slug"] = "druga"
    data["title"] = "Druga"
    data["translations-0-language"] = "pl"
    data["translations-0-slug"] = "druga-pl"
    response = client.post("/admin/siteblog/article/add/", data)
    assert response.status_code == 200
    assert not Article.objects.filter(slug="druga").exists()
