from groq import Groq


def generate_groq_response(api_key: str, model: str, prompt: str, context: str | None) -> str:
    client = Groq(api_key=api_key, max_retries=0, timeout=30.0)
    completion = client.chat.completions.create(
        model=model,
        temperature=0.2,
        max_tokens=1200,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an assistant for testing market-analysis prompts. "
                    "Use only facts supplied by the user, identify uncertainty, and never "
                    "claim to have live market data or provide personalized financial advice."
                ),
            },
            {
                "role": "user",
                "content": f"Context:\n{context or 'No context supplied.'}\n\nPrompt:\n{prompt}",
            },
        ],
    )
    return completion.choices[0].message.content or ""
