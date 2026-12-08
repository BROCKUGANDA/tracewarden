# Monitoring stack configuration.

`prometheus.yml` scrapes the API, miners and validator when they expose
metrics. `grafana/provisioning` auto-configures Prometheus and Loki
datasources. `loki-config.yaml` is a minimal single-binary Loki for local use.

For production, run Prometheus/Loki/Grafana as managed services or on
dedicated infrastructure and point them at this repository's scrape targets.
