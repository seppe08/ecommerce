"""
Security middleware for AuraStore.
Applies defense-in-depth HTTP response headers including Content-Security-Policy (CSP),
Referrer-Policy, and Permissions-Policy.
"""

import secrets

from django.conf import settings


class SecurityHeadersMiddleware:
    """
    Middleware that attaches modern defense-in-depth security headers
    to every outgoing HTTP response:
    - Content-Security-Policy (CSP) with per-request script nonce
    - Referrer-Policy: strict-origin-when-cross-origin
    - Permissions-Policy
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.custom_csp = getattr(settings, "CONTENT_SECURITY_POLICY", None)
        self.referrer_policy = getattr(
            settings,
            "REFERRER_POLICY",
            "strict-origin-when-cross-origin",
        )
        self.permissions_policy = getattr(
            settings,
            "PERMISSIONS_POLICY",
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        )

    def _build_csp(self, nonce):
        if self.custom_csp is not None:
            return self.custom_csp
        return (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )

    def __call__(self, request):
        nonce = secrets.token_urlsafe(16)
        request.csp_nonce = nonce

        response = self.get_response(request)

        if "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = self._build_csp(nonce)

        if "Referrer-Policy" not in response:
            response["Referrer-Policy"] = self.referrer_policy

        if "Permissions-Policy" not in response:
            response["Permissions-Policy"] = self.permissions_policy

        return response
