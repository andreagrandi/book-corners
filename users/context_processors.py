from django.conf import settings
from django.utils.functional import SimpleLazyObject

from users.contributor_agreements import has_current_acceptance

AGREEMENT_NOTICE_HIDDEN_URL_NAMES = {"dashboard", "accept_contributor_agreement"}


def social_auth(request):
    """Expose social auth availability flags to all templates.
    Returns False for each provider when its env vars are missing."""
    return {
        "google_oauth_enabled": settings.GOOGLE_OAUTH_ENABLED,
        "apple_oauth_enabled": settings.APPLE_OAUTH_ENABLED,
    }


def contributor_agreement(request) -> dict[str, object]:
    """Expose whether the site-wide contributor agreement notice should show.
    Stays query-free for anonymous users and lazy for signed-in users."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"show_contributor_agreement_notice": False}

    resolver_match = getattr(request, "resolver_match", None)
    url_name = resolver_match.url_name if resolver_match else None
    if url_name in AGREEMENT_NOTICE_HIDDEN_URL_NAMES:
        return {"show_contributor_agreement_notice": False}

    return {
        "show_contributor_agreement_notice": SimpleLazyObject(
            lambda: not has_current_acceptance(user=user)
        ),
    }
