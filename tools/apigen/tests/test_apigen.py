from pathlib import Path

import pytest
import yaml

from apigen.cli import main
from apigen.descriptor import DescriptorError, load, load_all
from apigen.targets import istio

REPO_ROOT = Path(__file__).resolve().parents[3]
APIS_DIR = REPO_ROOT / "apis"


def _write(tmp_path: Path, data: dict) -> Path:
    api_dir = tmp_path / data["metadata"]["name"]
    api_dir.mkdir(parents=True)
    path = api_dir / "api.yaml"
    path.write_text(yaml.safe_dump(data), "utf-8")
    return path


@pytest.fixture
def orders() -> dict:
    data = yaml.safe_load((APIS_DIR / "orders" / "api.yaml").read_text("utf-8"))
    data["spec"].pop("openapi", None)
    return data


def test_repo_descriptors_are_valid():
    names = [d.name for d in load_all(APIS_DIR)]
    assert "orders" in names


def test_istio_target_generates_route_and_jwt_policies(orders):
    resources = istio.generate(orders)
    kinds = [r["kind"] for r in resources]
    assert kinds == ["HTTPRoute", "RequestAuthentication", "AuthorizationPolicy"]

    route, authn, authz = resources
    assert route["spec"]["parentRefs"] == [{"name": "edge", "namespace": "gateway"}]
    assert route["spec"]["rules"][0]["backendRefs"] == [{"name": "orders", "port": 8080}]

    assert authn["spec"]["selector"] == {"matchLabels": {"app": "orders"}}
    assert authn["spec"]["jwtRules"][0]["audiences"] == ["orders-api"]

    rule = authz["spec"]["rules"][0]
    assert rule["from"][0]["source"]["requestPrincipals"] == ["*"]
    assert rule["when"] == [{"key": "request.auth.claims[azp]", "values": ["orders-client"]}]
    assert all(r["metadata"]["labels"]["apim.poc/api"] == "orders" for r in resources)


def test_without_allowed_clients_any_valid_token_is_accepted(orders):
    del orders["spec"]["policies"][0]["config"]["allowedClients"]
    authz = istio.generate(orders)[2]
    assert "when" not in authz["spec"]["rules"][0]


def test_unknown_policy_type_is_rejected(tmp_path, orders):
    orders["spec"]["policies"].append({"type": "magic", "config": {}})
    with pytest.raises(DescriptorError, match="policies/1/type"):
        load(_write(tmp_path, orders))


def test_missing_backend_is_rejected(tmp_path, orders):
    del orders["spec"]["backend"]
    with pytest.raises(DescriptorError, match="backend"):
        load(_write(tmp_path, orders))


def test_unknown_field_is_rejected(tmp_path, orders):
    orders["spec"]["exposure"]["timeoutMs"] = 3000
    with pytest.raises(DescriptorError, match="timeoutMs"):
        load(_write(tmp_path, orders))


def test_duplicate_api_names_are_rejected(tmp_path, orders):
    _write(tmp_path, orders)
    other = tmp_path / "copy"
    other.mkdir()
    (other / "api.yaml").write_text(yaml.safe_dump(orders), "utf-8")
    with pytest.raises(DescriptorError, match="double"):
        load_all(tmp_path)


def test_cli_generate_writes_one_file_per_api(tmp_path):
    assert main(["generate", str(APIS_DIR), "--out", str(tmp_path)]) == 0
    out = tmp_path / "istio" / "orders.yaml"
    kinds = [d["kind"] for d in yaml.safe_load_all(out.read_text("utf-8"))]
    assert kinds == ["HTTPRoute", "RequestAuthentication", "AuthorizationPolicy"]


def test_cli_returns_error_code_on_invalid_descriptor(tmp_path, orders, capsys):
    del orders["metadata"]["owner"]
    _write(tmp_path, orders)
    assert main(["validate", str(tmp_path)]) == 1
    assert "owner" in capsys.readouterr().err
