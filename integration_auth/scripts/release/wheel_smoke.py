"""Install the built wheel in an isolated environment and smoke-test the public API."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import venv
from pathlib import Path


def main() -> None:
    package_root = Path(__file__).resolve().parents[2]
    wheels = sorted((package_root / "dist").glob("hamresan_integration_auth-*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"expected exactly one built wheel, found {len(wheels)}")

    with tempfile.TemporaryDirectory(prefix="integration-auth-wheel-") as directory:
        environment = Path(directory) / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        subprocess.run(
            [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])],
            check=True,
        )
        subprocess.run(
            [
                str(python),
                "-c",
                (
                    "from integration_auth import IntegrationClientId, Permission; "
                    "assert IntegrationClientId('release-client').value == 'release-client'; "
                    "assert Permission('catalog.read').value == 'catalog.read'; "
                    "import importlib.util; "
                    "assert importlib.util.find_spec('jwt') is None; "
                    "assert importlib.util.find_spec('fastapi') is None"
                ),
            ],
            check=True,
        )

        # Install declared extras from the actual wheel, not an editable checkout.
        subprocess.run(
            [str(python), "-m", "pip", "install", str(wheels[0]) + "[jwt,fastapi]"],
            check=True,
        )
        subprocess.run([str(python), "-m", "pip", "check"], check=True)
        subprocess.run(
            [
                str(python),
                "-c",
                (
                    "from importlib.metadata import version; "
                    "from integration_auth.application import "
                    "IssueMachineAccessTokenService, AuthenticateMachineAccessTokenService; "
                    "from integration_auth.infrastructure.crypto.jwt import "
                    "JwtAccessTokenVerifier; "
                    "from integration_auth.presentation.oauth import OAuthTokenEndpoint; "
                    "from integration_auth.migrations import integration_auth_metadata; "
                    "assert 'integration_auth_oauth_client_credentials' "
                    "in integration_auth_metadata().tables; "
                    "print('Installed wheel version:', version('hamresan-integration-auth'))"
                ),
            ],
            cwd=directory,
            check=True,
        )


if __name__ == "__main__":
    main()
