from django.contrib.sites.shortcuts import get_current_site
from django.http import Http404
from django.shortcuts import redirect
from django.utils.translation import get_language
from django.views.generic import DetailView

from .models import Article


class ArticleDetailView(DetailView):
    model = Article
    template_name = "siteblog/article_detail.html"
    context_object_name = "article"
    slug_url_kwarg = "slug"

    def get_queryset(self):
        # get_current_site honors request.site (set by CurrentSiteMiddleware
        # from the Host header) and falls back to settings.SITE_ID, so the
        # same view works for single-site and per-host multi-site deployments.
        site = get_current_site(self.request)
        return (
            Article.objects.published()
            .visible_on_site(site)
            .visible_in_language(get_language())
            .prefetch_related("translations")
        )

    def get_object(self, queryset=None):
        if queryset is None:
            queryset = self.get_queryset()
        slug = self.kwargs.get(self.slug_url_kwarg)
        article = queryset.with_slug(slug).first()
        if article is None:
            raise Http404("No article found matching the query")
        return article

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        # A slug of another language version: send the reader to the address
        # of the version shown in the active language.
        localized = self.object.localized()
        if localized.slug != kwargs.get(self.slug_url_kwarg):
            return redirect(self.object.get_absolute_url())
        context = self.get_context_data(object=self.object, localized=localized)
        return self.render_to_response(context)
