from openai import OpenAI
from dotenv import load_dotenv
import os

def main():
    load_dotenv()
    print("Hello from helvox!")
    
    client = OpenAI(
        base_url="https://api.infomaniak.com/2/ai/114581/openai/v1",
        api_key=os.environ["INFOMANIAK_KEY"],
    )
    r = client.chat.completions.create(
        model="swiss-ai/Apertus-v1.5-70B",
        messages=[{"role": "user", "content": "Bonjour!"}],
    )
    print(r.choices[0].message.content)


if __name__ == "__main__":
    main()
