from dotenv import load_dotenv
from .parsing import Args, get_args
from .llm import LLM, LLMError


def main():
    if not load_dotenv(".env"):
        raise RuntimeError("Could not load .env file.")
    args: Args = get_args()
    model: LLM = LLM(model_name=args.model_name,
                     provider_url=args.provider_url)


if __name__ == "__main__":
    try:
        main()
    except LLMError as e:
        print(e)
    # except Exception as e:
    #     print(f"An unexpected error occurred: {e}")
