from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.widgets import Textarea
from django.utils.translation import gettext_lazy as _

from .models import Article, ArticleTranslation, language_choices, normalize_language

SmallerTextarea = Textarea(attrs={"cols": 75, "rows": 2})
BiggerTextarea = Textarea(attrs={"cols": 75, "rows": 18})


def _language_field(**kwargs):
    # Choices come from ``settings.LANGUAGES`` at form time, so the model
    # field (and its migration) does not depend on the project's settings.
    return forms.TypedChoiceField(
        label=_("Language"),
        choices=language_choices,
        coerce=normalize_language,
        **kwargs,
    )


class ArticleForm(forms.ModelForm):
    language = _language_field(
        help_text=_("Language of the title and the body above."),
    )

    class Meta:
        fields = [
            "title",
            "article_body",
            "language",
            "show_untranslated",
            "status",
            "published_on",
            "slug",
            "sites",
        ]
        model = Article
        widgets = {"title": SmallerTextarea, "article_body": BiggerTextarea}


class ArticleTranslationForm(forms.ModelForm):
    language = _language_field()

    class Meta:
        fields = ["language", "title", "slug", "article_body"]
        model = ArticleTranslation
        widgets = {"title": SmallerTextarea, "article_body": BiggerTextarea}


class ArticleTranslationFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        article_language = normalize_language(self.instance.language)
        seen = set()
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data:
                continue
            if form.cleaned_data.get("DELETE"):
                continue
            lang = form.cleaned_data.get("language")
            if lang == article_language:
                raise ValidationError(
                    _(
                        "A translation cannot use the article's own language "
                        "(%(language)s)."
                    ),
                    params={"language": lang},
                )
            if lang in seen:
                raise ValidationError(
                    _("Only one translation per language (%(language)s)."),
                    params={"language": lang},
                )
            seen.add(lang)


class ArticleTranslationInline(admin.StackedInline):
    model = ArticleTranslation
    form = ArticleTranslationForm
    formset = ArticleTranslationFormSet
    extra = 0
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    search_fields = ["title", "article_body", "translations__title"]
    list_display = ["title", "language", "status", "created", "published_on"]
    list_filter = ["status", "language", "sites"]
    filter_horizontal = ("sites",)
    form = ArticleForm
    inlines = [ArticleTranslationInline]
    prepopulated_fields = {"slug": ("title",)}
