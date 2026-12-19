
import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("OPENAI_API_KEY is missing!")

client = OpenAI(api_key=api_key)

try:
    models = client.models.list()

    print("OpenAI API connection successful!")
    print(f"Available models: {len(models.data)}")

except Exception as error:
    print(f"OpenAI API connection failed: {error}")
