from fastapi.testclient import TestClient

from edgepulse.server import create_app


def test_dashboard_and_assets_are_served(tmp_path):
    with TestClient(create_app(database=tmp_path / "dashboard.sqlite3", demo=False)) as client:
        for path, snippet in (
            ("/", "EdgePulse"),
            ("/app.js", "/api/fleet"),
            ("/style.css", "--"),
        ):
            response = client.get(path)
            assert response.status_code == 200
            assert snippet in response.text
