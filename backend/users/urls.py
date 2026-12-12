from django.urls import path

from .views import AccountView, CsrfView, DeleteAccountView, MeView, PreferencesView

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="auth-csrf"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("preferences/", PreferencesView.as_view(), name="auth-preferences"),
    path("account/", AccountView.as_view(), name="auth-account"),
    path("account/delete/", DeleteAccountView.as_view(), name="auth-account-delete"),
]
