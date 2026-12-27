"""WebAuthn: Passkeys anlegen und prüfen."""

import json

import webauthn
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
)

from .config import Settings


def _descriptors(credential_ids):
    return [PublicKeyCredentialDescriptor(id=credential_id) for credential_id in credential_ids]


def registration_options(
    settings: Settings, title: str, username: str, handle: bytes, existing: list[bytes]
) -> tuple[dict, str]:
    """Gibt die Daten für den Browser und die Aufgabe (challenge) zurück."""
    options = webauthn.generate_registration_options(
        rp_id=settings.rp_id,
        rp_name=title,
        user_id=handle,
        user_name=username,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED
        ),
        exclude_credentials=_descriptors(existing),
    )
    return json.loads(webauthn.options_to_json(options)), bytes_to_base64url(options.challenge)


def verify_registration(settings: Settings, credential: dict, challenge: str):
    return webauthn.verify_registration_response(
        credential=credential,
        expected_challenge=base64url_to_bytes(challenge),
        expected_rp_id=settings.rp_id,
        expected_origin=settings.origin,
    )


def authentication_options(settings: Settings, existing: list[bytes]) -> tuple[dict, str]:
    options = webauthn.generate_authentication_options(
        rp_id=settings.rp_id, allow_credentials=_descriptors(existing)
    )
    return json.loads(webauthn.options_to_json(options)), bytes_to_base64url(options.challenge)


def verify_authentication(
    settings: Settings, credential: dict, challenge: str, public_key: bytes, sign_count: int
):
    return webauthn.verify_authentication_response(
        credential=credential,
        expected_challenge=base64url_to_bytes(challenge),
        expected_rp_id=settings.rp_id,
        expected_origin=settings.origin,
        credential_public_key=public_key,
        credential_current_sign_count=sign_count,
    )


def credential_id(credential: dict) -> bytes:
    return base64url_to_bytes(str(credential.get("rawId") or credential.get("id") or ""))
