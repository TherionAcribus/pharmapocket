from content.public_views import TagListView, TaxonomyResolveView, TaxonomyTreeView
from django.urls import include, path
from learning.views import MicroArticleReadStateView

urlpatterns = [
    path("auth/", include("users.urls")),
    path("taxonomies/<str:taxonomy>/tree/", TaxonomyTreeView.as_view(), name="taxonomy-tree"),
    path(
        "taxonomies/<str:taxonomy>/resolve/",
        TaxonomyResolveView.as_view(),
        name="taxonomy-resolve",
    ),
    path("tags/", TagListView.as_view(), name="tag-list"),
    # Vue dans learning (projection de la progression), mais chemin public historique conservé.
    path("content/read-state/", MicroArticleReadStateView.as_view(), name="microarticle-read-state"),
    path("content/", include("content.urls")),
    path("learning/", include("learning.urls")),
]
