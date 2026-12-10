# Kubernetes manifests use Kustomize.
#
#   kubectl apply -k infrastructure/kubernetes/overlays/staging
#   kubectl apply -k infrastructure/kubernetes/overlays/production
#
# Render before applying:
#   kubectl kustomize infrastructure/kubernetes/overlays/production

## Layout
# base/                     API + web Deployments and Services, shared labels
# overlays/staging/         single replica, slimmer resources, :staging tags
# overlays/production/      more replicas, HPA, release tags
#
# Secrets (tracewarden-api-secrets, tracewarden-web-secrets) and ConfigMaps
# (tracewarden-api-config, tracewarden-web-config) are created out of band
# from your secret manager; this repo only ships sample manifests. Set
# tracewarden-web-config/TRACEWARDEN_API_URL to the internal API service
# origin and tracewarden-web-secrets/TRACEWARDEN_WEB_SESSION_SECRET to a
# unique 32-byte key generated with `openssl rand -hex 32`.
