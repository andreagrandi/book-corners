"""Tests for the site-wide contributor agreement notice.

Covers who sees the notice, where it is hidden, and that the context
processor never queries unless the value is used.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.gis.geos import Point
from django.urls import reverse

from libraries.models import Library
from users.context_processors import contributor_agreement
from users.contributor_agreements import (
    CURRENT_CONTRIBUTOR_AGREEMENT_VERSION,
    record_current_acceptance,
)
from users.models import ContributorAgreementAcceptance

User = get_user_model()

NOTICE_ID = 'id="contributor-agreement-site-notice"'


def _accept(*, user) -> None:
    """Record the current agreement acceptance for a user.
    Makes the site-wide notice disappear for that user."""
    record_current_acceptance(
        user=user,
        channel=ContributorAgreementAcceptance.Channel.WEB_EXISTING_USER,
    )


def _create_library() -> Library:
    """Create an approved library for detail page checks.
    Uses no photo because only the base template is under test."""
    return Library.objects.create(
        name="Notice Library",
        location=Point(x=11.25, y=43.77, srid=4326),
        address="Via Notice 1",
        city="Florence",
        country="IT",
        status=Library.Status.APPROVED,
    )


@pytest.fixture
def member(db):
    """Create a signed-in-capable user without an acceptance.
    Represents the legacy accounts the notice targets."""
    return User.objects.create_user(username="member", password="pw")


@pytest.mark.django_db
class TestContributorAgreementNotice:
    """Tests for the notice rendered in the base template.
    Visibility depends on authentication, acceptance and the current page."""

    def test_anonymous_user_sees_no_notice(self, client):
        """Verify anonymous visitors never see the notice.
        They have no account to accept the agreement with."""
        response = client.get(reverse("home"))

        assert NOTICE_ID not in response.content.decode()

    def test_user_without_acceptance_sees_notice_on_home(self, client, member):
        """Verify a user without acceptance sees the notice on the home page.
        The link carries the current path so they return afterwards."""
        client.force_login(member)

        content = client.get(reverse("home")).content.decode()

        assert NOTICE_ID in content
        assert "Review and accept" in content
        assert f'{reverse("accept_contributor_agreement")}?next=/"' in content

    def test_user_without_acceptance_sees_notice_on_library_detail(self, client, member):
        """Verify the notice also shows on the library detail page.
        The next parameter points back at that page."""
        library = _create_library()
        client.force_login(member)
        path = reverse("library_detail", kwargs={"slug": library.slug})

        content = client.get(path).content.decode()

        assert NOTICE_ID in content
        assert f"?next={path}" in content

    def test_notice_hidden_after_accepting(self, client, member):
        """Verify the notice disappears once the agreement is accepted.
        Accepted users should not be nagged on any page."""
        _accept(user=member)
        client.force_login(member)

        assert NOTICE_ID not in client.get(reverse("home")).content.decode()

    def test_dashboard_keeps_own_notice_only(self, client, member):
        """Verify the dashboard shows its own notice, not the site-wide one.
        Avoids two warnings for the same action on one page."""
        client.force_login(member)

        content = client.get(reverse("dashboard")).content.decode()

        assert NOTICE_ID not in content
        assert reverse("accept_contributor_agreement") in content

    def test_accept_page_hides_notice(self, client, member):
        """Verify the accept page does not show the notice.
        The page itself is where the user accepts."""
        client.force_login(member)

        content = client.get(reverse("accept_contributor_agreement")).content.decode()

        assert NOTICE_ID not in content

    def test_next_parameter_returns_user_to_original_page(self, client, member):
        """Verify accepting from the notice link redirects back to the page.
        The accept form carries the next value from the query string."""
        library = _create_library()
        path = reverse("library_detail", kwargs={"slug": library.slug})
        client.force_login(member)
        accept_url = f"{reverse('accept_contributor_agreement')}?next={path}"

        page = client.get(accept_url).content.decode()
        assert f'name="next" value="{path}"' in page

        response = client.post(
            accept_url,
            {
                "next": path,
                "contributor_agreement_version": CURRENT_CONTRIBUTOR_AGREEMENT_VERSION,
                "contributor_agreement_accepted": "on",
            },
        )

        assert response.status_code == 302
        assert response.url == path


@pytest.mark.django_db
class TestContributorAgreementContextProcessor:
    """Tests for the context processor itself.
    Checks query behaviour and the missing resolver match case."""

    def test_anonymous_user_costs_no_queries(self, rf, django_assert_num_queries):
        """Verify the processor runs no query for anonymous users.
        Public pages must stay as cheap as before."""
        request = rf.get("/")
        request.user = AnonymousUser()

        with django_assert_num_queries(0):
            result = contributor_agreement(request)
            assert bool(result["show_contributor_agreement_notice"]) is False

    def test_authenticated_value_is_lazy(self, rf, member, django_assert_num_queries):
        """Verify no query runs until the value is evaluated.
        Pages that do not render the notice stay free of the extra query."""
        request = rf.get("/")
        request.user = member

        with django_assert_num_queries(0):
            result = contributor_agreement(request)

        with django_assert_num_queries(1):
            assert bool(result["show_contributor_agreement_notice"]) is True

    def test_missing_resolver_match_is_handled(self, rf, member):
        """Verify a request without a resolver match does not raise.
        Error pages can render templates before any URL is resolved."""
        request = rf.get("/")
        request.user = member
        request.resolver_match = None

        result = contributor_agreement(request)

        assert bool(result["show_contributor_agreement_notice"]) is True
