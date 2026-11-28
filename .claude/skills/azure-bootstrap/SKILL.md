---
name: azure-bootstrap
description: Diagnose and run the Azure/GitHub OIDC bootstrap and infra deployment for this repo. Use when infra/bootstrap-azure.sh fails or Azure resources are not created.
---

1. Check prerequisites: `az account show`, `command -v gh`, `gh auth status`. The script aborts under `set -e` if `gh` is missing (winget install GitHub.cli, then `gh auth login`).
2. See what exists: `az group list --query "[?starts_with(name,'rg-ppc')]"`, `az ad app list --display-name gh-ppc-deployer`, `az ad app federated-credential list --id <appId>`, `az resource list -g rg-ppc-staging -o table`.
3. Re-run `bash infra/bootstrap-azure.sh <owner/repo> <email>` — it is idempotent and now deploys `infra/main.bicep` to staging.
4. If the deployment fails: `az deployment group show -g rg-ppc-staging -n main --query properties.error`; check provider registration and Student-subscription region/SKU policy limits.
5. Prod is created by the deploy workflow on a `v*` tag, after adding a required reviewer on the `prod` environment.
