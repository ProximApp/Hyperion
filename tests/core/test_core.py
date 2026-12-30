import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture


def test_get_information(client: TestClient) -> None:
    response = client.get(
        "/information",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ready"] is True


def test_get_privacy(client: TestClient) -> None:
    response = client.get(
        "/privacy",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_terms_and_conditions(client: TestClient) -> None:
    response = client.get(
        "/terms-and-conditions",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_mypayment_tos(client: TestClient) -> None:
    response = client.get(
        "/mypayment-terms-of-service",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_support(client: TestClient) -> None:
    response = client.get(
        "/support",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_security_txt(client: TestClient) -> None:
    response = client.get(
        "/security.txt",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_wellknown_security_txt(client: TestClient) -> None:
    response = client.get(
        "/.well-known/security.txt",
    )
    assert response.status_code == 200
    assert "{" not in response.text  # Ensure no placeholders are present
    assert "}" not in response.text


def test_get_favicon(client: TestClient) -> None:
    response = client.get(
        "/favicon.ico",
    )
    assert response.status_code == 200


def test_cors_authorized_origin(client: TestClient) -> None:
    origin = "https://test-authorized-origin.com"
    headers = {
        "Access-Control-Request-Method": "GET",
        "origin": origin,
    }
    response = client.get("/information", headers=headers)
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_unauthorized_origin(client: TestClient) -> None:
    origin = "https://test-UNauthorized-origin.com"
    headers = {
        "Access-Control-Request-Method": "GET",
        "origin": origin,
    }
    response = client.get("/information", headers=headers)
    # The origin should not be in the response as it is not authorized. We will check `None != origin`
    assert response.headers.get("access-control-allow-origin", None) != origin


AUTHORIZED_ORIGIN = "https://test-authorized-origin.com"


def test_unexpected_error(client: TestClient, mocker: MockerFixture) -> None:
    mocker.patch(
        "app.core.core_endpoints.endpoints_core.schemas_core.CoreInformation",
        side_effect=ValueError("A private detail"),
    )

    response = TestClient(client.app, raise_server_exceptions=False).get(
        "/information",
        headers={"Origin": AUTHORIZED_ORIGIN},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    # Without this header, browsers hide the response from the client
    assert response.headers["access-control-allow-origin"] == AUTHORIZED_ORIGIN

    # The exception should still be raised for the server to log it
    with pytest.raises(ValueError, match="A private detail"):
        client.get("/information")


def test_unexpected_error_from_unauthorized_origin(
    client: TestClient,
    mocker: MockerFixture,
) -> None:
    mocker.patch(
        "app.core.core_endpoints.endpoints_core.schemas_core.CoreInformation",
        side_effect=ValueError,
    )

    response = TestClient(client.app, raise_server_exceptions=False).get(
        "/information",
        headers={"Origin": "https://example.com"},
    )

    assert response.status_code == 500
    assert "access-control-allow-origin" not in response.headers


def test_expected_error_is_unchanged(client: TestClient) -> None:
    response = client.get("/not-a-path", headers={"Origin": AUTHORIZED_ORIGIN})

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
    assert response.headers["access-control-allow-origin"] == AUTHORIZED_ORIGIN
