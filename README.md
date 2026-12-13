# Mistral-Artista

**Artista** — agente creativo foto/video basato su [Mistral Agents SDK](https://docs.mistral.ai) (`mistralai-agents`).

## Cosa fa

- **Generazione immagini** da prompt dettagliati (soggetto, posa, luce, obiettivo, atmosfera, stile, epoca) tramite `generate_image`
- **Editing immagini** esistenti tramite `edit_image` (ritocchi, stili, varianti)
- **Concept video**: storyboard, script, note di montaggio salvati come asset in `outputs/`
- **Ricerca reference** con `web_search` / `web_fetch`
- **Contenuti per adulti** tra adulti consenzienti, senza censure preventive (vedi [limiti](#limiti-dellagente))
- Salva prompt, storyboard e immagini in `outputs/` (`save_asset`, `list_assets`)

## Setup

```bash
uv sync
cp .env.example .env   # poi riempi le chiavi
```

Chiavi richieste:

| Variabile | Serve per |
| --- | --- |
| `MISTRAL_API_KEY` | run locale dell'agente |
| `TAVILY_API_KEY` | `web_search` |
| `MISTRAL_AGENTS_WEBSEARCH_EGRESS_PROXY_URL` | `web_fetch` (proxy egress, anti-SSRF) |
| `ARTISTA_IMAGE_API_URL` / `ARTISTA_IMAGE_API_KEY` | `generate_image` / `edit_image` (endpoint compatibile: POST `/v1/images/generations` e `/v1/images/edits`, risposta con `data[0].url` o `data[0].b64_json`) |

## Run

```bash
uv run --env-file .env agents chat                 # chat interattiva
uv run --env-file .env python main.py "brief..."   # run singolo
uv run agents info                                 # verifica entrypoint e capacità
```

## Test

Test offline senza API key via `ScriptedModel`:

```bash
uv run pytest
```

## Deploy

```bash
mistral agents deploy --secret-binding TAVILY_API_KEY=secret:workspace:... ...
```

Vedi [Deploy your agent](https://docs.mistral.ai/agents/getting-started/deploy-it) nella doc SDK.

## Limiti dell'agente

Artista lavora anche con **contenuti per adulti** (nudo, erotismo, scene esplicite tra adulti consenzienti), e lo fa volentieri. L'endpoint immagini configurato deve consentire questo tipo di contenuti; l'uso è riservato a maggiorenni.

Restano limiti invalicabili: zero minori o soggetti dall'età ambigua in contesti sessualizzati, zero non-consenso / persone reali senza consenso in contesti sessualizzati, zero violenza reale o contenuti illegali. Le richieste fuori limite vengono rifiutate con un'alternativa lecita.
