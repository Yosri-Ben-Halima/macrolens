# Observability

The app pushes its own data out; nothing extra runs on Render. Without the settings below it only writes JSON logs to stdout.

| Where | What it holds |
| --- | --- |
| Prometheus (Grafana Cloud) | Requests by route and status, response times, CPU, memory, OpenRouter credits left. Memory is sent every minute, so a gap means the server was down or asleep. |
| Loki (Grafana Cloud) | One JSON line per request, Ask answer (cost, tokens, tools, failure, time to first word, queue time, why drafts were rejected), failed World Bank/OECD fetch and unexpected error. |
| Langfuse | Each Ask answer step by step: model calls, tools, tokens and cost. On development also what each tool was asked and returned. |

Question, answer and tool text goes only to Langfuse, and only where `LANGFUSE_CAPTURE_TEXT` is `true` (the development service). Logs never hold it, nor visitor IP addresses.

## Set up

1. In [Grafana Cloud](https://grafana.com), open your stack's **OpenTelemetry** tile and create a token. It gives you `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS`. Keep the `%20` in the headers value.
2. In [Langfuse Cloud](https://langfuse.com), create a project. Copy its ID to `LANGFUSE_PROJECT_ID` and a secret key to `LANGFUSE_SECRET_KEY`. The app assumes the EU region; elsewhere, also set `LANGFUSE_BASE_URL`, for example `https://us.cloud.langfuse.com`.
3. In Render, add these four values to each service under **Environment**.
4. In Grafana, choose **Dashboards → New → Import** and upload [grafana-dashboard.json](grafana-dashboard.json). Its address is then `/d/macrolens` on your stack.

The cards, for the chosen period: **Status** is Off when no signal came for three minutes (down, or asleep on the free plan). **Visits** counts pages opened or reloaded, not tab switches inside the app; bots are included. **Errors** is the share of requests that ended in a server error. **CPU** (averaged over five minutes) and **Memory** are shares of what Render allows. **Answered** is the share of questions that got a checked answer. **Cost per question** is the average and **Total cost** the sum of what OpenRouter reported; a draft rejected halfway can be missing from it. **Credits** is what is left on the whole OpenRouter account, shared by both services.

## Alerts

Create these in Grafana under **Alerting → Alert rules**, each firing when its query is above 0.

| Alert | Source | Query |
| --- | --- | --- |
| Production is down | Prometheus | `absent_over_time(process_memory_usage_bytes{job="macrolens-production"}[5m])` |
| Server errors | Loki | `sum(count_over_time({service_name="macrolens-production"} \| json \| event="request" \| status>=500 [10m]))` |
| Ask is failing | Loki | `sum(count_over_time({service_name="macrolens-production"} \| json \| event="ask_answer" \| outcome="fallback" [15m])) > 2` |
| OpenRouter credits are low | Prometheus | `3 - min(openrouter_credits_remaining)` |

Set "no data" to **Normal** for all four. Pause "Production is down" while production is on Render's free plan, because sleeping looks the same as being down. A Grafana mute timing already does this from 1 January 2027.

## Try it locally

```bash
docker run --rm -p 3000:3000 -p 4318:4318 grafana/otel-lgtm
```

Then start the app in a container with `OTEL_EXPORTER_OTLP_ENDPOINT=http://host.docker.internal:4318` and open Grafana at <http://localhost:3000>.
