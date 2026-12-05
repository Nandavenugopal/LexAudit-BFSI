from pathlib import Path
from dotenv import load_dotenv
import os
import sys

load_dotenv(dotenv_path=Path.cwd() / ".env", override=True)

api_key = os.getenv("OPENAI_API_KEY", "").strip()
model = os.getenv("OPENAI_MODEL", "").strip() or "gpt-6.2-sol"

if not api_key or api_key == "PASTE_YOUR_SECRET_KEY_HERE":
    print("FAILED: OPENAI_API_KEY is missing or is still a placeholder.")
    sys.exit(1)

print("API key present: YES")
print("Configured model:", model)

try:
    from openai import OpenAI
    client = OpenAI(api_key=api_key, timeout=45.0, max_retries=1)
    response = client.responses.create(
        model=model,
        input="Reply with exactly: LEXAUDIT_M13_CONNECTION_OK"
    )
    print("API request: SUCCESS")
    print("Model returned:", response.model)
    print("Response:", response.output_text.strip())
except Exception as exc:
    print("API request: FAILED")
    print("Error type:", type(exc).__name__)
    print("Error:", str(exc)[:1200])
    sys.exit(2)
