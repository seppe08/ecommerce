"""
Shared core utilities for AuraStore.
"""

from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme


def is_ajax_request(request):
    """Return True if the HTTP request expects a JSON/AJAX response."""
    return request.headers.get(
        "x-requested-with"
    ) == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")


def safe_redirect(request, candidate, fallback):
    """
    Redirect to `candidate` only if it is a safe same-origin URL;
    otherwise redirect to `fallback`.
    """
    if candidate and url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(candidate)
    return redirect(fallback)
