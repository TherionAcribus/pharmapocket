from django.urls import path

from .views import (
    DailyDoseView,
    SRSRetentionView,
    ProgressImportView,
    ProgressListView,
    ProgressUpsertView,
    SRSCountsView,
    SRSNextView,
    SRSReviewView,
    SRSStreakView,
)

urlpatterns = [
    path("progress/", ProgressListView.as_view(), name="progress-list"),
    path("progress/import/", ProgressImportView.as_view(), name="progress-import"),
    path("progress/<int:lesson_id>/", ProgressUpsertView.as_view(), name="progress-upsert"),
    path("srs/counts/", SRSCountsView.as_view(), name="srs-counts"),
    path("srs/next/", SRSNextView.as_view(), name="srs-next"),
    path("srs/review/", SRSReviewView.as_view(), name="srs-review"),
    path("srs/streak/", SRSStreakView.as_view(), name="srs-streak"),
    path("dose/", DailyDoseView.as_view(), name="daily-dose"),
    path("srs/retention/", SRSRetentionView.as_view(), name="srs-retention"),
]
