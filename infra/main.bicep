// Azure infrastructure for the thesis demo (one resource group per environment).
// Deploy: az deployment group create -g rg-ppc-<env> -f infra/main.bicep -p env=<env>
// Design rules: no stored secrets (managed identity + OIDC), no image storage,
// scale-to-zero API, EU region, telemetry without request payloads.

@allowed(['staging', 'prod'])
param env string = 'staging'

@description('Region for compute and data. Sweden Central keeps data in the EU.')
param location string = 'swedencentral'

@description('Full API image reference. The first deploy uses a public placeholder; CD replaces it.')
param apiImage string = 'mcr.microsoft.com/k8se/quickstart:latest'

@description('Port the API container listens on (80 for the placeholder, 8000 for ppc).')
param apiPort int = 80

param gitSha string = 'bootstrap'

@description('Object id of the GitHub deployer (GitHub variable AZURE_DEPLOYER_OBJECT_ID). When set, it gets\nStorage Blob Data Contributor on this storage account only, to upload the web build (D-012).')
param deployerPrincipalId string = ''

@description('Model bundle served by the API (configs/serving.yaml): empty = Phase 3 mock (D-050).')
param servingModel string = ''

@description('Policy file applied by the engine (configs/serving.yaml), repo-relative.')
param servingPolicy string = 'policy/rules.mock.yaml'

@description('Monthly cost budget for this resource group, in the billing currency (D-060).')
param budgetAmount int = env == 'prod' ? 20 : 10

@description('Who gets budget alerts (GitHub variable BUDGET_ALERT_EMAILS, comma-separated). Empty = no budget; never committed.')
param budgetContactEmails array = []

@description('First month of the budget (must be the first day of a month; keep it fixed once created).')
param budgetStartDate string = '2026-12-01'

@description('SQLite file of the metadata-only analysis history (D-065). The default lives on the replica\'s ephemeral disk: lost on scale to zero, separate per replica. Empty = history off.')
param historyDb string = '/tmp/ppc-history/history.sqlite'

// Health probes only for the real API image (the placeholder of the first bootstrap has no /health).
var apiProbes = apiPort == 8000 ? [
  {
    type: 'Startup' // model download + load can take a while on a cold start
    httpGet: { path: '/health', port: apiPort }
    initialDelaySeconds: 3
    periodSeconds: 10
    failureThreshold: 30
  }
  {
    type: 'Liveness'
    httpGet: { path: '/health', port: apiPort }
    periodSeconds: 30
    failureThreshold: 3
  }
] : []

var prefix = 'ppc-${env}'
var unique = uniqueString(resourceGroup().id)
var tags = { project: 'privacy-post-check', env: env, purpose: 'master-thesis-demo' }

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${prefix}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.2') } // hard cost cap
  }
}

resource acr 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'acrppc${env}${take(unique, 6)}'
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-${prefix}-api'
  location: location
  tags: tags
}

// Model weights only. Uploaded images are never written here (or anywhere).
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'stppc${env}${take(unique, 8)}'
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource modelsContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: 'models'
  properties: { publicAccess: 'None' }
}

// Web build is served from the storage account's $web container (static website, enabled by CD).
// Static Web Apps is not available in the subscription's allowed regions.
var webOrigin = substring(storage.properties.primaryEndpoints.web, 0, length(storage.properties.primaryEndpoints.web) - 1)

var acrPullRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
var blobReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1')
var blobContributorRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, apiIdentity.id, acrPullRole)
  scope: acr
  properties: {
    roleDefinitionId: acrPullRole
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// D-012: the API identity reads model weights only — scoped to the models/ container, so it
// cannot read the $web container or anything else in the account.
resource blobRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(modelsContainer.id, apiIdentity.id, blobReaderRole)
  scope: modelsContainer
  properties: {
    roleDefinitionId: blobReaderRole
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

// D-012: the deployer may write blobs in this storage account only (web build upload), not
// across the resource group. Created only when the deployer's object id is passed.
resource deployerWebWrite 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(deployerPrincipalId)) {
  name: guid(storage.id, deployerPrincipalId, blobContributorRole)
  scope: storage
  properties: {
    roleDefinitionId: blobContributorRole
    principalId: deployerPrincipalId
    principalType: 'ServicePrincipal'
  }
}

resource caEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${prefix}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ca-${prefix}-api'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${apiIdentity.id}': {} }
  }
  dependsOn: [acrPull, blobRead, modelsContainer]
  properties: {
    managedEnvironmentId: caEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: apiPort
        transport: 'auto'
        allowInsecure: false
      }
      registries: [
        { server: acr.properties.loginServer, identity: apiIdentity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('1.0'), memory: '2Gi' }
          probes: apiProbes
          env: [
            { name: 'PPC_ENV', value: env }
            { name: 'PPC_GIT_SHA', value: gitSha }
            { name: 'PPC_MODEL', value: servingModel }
            { name: 'PPC_POLICY_FILE', value: servingPolicy }
            { name: 'PPC_CORS_ORIGINS', value: webOrigin }
            { name: 'PPC_HISTORY_DB', value: historyDb }
            { name: 'PPC_MODEL_BLOB_URL', value: '${storage.properties.primaryEndpoints.blob}models' }
            { name: 'AZURE_CLIENT_ID', value: apiIdentity.properties.clientId }
          ]
        }
      ]
      scale: {
        minReplicas: 0 // scale to zero: no cost when nobody uses the demo
        maxReplicas: 2
        rules: [ { name: 'http', http: { metadata: { concurrentRequests: '10' } } } ]
      }
    }
  }
}

// Cost guardrail (D-060): alerts at 50/80/100% of actual and 100% of forecast spend. A budget
// warns, it does not stop spending; the hard limits are scale-to-zero, maxReplicas and the
// Log Analytics daily cap above.
resource budget 'Microsoft.Consumption/budgets@2023-05-01' = if (!empty(budgetContactEmails)) {
  name: 'budget-${prefix}'
  properties: {
    category: 'Cost'
    amount: budgetAmount
    timeGrain: 'Monthly'
    timePeriod: { startDate: budgetStartDate }
    notifications: {
      actual50: { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: 50, thresholdType: 'Actual', contactEmails: budgetContactEmails }
      actual80: { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: 80, thresholdType: 'Actual', contactEmails: budgetContactEmails }
      actual100: { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: 100, thresholdType: 'Actual', contactEmails: budgetContactEmails }
      forecast100: { enabled: true, operator: 'GreaterThanOrEqualTo', threshold: 100, thresholdType: 'Forecasted', contactEmails: budgetContactEmails }
    }
  }
}

output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output containerAppName string = api.name
output apiUrl string = 'https://${api.properties.configuration.ingress.fqdn}'
output webUrl string = storage.properties.primaryEndpoints.web
output storageAccountName string = storage.name
output logWorkspaceId string = logs.properties.customerId
output budgetName string = empty(budgetContactEmails) ? '' : 'budget-${prefix}'
