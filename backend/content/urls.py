from django.urls import path

from .views import (
    AdminCardImportView,
    AdminImageUploadView,
    AdminMicroArticleSearchView,
    AdminPackBulkAddView,
    AdminPackDetailView,
    AdminPackListCreateView,
    AdminPackRemoveCardView,
    AdminPackReorderCardsView,
    AdminTaxonomyNodeCreateView,
    AdminThumbOverrideDetailView,
    AdminThumbOverrideListCreateView,
    CardDecksView,
    DeckCardDetailView,
    DeckCardsBulkAddView,
    DeckCardsView,
    DeckDetailView,
    DeckListCreateView,
    DeckSetDefaultView,
    LandingView,
    MicroArticleDetailView,
    MicroArticleListView,
    MicroArticleReadStateView,
    OfficialDeckCopyToUserView,
    OfficialDeckProgressView,
    OfficialDeckStartView,
    SavedMicroArticleDetailView,
    SavedMicroArticleListView,
    SourceSearchView,
    SubjectCardDetailView,
    SubjectCardsReorderView,
    SubjectCardsView,
    SubjectDetailView,
    SubjectListCreateView,
    ThumbOverridesPublicView,
)

urlpatterns = [
    path("landing/", LandingView.as_view(), name="landing"),
    path("microarticles/", MicroArticleListView.as_view(), name="microarticle-list"),
    # use <str:slug> to allow unicode slugs (accents)
    path("microarticles/<str:slug>/", MicroArticleDetailView.as_view(), name="microarticle-detail"),
    # Generated thumb overrides (public read)
    path("thumb-overrides/", ThumbOverridesPublicView.as_view(), name="thumb-overrides"),
    # Admin pack builder (staff only)
    path("admin/packs/", AdminPackListCreateView.as_view(), name="admin-pack-list"),
    path("admin/packs/<int:pack_id>/", AdminPackDetailView.as_view(), name="admin-pack-detail"),
    path(
        "admin/packs/<int:pack_id>/bulk-add/",
        AdminPackBulkAddView.as_view(),
        name="admin-pack-bulk-add",
    ),
    path(
        "admin/packs/<int:pack_id>/cards/reorder/",
        AdminPackReorderCardsView.as_view(),
        name="admin-pack-reorder",
    ),
    path(
        "admin/packs/<int:pack_id>/cards/<int:card_id>/remove/",
        AdminPackRemoveCardView.as_view(),
        name="admin-pack-remove-card",
    ),
    path(
        "admin/microarticles/import/",
        AdminCardImportView.as_view(),
        name="admin-microarticle-import",
    ),
    path(
        "admin/microarticles/search/",
        AdminMicroArticleSearchView.as_view(),
        name="admin-microarticle-search",
    ),
    path(
        "admin/images/upload/",
        AdminImageUploadView.as_view(),
        name="admin-image-upload",
    ),
    path(
        "admin/taxonomies/<str:taxonomy>/nodes/",
        AdminTaxonomyNodeCreateView.as_view(),
        name="admin-taxonomy-node-create",
    ),
    # Admin thumb overrides (staff only)
    path(
        "admin/thumb-overrides/", AdminThumbOverrideListCreateView.as_view(), name="admin-thumb-override-list"
    ),
    path(
        "admin/thumb-overrides/<str:pathology_slug>/",
        AdminThumbOverrideDetailView.as_view(),
        name="admin-thumb-override-detail",
    ),
    path("decks/", DeckListCreateView.as_view(), name="deck-list"),
    path("decks/<int:deck_id>/", DeckDetailView.as_view(), name="deck-detail"),
    path(
        "decks/<int:deck_id>/start/",
        OfficialDeckStartView.as_view(),
        name="official-deck-start",
    ),
    path(
        "decks/<int:deck_id>/progress/",
        OfficialDeckProgressView.as_view(),
        name="official-deck-progress",
    ),
    path(
        "decks/<int:deck_id>/set-default/",
        DeckSetDefaultView.as_view(),
        name="deck-set-default",
    ),
    path("decks/<int:deck_id>/cards/", DeckCardsView.as_view(), name="deck-cards"),
    path(
        "decks/<int:deck_id>/cards/bulk-add/",
        DeckCardsBulkAddView.as_view(),
        name="deck-cards-bulk-add",
    ),
    path(
        "decks/<int:deck_id>/cards/<int:card_id>/",
        DeckCardDetailView.as_view(),
        name="deck-card-detail",
    ),
    path(
        "decks/<int:deck_id>/copy-to-user/",
        OfficialDeckCopyToUserView.as_view(),
        name="official-deck-copy-to-user",
    ),
    path("cards/<int:card_id>/decks/", CardDecksView.as_view(), name="card-decks"),
    path("saved/", SavedMicroArticleListView.as_view(), name="saved-microarticle-list"),
    path(
        "saved/<str:slug>/",
        SavedMicroArticleDetailView.as_view(),
        name="saved-microarticle-detail",
    ),
    path("read-state/", MicroArticleReadStateView.as_view(), name="microarticle-read-state"),
    path("sources/search/", SourceSearchView.as_view(), name="source-search"),
    # Subject API endpoints
    path("subjects/", SubjectListCreateView.as_view(), name="subject-list"),
    path("subjects/<str:slug>/", SubjectDetailView.as_view(), name="subject-detail"),
    path("subjects/<str:slug>/cards/", SubjectCardsView.as_view(), name="subject-cards"),
    path(
        "subjects/<str:slug>/cards/reorder/",
        SubjectCardsReorderView.as_view(),
        name="subject-cards-reorder",
    ),
    path(
        "subjects/<str:slug>/cards/<int:card_id>/",
        SubjectCardDetailView.as_view(),
        name="subject-card-detail",
    ),
]
