"""Cible Istio : HTTPRoute (Gateway API) + policies appliquées au sidecar du backend.

Les policies sont attachées au workload (selector) et non à la passerelle :
elles s'appliquent donc aussi bien au trafic nord-sud (via edge) qu'aux appels
est-ouest d'un autre service du mesh. C'est la « passerelle répartie ».
"""

from __future__ import annotations

from collections.abc import Callable

Resource = dict
PolicyHandler = Callable[[dict, dict, dict], list[Resource]]


def _meta(name: str, namespace: str, api_name: str) -> dict:
    return {
        "name": name,
        "namespace": namespace,
        "labels": {
            "app.kubernetes.io/managed-by": "apigen",
            "apim.poc/api": api_name,
        },
    }


def _http_route(api: dict) -> Resource:
    name = api["metadata"]["name"]
    spec = api["spec"]
    exposure, backend = spec["exposure"], spec["backend"]
    return {
        "apiVersion": "gateway.networking.k8s.io/v1",
        "kind": "HTTPRoute",
        "metadata": _meta(name, backend["namespace"], name),
        "spec": {
            "parentRefs": [
                {"name": exposure["gateway"]["name"], "namespace": exposure["gateway"]["namespace"]}
            ],
            "hostnames": list(exposure["hostnames"]),
            "rules": [
                {
                    "matches": [{"path": {"type": "PathPrefix", "value": exposure["basePath"]}}],
                    "backendRefs": [{"name": backend["service"], "port": backend["port"]}],
                }
            ],
        },
    }


def _jwt(api: dict, config: dict, _policy: dict) -> list[Resource]:
    name = api["metadata"]["name"]
    backend = api["spec"]["backend"]
    selector = {"matchLabels": dict(backend["workloadLabels"])}

    rule: dict = {
        "issuer": config["issuer"],
        "audiences": list(config["audiences"]),
        "forwardOriginalToken": True,
        # Le service voit qui l'appelle sans décoder le token lui-même.
        "outputClaimToHeaders": [{"header": "x-client-id", "claim": "azp"}],
    }
    if "jwksUri" in config:
        rule["jwksUri"] = config["jwksUri"]

    request_authn = {
        "apiVersion": "security.istio.io/v1",
        "kind": "RequestAuthentication",
        "metadata": _meta(f"{name}-jwt", backend["namespace"], name),
        "spec": {"selector": selector, "jwtRules": [rule]},
    }

    allow_rule: dict = {"from": [{"source": {"requestPrincipals": ["*"]}}]}
    if config.get("allowedClients"):
        allow_rule["when"] = [
            {"key": "request.auth.claims[azp]", "values": list(config["allowedClients"])}
        ]

    authz = {
        "apiVersion": "security.istio.io/v1",
        "kind": "AuthorizationPolicy",
        "metadata": _meta(f"{name}-jwt", backend["namespace"], name),
        "spec": {"selector": selector, "action": "ALLOW", "rules": [allow_rule]},
    }
    return [request_authn, authz]


POLICY_HANDLERS: dict[str, PolicyHandler] = {
    "jwt": _jwt,
}


def generate(api: dict) -> list[Resource]:
    resources: list[Resource] = [_http_route(api)]
    for policy in api["spec"].get("policies", []):
        handler = POLICY_HANDLERS.get(policy["type"])
        if handler is None:
            raise ValueError(f"policy '{policy['type']}' non supportée par la cible istio")
        resources.extend(handler(api, policy.get("config", {}), policy))
    return resources
