# Azure deployment (reference, not validated here)

`main.bicep` describes one Container App for the API inside an existing Container Apps
environment. It is a reference template: this workspace has no Azure access and no
`az` or `bicep` CLI, so it has not been built, linted or deployed.

Before use:

1. Build the API image from `backend/Dockerfile` (target `runtime`) with the project root as context.
2. Store `DATABASE_URL` and `AUTH_KEYS` in Key Vault and pass their secret URIs as parameters.
   The template references them as Container App secrets; no value is stored in source control.
   Grant the app's system identity `get` on those secrets.
3. Set `FAULT_INJECTION_ENABLED=false` (the template does). Fault injection is a learning aid.
4. Run `az bicep build --file main.bicep` and a what-if deployment in a non-production resource group.

The UI is not included; serve `frontend/dist` from a static host or the nginx image.
