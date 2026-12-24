import argparse
import json

from assistant import PolicyPilot
from config import load_env
from documents import load_document
from llm_client import create_llm_client


def main():
    load_env()
    parser = argparse.ArgumentParser(description="PolicyPilot smart insurance assistant")
    parser.add_argument("query", nargs="?", help="Insurance question")
    parser.add_argument("--role", default="policy_staff")
    parser.add_argument("--document")
    parser.add_argument("--policy-number")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    query = args.query or input("Question: ").strip()
    document = load_document(args.document) if args.document else None
    assistant = PolicyPilot(create_llm_client())
    result = assistant.run(args.role, query, document=document, policy_number=args.policy_number)
    print(json.dumps(result, indent=2) if args.as_json else result["answer"])


if __name__ == "__main__":
    main()
