#!/usr/bin/env bash
# Rejoue la démo de l'étape 1 : la même API, quatre appelants, quatre réponses.
# Prérequis : `make up` terminé et `make expose` lancé dans un autre terminal.
set -euo pipefail

KEYCLOAK=${KEYCLOAK:-http://localhost:8080}
GATEWAY=${GATEWAY:-http://localhost:8000}
HOST_HEADER="Host: api.si.local"
FAILED=0

token() { # $1 = client_id, $2 = secret
  curl -sf -X POST "$KEYCLOAK/realms/poc/protocol/openid-connect/token" \
    -d grant_type=client_credentials -d "client_id=$1" -d "client_secret=$2" | jq -r .access_token
}

check() { # $1 = libellé, $2 = code attendu, $3... = options curl
  local label=$1 expected=$2; shift 2
  local code
  code=$(curl -s -o /tmp/demo-body -w '%{http_code}' -H "$HOST_HEADER" "$@" "$GATEWAY/orders")
  if [[ $code == "$expected" ]]; then
    printf 'OK  %-45s HTTP %s\n' "$label" "$code"
  else
    printf 'KO  %-45s HTTP %s (attendu %s)\n' "$label" "$code" "$expected"
    FAILED=1
  fi
}

curl -s -o /dev/null --max-time 3 "$GATEWAY" || {
  echo "La passerelle ne répond pas sur $GATEWAY : lancer 'make expose' dans un autre terminal."
  exit 1
}

ORDERS_TOKEN=$(token orders-client orders-client-secret)
PARTNER_TOKEN=$(token partner-client partner-client-secret)
# Token correctement formé mais signature falsifiée.
FORGED_TOKEN="${ORDERS_TOKEN%.*}.c2lnbmF0dXJlLWZhbHNpZmllZQ"

check "Sans token"                                  403
check "Token falsifié"                              401 -H "Authorization: Bearer $FORGED_TOKEN"
check "partner-client (token valide, sans contrat)" 403 -H "Authorization: Bearer $PARTNER_TOKEN"
check "orders-client (contrat sur l'API)"           200 -H "Authorization: Bearer $ORDERS_TOKEN"

echo
echo "Réponse reçue par orders-client :"
jq . /tmp/demo-body
exit $FAILED
