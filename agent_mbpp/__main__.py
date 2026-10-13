from dotenv import load_dotenv
from .parsing import Args, get_args, get_api_keys
from .llm import LLM
from agent_mbpp.error import AgentError


def main():
    if not load_dotenv(".env"):
        raise RuntimeError("Could not load .env file.")
    args: Args = get_args()
    api_keys = get_api_keys(args.provider_url)
    model: LLM = LLM(model_name=args.model_name,
                     provider_url=args.provider_url,
                     api_keys=api_keys)


if __name__ == "__main__":
    try:
        main()
    except AgentError as e:
        print(e)
    # except Exception as e:
    #     print(f"An unexpected error occurred: {e}")
