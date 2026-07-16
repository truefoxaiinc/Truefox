import json
from pathlib import Path

from app.main import create_app
from app.platform.configuration import Settings


def main() -> None:
    application = create_app(Settings(APP_ENV="test"))
    output = Path(__file__).parents[3] / "contracts" / "openapi" / "control-plane.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(application.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
