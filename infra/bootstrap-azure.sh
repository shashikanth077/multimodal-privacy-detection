#!/usr/bin/env bash
# One-time setup, run on YOUR machine after `az login` and `gh auth login`.
# Creates: resource groups, an Entra ID app with GitHub OIDC federated credentials
# (no client secret anywhere), least-privilege role assignments, a budget alert,
# and the GitHub environment variables the deploy workflow reads.
#
# Usage: infra/bootstrap-azure.sh <github-owner/repo> [budget-email]
set -euo pipefail

REPO="${1:?usage: bootstrap-azure.sh <owner/repo> [budget-email]}"
BUDGET_EMAIL="${2:-}"
LOCATION="swedencentral"
APP_NAME="gh-ppc-deployer"
# On Windows, gh may be installed but missing from this shell's PATH (e.g. WSL/Git Bash started before install).
for GH_DIR in "/c/Program Files/GitHub CLI" "/mnt/c/Program Files/GitHub CLI" "${LOCALAPPDATA:-}/Programs/GitHub CLI"; do
  [[ -x "$GH_DIR/gh.exe" ]] && export PATH="$PATH:$GH_DIR"
done
command -v gh >/dev/null || { echo "ERROR: GitHub CLI 'gh' not found. Install it (winget install GitHub.cli), reopen the terminal, run 'gh auth login', then re-run this script (it is idempotent)."; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "ERROR: run 'gh auth login' first."; exit 1; }
SUB_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"

echo "Subscription: $SUB_ID  Tenant: $TENANT_ID  Repo: $REPO"

for p in Microsoft.App Microsoft.ContainerRegistry Microsoft.OperationalInsights \
         Microsoft.Web Microsoft.Storage Microsoft.ManagedIdentity; do
  az provider register --namespace "$p" --wait >/dev/null
done

APP_ID="$(az ad app list --display-name "$APP_NAME" --query '[0].appId' -o tsv)"
if [[ -z "$APP_ID" ]]; then
  APP_ID="$(az ad app create --display-name "$APP_NAME" --query appId -o tsv)"
  az ad sp create --id "$APP_ID" >/dev/null
fi
SP_OBJ="$(az ad sp show --id "$APP_ID" --query id -o tsv)"

for ENV in staging prod; do
  RG="rg-ppc-$ENV"
  az group create -n "$RG" -l "$LOCATION" --tags project=privacy-post-check env="$ENV" >/dev/null
  SCOPE="/subscriptions/$SUB_ID/resourceGroups/$RG"
  # Contributor: create resources. RBAC Administrator: let Bicep assign AcrPull/Blob Reader
  # to the API's managed identity. Both scoped to this resource group only.
  for ROLE in "Contributor" "Role Based Access Control Administrator"; do
    az role assignment create --assignee-object-id "$SP_OBJ" --assignee-principal-type ServicePrincipal \
      --role "$ROLE" --scope "$SCOPE" >/dev/null || true
  done
  # Federated credential: only workflow jobs running in GitHub environment $ENV may log in.
  az ad app federated-credential create --id "$APP_ID" --parameters "{
    \"name\": \"gh-$ENV\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"repo:$REPO:environment:$ENV\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" >/dev/null 2>&1 || echo "federated credential gh-$ENV already exists"

  gh api -X PUT "repos/$REPO/environments/$ENV" >/dev/null
  gh variable set AZURE_RESOURCE_GROUP --env "$ENV" --body "$RG" --repo "$REPO"
done

gh variable set AZURE_CLIENT_ID --body "$APP_ID" --repo "$REPO"
gh variable set AZURE_TENANT_ID --body "$TENANT_ID" --repo "$REPO"
gh variable set AZURE_SUBSCRIPTION_ID --body "$SUB_ID" --repo "$REPO"

if [[ -n "$BUDGET_EMAIL" ]]; then
  az consumption budget create --budget-name ppc-monthly --amount 15 --time-grain Monthly \
    --category cost --start-date "$(date +%Y-%m-01)" --end-date "2028-12-31" \
    --notifications "{\"Actual_80\":{\"enabled\":true,\"operator\":\"GreaterThan\",\"threshold\":80,\"contactEmails\":[\"$BUDGET_EMAIL\"]}}" \
    >/dev/null || echo "budget: create it in the portal (Cost Management) if this CLI call is unsupported"
fi

# Create the Azure resources now (idempotent) so you need not wait for CI. Staging only;
# prod is created by the deploy workflow on the first v* tag.
echo "Deploying infra/main.bicep to rg-ppc-staging (a few minutes)..."
az deployment group create -g rg-ppc-staging -f "$(dirname "$0")/main.bicep" -p env=staging -o none
az resource list -g rg-ppc-staging --query "[].{name:name,type:type}" -o table

echo "Done. Add a required reviewer to the 'prod' environment in GitHub → Settings → Environments."
