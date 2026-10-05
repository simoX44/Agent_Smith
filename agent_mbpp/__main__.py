from dotenv import load_dotenv
from .parser import Args, get_args
from .llm import LLM, LLMError
import os


def main():
    if not load_dotenv(".env"):
        raise RuntimeError("Could not load .env file.")
    args: Args = get_args()
    model: LLM = LLM(model_name=args.model_name,
                     provider_url=args.provider_url,
                     api_key=os.environ.get("OPENROUTER_API_KEY"))
    response = model.test()
    print(response)


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        print(e)
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
