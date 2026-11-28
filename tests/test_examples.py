import importlib

import pytest
from django.apps import apps
from django.core.management import call_command
from django.db import connection

SCIM_JSON = "application/scim+json"
ENTERPRISE_SCHEMA = "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"


@pytest.mark.django_db
def test_example_server_creates_and_reads_a_user(client):
    """Create a user with the enterprise extension on the example server, and read it back."""
    user_payload = {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User", ENTERPRISE_SCHEMA],
        "userName": "bjensen",
        ENTERPRISE_SCHEMA: {"employeeNumber": "42"},
    }

    response = client.post("/scim/v2/Users", user_payload, content_type=SCIM_JSON)
    assert response.status_code == 201
    user = response.json()
    assert user["userName"] == "bjensen"
    assert user[ENTERPRISE_SCHEMA] == {"employeeNumber": "42"}
    assert user["meta"]["resourceType"] == "User"
    assert user["meta"]["location"].endswith(f"/scim/v2/Users/{user['id']}")

    response = client.get(user["meta"]["location"])
    assert response.status_code == 200
    assert response.json() == user


def test_example_authentication_refuses_clients_without_token(client):
    response = client.get("/protected/scim/v2/Users")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == 'Bearer realm="SCIM"'
    assert response.json()["detail"] == "Missing or invalid token"


def test_example_authentication_accepts_clients_with_a_known_token(client):
    response = client.get(
        "/protected/scim/v2/Users", headers={"Authorization": "Bearer secret"}
    )

    assert response.status_code == 200


def test_example_authentication_refuses_a_token_without_scheme(client):
    response = client.get(
        "/protected/scim/v2/Users", headers={"Authorization": "secret"}
    )

    assert response.status_code == 401


def test_example_authentication_refuses_a_token_of_another_scheme(client):
    response = client.get(
        "/protected/scim/v2/Users", headers={"Authorization": "Basic secret"}
    )

    assert response.status_code == 401


def test_example_authentication_accepts_the_scheme_in_any_case(client):
    """Per RFC 9110 §11.1, the authentication scheme is case-insensitive."""
    response = client.get(
        "/protected/scim/v2/Users", headers={"Authorization": "bearer secret"}
    )

    assert response.status_code == 200


def test_example_authentication_leaves_the_service_provider_config_open(client):
    response = client.get("/protected/scim/v2/ServiceProviderConfig")

    assert response.status_code == 200


def test_example_read_only_service_lets_clients_read(client):
    response = client.get(
        "/read-only/scim/v2/Users", headers={"Authorization": "Bearer secret"}
    )

    assert response.status_code == 200


def test_example_read_only_service_refuses_writes_with_a_scim_error(client):
    response = client.post(
        "/read-only/scim/v2/Users",
        {
            "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
            "userName": "bjensen",
        },
        content_type=SCIM_JSON,
        headers={"Authorization": "Bearer secret"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Read-only access"


def test_example_read_only_service_lets_clients_search_with_a_body(client):
    response = client.post(
        "/read-only/scim/v2/Users/.search",
        {"schemas": ["urn:ietf:params:scim:api:messages:2.0:SearchRequest"]},
        content_type=SCIM_JSON,
        headers={"Authorization": "Bearer secret"},
    )

    assert response.status_code == 200


def test_example_read_only_service_lets_clients_read_one_resource(client):
    """The read is accepted, so the unknown resource gets a 404 rather than a 403."""
    response = client.get(
        "/read-only/scim/v2/Users/unknown", headers={"Authorization": "Bearer secret"}
    )

    assert response.status_code == 404


def test_example_read_only_service_refuses_deletions(client):
    response = client.delete(
        "/read-only/scim/v2/Users/unknown", headers={"Authorization": "Bearer secret"}
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_the_migrations_of_the_example_follow_its_models(settings):
    """The tests create their tables without migrations, so this test checks that the migrations of the example create the tables of its models."""
    settings.MIGRATION_MODULES = {}

    call_command("makemigrations", "examples", "--check", "--dry-run")


@pytest.mark.django_db(transaction=True)
def test_the_example_migration_refuses_a_user_name_in_another_case(client):
    """The constraint the example puts on the users of django.contrib.auth ignores the case of their names, and the 409 does not tell the name."""
    migration = importlib.import_module("examples.migrations.0004_username_key")
    user = {"schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"]}
    with connection.schema_editor() as schema_editor:
        migration.add_username_key(apps, schema_editor)

    try:
        response = client.post(
            "/accounts/scim/v2/Users",
            user | {"userName": "bjensen"},
            content_type=SCIM_JSON,
        )
        assert response.status_code == 201

        response = client.post(
            "/accounts/scim/v2/Users",
            user | {"userName": "BJensen"},
            content_type=SCIM_JSON,
        )
        assert response.status_code == 409
        assert "BJensen" not in response.json()["detail"]
    finally:
        with connection.schema_editor() as schema_editor:
            migration.remove_username_key(apps, schema_editor)
