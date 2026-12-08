#!/usr/bin/env bash
# One-time setup, run on YOUR machine after `az login` and `gh auth login`.
# Creates: resource groups, an Entra ID app with GitHub OIDC federated credentials
# (no client secret anywhere), least-privilege role assignments, a budget alert,
# and the GitHub environment variables the deploy workflow reads.
#
# Usage: infra/bootstrap-azure.sh <github-owner/repo> [budget-email] [--drop-rg-blob-writer]
#   --drop-rg-blob-writer  D-012 migration, step 3: remove the old resource-group-wide
#                          Storage Blob Data Contributor once a deploy has created the
#                          storage-account-scoped one (see docs/phases/phase-03-mock-app.html, step 3.1).
set -euo pipefail
# Git Bash rewrites args starting with "/" (e.g. /subscriptions/...) into Windows paths; disable that.
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*"

REPO="${1:?usage: bootstrap-azure.sh <owner/repo> [budget-email]}"
BUDGET_EMAIL="${2:-}"
DROP_RG_BLOB_WRITER="${3:-}"
LOCATION="swedencentral"
APP_NAME="gh-ppc-deployer"
# On Windows, gh may be installed but missing from this shell's PATH (e.g. WSL/Git Bash started before install).
for GH_DIR in "/c/Program Files/GitHub CLI" "/mnt/c/Program Files/GitHub CLI" "${LOCALAPPDATA:-}/Programs/GitHub CLI"; do
  [[ -x "$GH_DIR/gh.exe" ]] && export PATH="$PATH:$GH_DIR"
done
command -v gh >/dev/null || { echo "ERROR: GitHub CLI 'gh' not found. Install it (winget install GitHub.cli), reopen the terminal, run 'gh auth login', then re-run this script (it is idempotent)."; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "ERROR: run 'gh auth login' first."; exit 1; }
# ABAC condition for the constrained RBAC Administrator (D-012). Role definition GUIDs:
# AcrPull 7f951dda…, Storage Blob Data Reader 2a2b9908…, Storage Blob Data Contributor ba92f5b4….
ALLOWED_ROLES="7f951dda-4ed3-4680-a7ca-43fe172d538d, 2a2b9908-6ea1-4ae2-8e65-a410df84e7d1, ba92f5b4-2d11-453d-a403-e96b0029c9fe"
RBAC_CONDITION="((!(ActionMatches{'Microsoft.Authorization/roleAssignments/write'})) OR (@Request[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {$ALLOWED_ROLES})) AND ((!(ActionMatches{'Microsoft.Authorization/roleAssignments/delete'})) OR (@Resource[Microsoft.Authorization/roleAssignments:RoleDefinitionId] ForAnyOfAnyValues:GuidEquals {$ALLOWED_ROLES}))"
SUB_ID="$(az account show --query id -o tsv)"
TENANT_ID="$(az account show --query tenantId -o tsv)"

echo "Subscription: $SUB_ID  Tenant: $TENANT_ID  Repo: $REPO"

for p in Microsoft.App Microsoft.ContainerRegistry Microsoft.OperationalInsights \
         Microsoft.Storage Microsoft.ManagedIdentity; do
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
  # Contributor: create resources, scoped to this resource group only.
  az role assignment create --assignee-object-id "$SP_OBJ" --assignee-principal-type ServicePrincipal \
    --role "Contributor" --scope "$SCOPE" >/dev/null || true
  # RBAC Administrator, constrained (D-012): may only assign or remove AcrPull, Storage Blob
  # Data Reader and Storage Blob Data Contributor — the three roles main.bicep creates.
  # An older unconstrained assignment is replaced.
  RBAC=(--assignee-object-id "$SP_OBJ" --assignee-principal-type ServicePrincipal
        --role "Role Based Access Control Administrator" --scope "$SCOPE")
  HAS_CONSTRAINED="$(az role assignment list --assignee "$SP_OBJ" --scope "$SCOPE" \
    --role "Role Based Access Control Administrator" --query "[?condition!=null] | length(@)" -o tsv)"
  if [[ "$HAS_CONSTRAINED" == "0" ]]; then
    OLD_IDS="$(az role assignment list --assignee "$SP_OBJ" --scope "$SCOPE" \
      --role "Role Based Access Control Administrator" --query "[?condition==null].id" -o tsv)"
    [[ -n "$OLD_IDS" ]] && az role assignment delete --ids $OLD_IDS >/dev/null
    if ! az role assignment create "${RBAC[@]}" --condition "$RBAC_CONDITION" \
        --condition-version "2.0" >/dev/null; then
      # Never leave the deployer without rights: restore the previous assignment, then stop.
      [[ -n "$OLD_IDS" ]] && az role assignment create "${RBAC[@]}" >/dev/null
      echo "ERROR: Azure rejected the constrained RBAC Administrator on $RG (see the message above)." >&2
      echo "       The previous unconstrained assignment was restored; nothing else changed." >&2
      exit 1
    fi
    echo "constrained RBAC Administrator on $RG"
  else
    echo "constrained RBAC Administrator on $RG already in place"
  fi
  # The web-build upload right is granted by main.bicep on the storage account only. The old
  # resource-group-wide Storage Blob Data Contributor is removed when asked (migration step 3).
  if [[ "$DROP_RG_BLOB_WRITER" == "--drop-rg-blob-writer" ]]; then
    az role assignment delete --assignee "$SP_OBJ" --role "Storage Blob Data Contributor" \
      --scope "$SCOPE" >/dev/null 2>&1 && echo "removed resource-group-wide blob writer on $RG" || true
    # The API identity's old account-wide Blob Data Reader (now scoped to models/ by main.bicep).
    API_ID="$(az identity show -g "$RG" -n "id-ppc-$ENV-api" --query principalId -o tsv 2>/dev/null || true)"
    SA="$(az storage account list -g "$RG" --query '[0].id' -o tsv 2>/dev/null || true)"
    if [[ -n "$API_ID" && -n "$SA" ]]; then
      az role assignment delete --assignee "$API_ID" --role "Storage Blob Data Reader" \
        --scope "$SA" >/dev/null 2>&1 && echo "removed account-wide blob reader of the API on $RG" || true
    fi
  fi
  # Federated credential: only workflow jobs running in GitHub environment $ENV may log in.
  az ad app federated-credential create --id "$APP_ID" --parameters "{
    \"name\": \"gh-$ENV\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"repo:$REPO:environment:$ENV\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" >/dev/null 2>&1 || echo "federated credential gh-$ENV already exists"
  # GitHub also sends an ID-based subject (owner@id/repo@id). Trust it too; it is what runs now.
  IFS=' ' read -r OWNER_ID REPO_ID < <(gh api "repos/$REPO" --jq '"\(.owner.id) \(.id)"')
  OWNER="${REPO%%/*}"; NAME="${REPO#*/}"
  az ad app federated-credential create --id "$APP_ID" --parameters "{
    \"name\": \"gh-$ENV-id\",
    \"issuer\": \"https://token.actions.githubusercontent.com\",
    \"subject\": \"repo:$OWNER@$OWNER_ID/$NAME@$REPO_ID:environment:$ENV\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }" >/dev/null 2>&1 || echo "federated credential gh-$ENV-id already exists"

  gh api -X PUT "repos/$REPO/environments/$ENV" >/dev/null
  gh variable set AZURE_RESOURCE_GROUP --env "$ENV" --body "$RG" --repo "$REPO"
done

gh variable set AZURE_CLIENT_ID --body "$APP_ID" --repo "$REPO"
gh variable set AZURE_TENANT_ID --body "$TENANT_ID" --repo "$REPO"
gh variable set AZURE_SUBSCRIPTION_ID --body "$SUB_ID" --repo "$REPO"
# Used by deploy.yml → main.bicep to grant the deployer blob write on the storage account only.
gh variable set AZURE_DEPLOYER_OBJECT_ID --body "$SP_OBJ" --repo "$REPO"

# Budget alert: create it in the portal (Cost Management, EUR 15/month, 80% email). The CLI here rejects --notifications.

# First run only: create the staging resources so you need not wait for CI. Never re-deploy
# over a running API: main.bicep's defaults use a placeholder image on port 80, which would
# replace the deployed API (this happened once on 2026-12-08 — every path returned 404).
# Afterwards, the "Deploy to Azure" workflow is the only thing that deploys (with the real
# image, port 8000 and the deployer id). Prod is created by the workflow on the first v* tag.
if az containerapp show -g rg-ppc-staging -n ca-ppc-staging-api --query name -o tsv >/dev/null 2>&1; then
  echo "Staging API already deployed: infrastructure left untouched (deploys go through GitHub Actions)."
else
  echo "First run: deploying infra/main.bicep to rg-ppc-staging (a few minutes)..."
  az deployment group create -g rg-ppc-staging -f "$(dirname "$0")/main.bicep" -p env=staging \
    deployerPrincipalId="$SP_OBJ" -o none
  az resource list -g rg-ppc-staging --query "[].{name:name,type:type}" -o table
  echo "Placeholder API created. Push to master (or run the Deploy workflow) to deploy the real API."
fi

echo "Done. Add a required reviewer to the 'prod' environment in GitHub → Settings → Environments."
