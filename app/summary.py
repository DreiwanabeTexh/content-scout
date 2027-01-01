"""Optional in-app summary, using whichever API key the user put in .env."""
import httpx

from . import idea_file
from .config import ENV, UserError

# provider: (name shown, key in .env, default model, setting that changes the model)
PROVIDERS = {
    "gemini": ("Gemini", "GEMINI_API_KEY", "gemini-3.8-flash", "GEMINI_MODEL"),
    "claude": ("Claude", "ANTHROPIC_API_KEY", "claude-opus-5-6", "ANTHROPIC_MODEL"),
    "openai": ("OpenAI", "OPENAI_API_KEY", "gpt-6.2-sol", "OPENAI_MODEL"),
}
TIMEOUT = httpx.Timeout(300, connect=20)


def provider() -> dict | None:
    chosen = ENV.get("SUMMARY_PROVIDER", "").lower()
    for pid in ([chosen] if chosen in PROVIDERS else PROVIDERS):
        name, key, model, setting = PROVIDERS[pid]
        if ENV.get(key):
            return {"id": pid, "name": name, "model": ENV.get(setting) or model}
    return None


def _post(url: str, headers: dict, body: dict, name: str) -> dict:
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise UserError(f"Could not reach {name}. Check your internet connection.") from e
    if r.status_code != 200:
        raise UserError(_status(name, r.status_code))
    return r.json()


def _status(name: str, code: int | None) -> str:
    if code in (401, 403):
        return f"{name} rejected the API key. Check it in the .env file, then restart the app."
    if code == 404:
        return f"{name} does not know the chosen model. Check the model name in the .env file."
    if code == 429:
        return f"{name} says you reached a limit or have no credit left. Try again later."
    return f"{name} could not write the summary (error {code}). Try again later."


def _gemini(system: str, text: str, model: str, key: str) -> str:
    data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                 {"x-goog-api-key": key},
                 {"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": text}]}]}, "Gemini")
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _openai(system: str, text: str, model: str, key: str) -> str:
    data = _post("https://api.openai.com/v1/responses", {"Authorization": f"Bearer {key}"},
                 {"model": model, "instructions": system, "input": text, "store": False}, "OpenAI")
    return "".join(c.get("text", "") for item in data.get("output", []) if item.get("type") == "message"
                   for c in item.get("content", []) if c.get("type") == "output_text")


def _claude(system: str, text: str, model: str, key: str, http_client=None) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com", http_client=http_client)
    try:
        with client.beta.messages.stream(
            model=model, max_tokens=64000, system=system,
            messages=[{"role": "user", "content": text}],
            # If a safety check wrongly declines a topic, another Claude model answers instead.
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
    except anthropic.APIStatusError as e:
        raise UserError(_status("Claude", e.status_code)) from e
    except anthropic.APIConnectionError as e:
        raise UserError("Could not reach Claude. Check your internet connection.") from e
    if message.stop_reason == "refusal":
        raise UserError("Claude declined to summarize this video. The idea file still works.")
    return "".join(b.text for b in message.content if b.type == "text")


def summarize(record: dict) -> dict:
    """Returns {"text", "by"}. Raises UserError when there is no key or the service fails."""
    who = provider()
    if not who:
        raise UserError("Add an API key to the .env file to get summaries inside the app.")
    system = (idea_file.PROMPTS / "summary.md").read_text(encoding="utf-8")
    call = {"gemini": _gemini, "claude": _claude, "openai": _openai}[who["id"]]
    text = call(system, idea_file.material({**record, "summary": None}), who["model"],
                ENV[PROVIDERS[who["id"]][1]]).strip()
    if not text:
        raise UserError(f"{who['name']} returned an empty summary. Try again.")
    return {"text": text, "by": f"{who['name']} ({who['model']})"}
