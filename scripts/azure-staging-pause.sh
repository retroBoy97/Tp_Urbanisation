#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 0 ]]; then
  printf 'Usage: %s\n' "$0" >&2
  exit 2
fi

vm=(--resource-group rg-logisphere-staging --name logisphere-staging)
if [[ -n ${AZURE_STAGING_SUBSCRIPTION:-} ]]; then
  vm+=(--subscription "$AZURE_STAGING_SUBSCRIPTION")
fi

printf 'Deallocating LogiSphere staging...\n'
az vm deallocate "${vm[@]}" --only-show-errors --output none
az vm get-instance-view "${vm[@]}" --only-show-errors \
  --query "instanceView.statuses[?starts_with(code, 'PowerState/')].displayStatus | [0]" --output tsv
