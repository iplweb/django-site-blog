from django.conf import settings
from django.contrib.sites.managers import CurrentSiteManager
from django.contrib.sites.models import Site
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls.base import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _
from model_utils.choices import Choices
from model_utils.fields import SplitField
from model_utils.models import StatusModel, TimeStampedModel

SPLIT_MARKER = getattr(settings, "SPLIT_MARKER", "<!-- split -->")

SPLIT_HELP_TEXT = _(
    'Use the split marker "%s" in case you want to display '
    "the shorter version of the article body"
)


def normalize_language(code):
    """Language codes are compared by their primary subtag: ``en-us`` == ``en``."""
    if not code:
        return ""
    return str(code).replace("_", "-").split("-")[0].lower()


def default_language():
    return normalize_language(settings.LANGUAGE_CODE)


def language_choices():
    seen = {}
    for code, name in getattr(settings, "LANGUAGES", ()):
        seen.setdefault(normalize_language(code), name)
    return list(seen.items())


class ArticleQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status="published")

    def visible_on_site(self, site):
        # Empty `sites` M2M means "visible everywhere"; otherwise the article
        # is restricted to the listed sites. `site` can be a `Site` instance
        # or a primary-key int.
        site_id = getattr(site, "id", site)
        return self.filter(Q(sites__isnull=True) | Q(sites__id=site_id)).distinct()

    def visible_in_language(self, language=None):
        # An article is shown in a language when it is written in it, has a
        # translation into it, or allows showing the original untranslated.
        lang = normalize_language(language or get_language())
        return self.filter(
            Q(language=lang)
            | Q(translations__language=lang)
            | Q(show_untranslated=True)
        ).distinct()

    def with_slug(self, slug):
        # Matches the article's own slug or the slug of any translation.
        return self.filter(Q(slug=slug) | Q(translations__slug=slug)).distinct()


class LocalizedArticle:
    """Article content in one language: the translation or the original."""

    def __init__(self, article, translation=None):
        self.article = article
        self.translation = translation
        source = translation or article
        self.title = source.title
        self.slug = source.slug
        self.article_body = source.article_body
        self.language = translation.language if translation else article.language
        self.is_translation = translation is not None


class Article(TimeStampedModel, StatusModel):
    STATUS = Choices(("draft", _("draft")), ("published", _("published")))

    title = models.TextField(verbose_name=_("Title"))
    article_body = SplitField(
        verbose_name=_("Article body"),
        help_text=SPLIT_HELP_TEXT % escape(SPLIT_MARKER),
    )
    published_on = models.DateTimeField(
        verbose_name=_("Published on"), default=timezone.now
    )
    slug = models.SlugField(unique=True)

    sites = models.ManyToManyField(
        Site,
        blank=True,
        related_name="articles",
        verbose_name=_("Sites"),
        help_text=_(
            "Restrict this article to selected sites. "
            "Leave empty to make it visible on all sites."
        ),
    )

    language = models.CharField(
        verbose_name=_("Language"),
        max_length=15,
        default=default_language,
        help_text=_("Language of the title and the body above."),
    )
    show_untranslated = models.BooleanField(
        verbose_name=_("Show in other languages when not translated"),
        default=True,
        help_text=_(
            "When the site is displayed in a language this article has no "
            "translation for, show the original text. Uncheck to hide the "
            "article in that language."
        ),
    )

    objects = ArticleQuerySet.as_manager()
    on_site = CurrentSiteManager("sites")

    class Meta:
        verbose_name_plural = _("Articles")
        verbose_name = _("Article")
        ordering = ("-published_on", "title")

    def get_absolute_url(self, language=None):
        if self.status != self.STATUS.published:
            return reverse("admin:siteblog_article_change", args=(self.pk,))
        slug = self.localized(language).slug
        return reverse("siteblog:article-detail", args=(slug,))

    def get_translation(self, language=None):
        lang = normalize_language(language or get_language())
        if not lang or lang == normalize_language(self.language):
            return None
        if self.pk is None:
            return None
        # Use the prefetch cache when the caller prefetched translations.
        for translation in self.translations.all():
            if normalize_language(translation.language) == lang:
                return translation
        return None

    def localized(self, language=None):
        """Content in ``language`` (default: the active one), or the original."""
        return LocalizedArticle(self, self.get_translation(language))

    def is_visible_in_language(self, language=None):
        lang = normalize_language(language or get_language())
        return (
            self.show_untranslated
            or lang == normalize_language(self.language)
            or self.get_translation(lang) is not None
        )

    @property
    def local_title(self):
        return self.localized().title

    @property
    def local_slug(self):
        return self.localized().slug

    @property
    def local_body(self):
        return self.localized().article_body

    def clean(self):
        super().clean()
        self.language = normalize_language(self.language)
        if self.slug:
            clash = ArticleTranslation.objects.filter(slug=self.slug)
            if self.pk:
                clash = clash.exclude(article_id=self.pk)
            if clash.exists():
                raise ValidationError(
                    {"slug": _("This slug is already used by an article translation.")}
                )

    def __str__(self):
        return f'Artykuł "{self.title}" - {self.STATUS[self.status]}'


class ArticleTranslation(models.Model):
    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="translations",
        verbose_name=_("Article"),
    )
    language = models.CharField(verbose_name=_("Language"), max_length=15)
    title = models.TextField(verbose_name=_("Title"))
    slug = models.SlugField(
        unique=True,
        help_text=_("Address of the article in this language."),
    )
    article_body = SplitField(
        verbose_name=_("Article body"),
        help_text=SPLIT_HELP_TEXT % escape(SPLIT_MARKER),
    )

    class Meta:
        verbose_name = _("Article translation")
        verbose_name_plural = _("Article translations")
        ordering = ("language",)
        constraints = [
            models.UniqueConstraint(
                fields=["article", "language"],
                name="siteblog_translation_unique_language",
            )
        ]

    def __str__(self):
        return f"{self.title} [{self.language}]"

    def clean(self):
        super().clean()
        self.language = normalize_language(self.language)
        errors = {}
        try:
            article = self.article
        except Article.DoesNotExist:
            article = None
        if article is not None and self.language == normalize_language(
            article.language
        ):
            errors["language"] = _(
                "The translation language must differ from the article language."
            )
        if self.slug:
            clash = Article.objects.filter(slug=self.slug)
            if self.article_id:
                clash = clash.exclude(pk=self.article_id)
            if clash.exists():
                errors["slug"] = _("This slug is already used by another article.")
        if errors:
            raise ValidationError(errors)
