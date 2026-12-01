"""Explicitly capture approved contracts: python -m scripts.capture_contract_baseline --write.

Review fixture diffs before accepting any update. Tests never regenerate fixtures.
Only code/schema definitions are captured, with an isolated temporary SQLite URL;
no application data, OIDC configuration, tokens or personal database are read.
"""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", required=True,
                        help="Replace baseline fixtures after reviewing an approved contract change")
    parser.parse_args()
    with TemporaryDirectory(prefix="control-budget-contracts-") as temporary:
        previous_url = os.environ.get("SUBSCRIPTIONS_DATABASE_URL")
        os.environ["SUBSCRIPTIONS_DATABASE_URL"] = f"sqlite:///{Path(temporary) / 'unused.db'}"
        try:
            from app.bootstrap import create_app
            from tests.contracts.baseline import BASELINES, canonical_json, schema_contract

            app = create_app()
            try:
                BASELINES.mkdir(parents=True, exist_ok=True)
                app.openapi_schema = None
                contracts = {"openapi.json": app.openapi()}
                contracts.update({f"schema-{name}.json": schema_contract(name)
                                  for name in ("sqlite", "postgresql")})
                for name, contract in contracts.items():
                    (BASELINES / name).write_text(canonical_json(contract))
                    print(f"Captured tests/contracts/fixtures/{name}")
            finally:
                app.state.engine.dispose()
        finally:
            if previous_url is None:
                os.environ.pop("SUBSCRIPTIONS_DATABASE_URL", None)
            else:
                os.environ["SUBSCRIPTIONS_DATABASE_URL"] = previous_url


if __name__ == "__main__":
    main()
