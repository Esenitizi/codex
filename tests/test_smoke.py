from webapp import app


def test_home_page_status_code() -> None:
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
