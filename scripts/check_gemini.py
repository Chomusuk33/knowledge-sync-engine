
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing!")

client = genai.Client(api_key=api_key)

try:
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents="Say hello and introduce yourself in one sentence."
    )

    print("Gemini API connection successful!")
    print(f"Response: {response.text}")

except Exception as error:
    print(f"Gemini API connection failed: {error}")

finally:
    client.close()
