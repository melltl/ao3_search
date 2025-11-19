import os
import json
from openai import OpenAI

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4")

if not OPENAI_API_KEY:
    raise EnvironmentError("Please set the OPENAI_API_KEY environment variable")

# instantiate the modern client
client = OpenAI(api_key=OPENAI_API_KEY)


def extract_criteria(user_text: str) -> dict:
    """Send the user's free text to OpenAI and expect a JSON with structured search criteria.

    Uses the OpenAI Python >=1.0 interface (client.chat.completions.create).

    Returns a dict with keys like: ship (str), tags (list), tropes (list), tone (list), ending (str)
    """

    system = (
        "Você é um assistente que converte pedidos livres de fanfics em critérios de busca JSON. "
        "Receba um texto em português e responda SOMENTE com um JSON válido com os campos:\n"
        "- ship: string (se houver)\n"
        "- tags: lista de strings (tags desejadas, p.ex. angst, fluff, enemies to lovers)\n"
        "- rating: string opcional (e.g. 'Mature', 'Teen')\n"
        "- length: string opcional (e.g. 'short','medium','long')\n"
        "- ending: string opcional (e.g. 'happy ending', 'angst but happy ending')\n"
        "- language: string opcional\n"
        "- extra: lista de strings para outros requisitos\n"
        "Se um campo não for mencionado, retorne null ou lista vazia conforme apropriado."
    )

    prompt = f"Converta o texto do usuário em critérios JSON. Texto: '''{user_text}'''"

    resp = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        temperature=0.0,
        max_tokens=400,
    )

    # extract content robustly
    try:
        # The response object may be a mapping or an object with attributes.
        content = None
        # Obtain choices robustly
        choices = None
        if isinstance(resp, dict):
            choices = resp.get("choices", [])
        else:
            choices = getattr(resp, "choices", None) or []

        if choices and len(choices) > 0:
            choice0 = choices[0]
            # message may be a dict or an object
            if isinstance(choice0, dict):
                message = choice0.get("message")
                if isinstance(message, dict):
                    content = message.get("content")
            else:
                message = getattr(choice0, "message", None)
                if message is not None:
                    content = getattr(message, "content", None)

        if content is None:
            # fallback to stringifying the whole response
            content = str(resp)
    except Exception:
        content = str(resp)

    # Try to parse JSON out of the response. The model is asked to return only JSON but be defensive.
    # First attempt: direct json.loads
    try:
        data = json.loads(content)
    except Exception:
        import re
        import ast

        # Find all brace-delimited substrings (non-greedy) and try to parse each as JSON.
        candidates = re.findall(r"\{.*?\}", content, re.S)
        data = None
        for cand in candidates:
            try:
                data = json.loads(cand)
                break
            except Exception:
                # try parsing as Python literal (allows single quotes)
                try:
                    data = ast.literal_eval(cand)
                    # ast.literal_eval may return e.g. dict with Python types -> normalize by dumping/loading
                    data = json.loads(json.dumps(data))
                    break
                except Exception:
                    continue

        if data is None:
            # Could not find a valid JSON-like substring
            raise ValueError(f"Não foi possível entender a resposta do OpenAI como JSON. Raw content:\n{content}")

    # Normalize
    normalized = {
        "ship": data.get("ship") if data.get("ship") else None,
        "tags": data.get("tags") or [],
        "rating": data.get("rating"),
        "length": data.get("length"),
        "ending": data.get("ending"),
        "language": data.get("language"),
        "extra": data.get("extra") or [],
    }

    return normalized
