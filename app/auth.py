"""Temporary compatibility exports; remove after migration in A12."""

from app.shared.http.auth import (
    KeycloakSettings,
    bearer_scheme,
    get_keycloak_settings,
    get_public_auth_config,
    validate_access_token,
    get_current_user,
)

__all__ = ['KeycloakSettings', 'bearer_scheme', 'get_keycloak_settings', 'get_public_auth_config', 'validate_access_token', 'get_current_user']
