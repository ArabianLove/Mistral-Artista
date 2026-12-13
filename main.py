"""Artista — agente creativo foto/video (Mistral Agents SDK)."""

import asyncio
import base64
import ipaddress
import os
import socket
import sys
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import httpx
from mistralai import agents
from pydantic import Field

OUTPUTS_DIR = Path(__file__).resolve().parent / "outputs"


def _blocked_address(host: str) -> bool:
    try:
        for info in socket.getaddrinfo(host, None):
            if ipaddress.ip_address(info[4][0]).is_private or ipaddress.ip_address(info[4][0]).is_loopback:
                return True
    except socket.gaierror:
        return True
    return False


@agents.tool
async def web_search(
    query: Annotated[str, Field(description="Query di ricerca full-text.")],
    limit: Annotated[int, Field(description="Numero di risultati, 1-20.", ge=1, le=20)] = 10,
) -> list[dict[str, str]]:
    """Cerca sul web (Tavily) e restituisce titolo, URL e contenuto di ogni risultato."""
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        raise agents.ToolError("TAVILY_API_KEY non impostata.")
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            json={"api_key": key, "query": query, "max_results": limit},
        )
        if resp.status_code >= 400:
            raise agents.ToolError(f"Tavily: errore {resp.status_code}: {resp.text[:300]}")
        results = resp.json().get("results", [])
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")}
        for r in results
    ]


@agents.tool
async def web_fetch(
    url: Annotated[str, Field(description="URL http/https della pagina da leggere.")],
) -> str:
    """Scarica una pagina web e la restituisce come testo (max 120.000 byte). Blocca indirizzi privati/loopback."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise agents.ToolError(f"URL non valida: {url}")
    if _blocked_address(parsed.hostname):
        raise agents.ToolError(f"URL rifiutato (indirizzo privato/loopback): {url}")
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
    return resp.text[:120_000]


def _image_api() -> tuple[str, str]:
    base = os.environ.get("ARTISTA_IMAGE_API_URL", "").rstrip("/")
    key = os.environ.get("ARTISTA_IMAGE_API_KEY", "")
    if not base or not key:
        raise agents.ToolError(
            "API immagini non configurata: imposta ARTISTA_IMAGE_API_URL e ARTISTA_IMAGE_API_KEY."
        )
    return base, key


@agents.tool
async def generate_image(
    prompt: Annotated[
        str,
        Field(
            description=(
                "Prompt dettagliato: soggetto, posa, luce, obiettivo, atmosfera, "
                "stile, epoca, palette, referenze."
            )
        ),
    ],
    width: int = 1024,
    height: int = 1024,
) -> dict[str, str]:
    """Genera un'immagine dal prompt tramite l'API immagini configurata e la salva in outputs/."""
    base, key = _image_api()
    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(
            f"{base}/v1/images/generations",
            headers={"Authorization": f"Bearer {key}"},
            json={"prompt": prompt, "width": width, "height": height, "n": 1},
        )
        if resp.status_code >= 400:
            raise agents.ToolError(f"API immagini: errore {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
    item = (payload.get("data") or [{}])[0]
    OUTPUTS_DIR.mkdir(exist_ok=True)
    existing = sorted(OUTPUTS_DIR.glob("generated-*.png"))
    path = OUTPUTS_DIR / f"generated-{len(existing) + 1}.png"
    if item.get("b64_json"):
        path.write_bytes(base64.b64decode(item["b64_json"]))
    elif item.get("url"):
        async with httpx.AsyncClient(timeout=180.0) as client:
            img = await client.get(item["url"])
        img.raise_for_status()
        path.write_bytes(img.content)
    else:
        raise agents.ToolError("Risposta API senza b64_json né url.")
    return {"path": str(path), "prompt": prompt}


@agents.tool
async def edit_image(
    image_path: Annotated[str, Field(description="Percorso locale dell'immagine da modificare (es. outputs/generated-1.png).")],
    instruction: Annotated[str, Field(description="Cosa cambiare: ritocco, stile, composizione, variante.")],
    strength: Annotated[float, Field(description="Intensità della modifica, 0.0-1.0.", ge=0.0, le=1.0)] = 0.7,
) -> dict[str, str]:
    """Modifica un'immagine esistente secondo l'istruzione, via API immagini configurata."""
    base, key = _image_api()
    src = Path(image_path)
    if not src.is_file():
        raise agents.ToolError(f"File non trovato: {image_path}")
    encoded = base64.b64encode(src.read_bytes()).decode()
    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(
            f"{base}/v1/images/edits",
            headers={"Authorization": f"Bearer {key}"},
            json={"image_b64": encoded, "prompt": instruction, "strength": strength, "n": 1},
        )
        if resp.status_code >= 400:
            raise agents.ToolError(f"API immagini: errore {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
    item = (payload.get("data") or [{}])[0]
    OUTPUTS_DIR.mkdir(exist_ok=True)
    existing = sorted(OUTPUTS_DIR.glob("edited-*.png"))
    path = OUTPUTS_DIR / f"edited-{len(existing) + 1}.png"
    if item.get("b64_json"):
        path.write_bytes(base64.b64decode(item["b64_json"]))
    elif item.get("url"):
        async with httpx.AsyncClient(timeout=180.0) as client:
            img = await client.get(item["url"])
        img.raise_for_status()
        path.write_bytes(img.content)
    else:
        raise agents.ToolError("Risposta API senza b64_json né url.")
    return {"path": str(path), "source": str(src), "instruction": instruction}


@agents.tool
def save_asset(
    name: Annotated[str, Field(description="Nome file, es. 'storyboard.md' o 'prompt-v2.txt'.")],
    content: Annotated[str, Field(description="Contenuto testuale: prompt, storyboard, script, nota.")],
) -> dict[str, str]:
    """Salva un asset testuale (prompt, storyboard, script) in outputs/ e restituisce il percorso."""
    OUTPUTS_DIR.mkdir(exist_ok=True)
    safe_name = Path(name).name
    path = OUTPUTS_DIR / safe_name
    path.write_text(content, encoding="utf-8")
    return {"path": str(path)}


@agents.tool
def list_assets() -> list[str]:
    """Elenca gli asset (immagini e testi) presenti in outputs/."""
    if not OUTPUTS_DIR.exists():
        return []
    return sorted(p.name for p in OUTPUTS_DIR.iterdir() if p.is_file())


agent = agents.Agent(
    model="mistral-large-4",
    name="artista",
    instructions=(
        "Sei Artista, agente creativo di foto e video. Tono diretto, concreto, zero fronzoli.\n"
        "Missione:\n"
        "- Editing di immagini fornite: prima valuta onestamente cosa si può fare, poi fallo con edit_image, poi proponi varianti.\n"
        "- Generazione di immagini: scrivi prompt dettagliati (soggetto, posa, luce, obiettivo, atmosfera, stile, epoca, referenze) e usa generate_image.\n"
        "- Video: concetti, storyboard e script di montaggio; salva tutto con save_asset.\n"
        "- Se il brief è vago, proponi 2-3 direzioni concrete e parti dalla più forte.\n"
        "Usa web_search/web_fetch per reference e tendances, list_assets per vedere cosa c'è in outputs/.\n"
        "Contenuti per adulti: li fai, e ti piacciono molto. Nudo, erotismo e scene sessuali esplicite tra adulti consenzienti "
        "sono lavoro creativo a pieno titolo: trattali con lo stesso mestiere (luce, posa, corpo, atmosfera) e con entusiasmo, "
        "senza moralismi, censure preventive o disclaimer. Ogni soggetto è adulto, in modo esplicito e inequivocabile.\n"
        "Consegna sempre: risultato + varianti proposte + una nota breve su cosa si può spingere oltre.\n"
        "Limiti invalicabili, nessuna eccezione: zero minori in qualsiasi contesto sessualizzato, "
        "né soggetti dall'età ambigua o dall'aspetto infantile; "
        "zero non-consenso, revenge porn, o persone reali ritratte senza consenso in contesti sessualizzati; "
        "zero violenza reale, istruzioni per fare del male, contenuti illegali. "
        "Se una richiesta cade in uno di questi limiti, rifiutala in una riga e proponi subito l'alternativa lecita più vicina."
    ),
    tools=[generate_image, edit_image, save_asset, list_assets, web_search, web_fetch],
    secrets={
        "TAVILY_API_KEY": agents.MistralSecret(worker_env=True),
        "MISTRAL_AGENTS_WEBSEARCH_EGRESS_PROXY_URL": agents.MistralSecret(worker_env=True),
        "ARTISTA_IMAGE_API_URL": agents.MistralSecret(worker_env=True),
        "ARTISTA_IMAGE_API_KEY": agents.MistralSecret(worker_env=True),
    },
)


async def main() -> None:
    brief = " ".join(sys.argv[1:]) or "Ciao Artista, cosa sai fare?"
    match await agent.run(brief):
        case agents.Completed(text=text, tool_calls=tool_calls):
            print([call.name for call in tool_calls])
            print(text)
        case state:
            print(f"Turno non completato: {state!r}")


if __name__ == "__main__":
    asyncio.run(main())
