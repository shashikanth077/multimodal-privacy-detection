// Azure infrastructure for the thesis demo (one resource group per environment).
// Deploy: az deployment group create -g rg-ppc-<env> -f infra/main.bicep -p env=<env>
// Design rules: no stored secrets (managed identity + OIDC), no image storage,
// scale-to-zero API, EU region, telemetry without request payloads.

@allowed(['staging', 'prod'])
param env string = 'staging'

@description('Region for compute and data. Sweden Central keeps data in the EU.')
param location string = 'swedencentral'

@description('Static Web Apps is offered in fewer regions; West Europe is the nearest EU one.')
param swaLocation string = 'westeurope'

@description('Full API image reference. The first deploy uses a public placeholder; CD replaces it.')
param apiImage string = 'mcr.microsoft.com/k8se/quickstart:latest'

@description('Port the API container listens on (80 for the placeholder, 8000 for ppc).')
param apiPort int = 80

param gitSha string = 'bootstrap'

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

var acrPullRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
var blobReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '2a2b9908-6ea1-4ae2-8e65-a410df84e7d1')

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(acr.id, apiIdentity.id, acrPullRole)
  scope: acr
  properties: {
    roleDefinitionId: acrPullRole
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource blobRead 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, apiIdentity.id, blobReaderRole)
  scope: storage
  properties: {
    roleDefinitionId: blobReaderRole
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource swa 'Microsoft.Web/staticSites@2023-12-01' = {
  name: 'swa-${prefix}'
  location: swaLocation
  tags: tags
  sku: { name: 'Free', tier: 'Free' }
  properties: {}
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
          env: [
            { name: 'PPC_ENV', value: env }
            { name: 'PPC_GIT_SHA', value: gitSha }
            { name: 'PPC_CORS_ORIGINS', value: 'https://${swa.properties.defaultHostname}' }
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

output acrName string = acr.name
output acrLoginServer string = acr.properties.loginServer
output containerAppName string = api.name
output apiUrl string = 'https://${api.properties.configuration.ingress.fqdn}'
output staticWebAppName string = swa.name
output webUrl string = 'https://${swa.properties.defaultHostname}'
output storageAccountName string = storage.name
