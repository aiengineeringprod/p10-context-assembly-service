// P10 context assembly: one Container App for the API, reached only inside its Container Apps environment.
// Not validated in this workspace (no az or bicep CLI and no Azure access). Review before any deployment.
targetScope = 'resourceGroup'

@description('Azure region for the resources')
param location string = resourceGroup().location

@description('Resource name prefix, lower case')
param prefix string = 'p10-context'

@description('Existing Container Apps managed environment ID (VNet-integrated, with database connectivity)')
param containerAppsEnvironmentId string

@description('API container image, for example an Azure Container Registry tag built from backend/Dockerfile (target runtime)')
param apiImage string

@description('Key Vault secret URI holding DATABASE_URL (asyncpg URL). Never a literal value in this file.')
param databaseUrlSecretUri string

@description('Key Vault secret URI holding AUTH_KEYS (JSON map of random keys to tenant, caller and role)')
param authKeysSecretUri string

@description('Policy version reported by the API')
param policyVersion string = 'ctx-policy-2026-12-01'

@description('Per-tenant token limit for the budget table')
param tenantTokenLimit int = 200000

resource apiApp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${prefix}-api'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: containerAppsEnvironmentId
    configuration: {
      secrets: [
        { name: 'database-url', keyVaultUrl: databaseUrlSecretUri, identity: 'System' }
        { name: 'auth-keys', keyVaultUrl: authKeysSecretUri, identity: 'System' }
      ]
      ingress: {
        external: false
        targetPort: 8000
        transport: 'http'
      }
      activeRevisionsMode: 'Single'
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            { name: 'POLICY_VERSION', value: policyVersion }
            { name: 'TENANT_TOKEN_LIMIT', value: string(tenantTokenLimit) }
            { name: 'FAULT_INJECTION_ENABLED', value: 'false' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'AUTH_KEYS', secretRef: 'auth-keys' }
          ]
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 3
      }
    }
  }
}

output apiName string = apiApp.name
