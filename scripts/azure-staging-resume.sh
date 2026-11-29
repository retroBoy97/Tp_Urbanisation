#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && $1 != --tunnel ) ]]; then
  printf 'Usage: %s [--tunnel]\n' "$0" >&2
  exit 2
fi

scope=(--resource-group rg-logisphere-staging)
if [[ -n ${AZURE_STAGING_SUBSCRIPTION:-} ]]; then
  scope+=(--subscription "$AZURE_STAGING_SUBSCRIPTION")
fi

printf 'Starting LogiSphere staging...\n'
az vm start "${scope[@]}" --name logisphere-staging --only-show-errors --output none

if [[ ${1:-} == --tunnel ]]; then
  public_ip=$(az network public-ip show "${scope[@]}" --name logisphere-staging-ip \
    --only-show-errors --query ipAddress --output tsv)
  if [[ -z $public_ip ]]; then
    printf 'The VM started, but Azure did not return its public IP.\n' >&2
    exit 1
  fi
  printf 'Opening the staging tunnel. Leave this terminal running while you test.\n'
  exec ssh -i "${AZURE_STAGING_SSH_KEY:-$HOME/.ssh/id_ed25519}" -o IdentitiesOnly=yes \
    -N -o ExitOnForwardFailure=yes -o ConnectTimeout=5 -o ConnectionAttempts=12 \
    -L 127.0.0.1:8000:127.0.0.1:8000 -L 127.0.0.1:8001:127.0.0.1:8001 \
    -L 127.0.0.1:8003:127.0.0.1:8003 -L 127.0.0.1:8080:127.0.0.1:8080 \
    "azureuser@$public_ip"
fi

hostname=$(az network public-ip show "${scope[@]}" --name logisphere-staging-ip \
  --only-show-errors --query dnsSettings.fqdn --output tsv)
if [[ -z $hostname ]]; then
  printf 'The VM started, but Azure did not return a DNS name.\n' >&2
  exit 1
fi
printf 'Staging VM started. Allow the services a moment to boot, then open https://%s/\n' "$hostname"
