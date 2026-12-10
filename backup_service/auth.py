"""Google OAuth: a one-time browser login, then a saved refresh token.

`run_auth_flow` runs once on your laptop and writes token.json.
`load_credentials` runs on every backup (also inside Kubernetes) and
refreshes the short-lived access token in memory, so token.json can be
mounted read-only.
"""

from __future__ import annotations

from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# drive.file = only files this app created. It can't see the rest of your Drive.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]


class AuthError(RuntimeError):
    """Login is missing or no longer valid; the fix is to run `auth` again."""


def run_auth_flow(credentials_path: Path, token_path: Path) -> None:
    if not credentials_path.is_file():
        raise AuthError(
            f"OAuth client file not found: {credentials_path} "
            "(download it from Google Cloud → Google Auth Platform → Clients)"
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    # prompt=consent makes Google always return a refresh token, even on re-login.
    creds = flow.run_local_server(port=0, prompt="consent")
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.touch(mode=0o600, exist_ok=True)
    token_path.chmod(0o600)  # owner-only: the token grants access to your Drive
    token_path.write_text(creds.to_json())


def load_credentials(token_path: Path) -> Credentials:
    if not token_path.is_file():
        raise AuthError(f"token not found: {token_path}. Run `backup-service auth` first")
    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds.valid:
        if not creds.refresh_token:
            raise AuthError("token has no refresh token. Run `backup-service auth` again")
        try:
            creds.refresh(Request())
        except RefreshError as exc:
            raise AuthError(
                f"token refresh failed ({exc}). Run `backup-service auth` again"
            ) from exc
    return creds
