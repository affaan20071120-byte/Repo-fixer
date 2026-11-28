import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from agent import RepoFixer


def main():
    load_dotenv()
    ap = argparse.ArgumentParser(description="RepoFixer - autonomous SWE agent on Gemma 4")
    ap.add_argument("--repo", required=True, help="Path to the repository")
    ap.add_argument("--issue", required=True, help="Issue text, or @path/to/issue.md")
    ap.add_argument("--model", default="gemma-4-31b-it",
                    choices=["gemma-4-31b-it", "gemma-4-26b-a4b-it"])
    ap.add_argument("--max-steps", type=int, default=20)
    ap.add_argument("--embeddings", action="store_true",
                    help="Use Gemini embeddings for semantic search (default: TF-IDF)")
    ap.add_argument("--out", default="repofixer.patch")
    a = ap.parse_args()

    if not os.getenv("GEMINI_API_KEY"):
        sys.exit("Set GEMINI_API_KEY (get one at https://aistudio.google.com/apikey)")

    issue = Path(a.issue[1:]).read_text() if a.issue.startswith("@") else a.issue
    agent = RepoFixer(a.repo, model=a.model, max_steps=a.max_steps, use_embeddings=a.embeddings)
    result = agent.run(issue)

    if not result:
        print("\n[RepoFixer] No validated patch was submitted.")
        diff = agent.tools.git_diff()
        if not diff.startswith("No"):
            print("Unvalidated working changes (NOT submitted):\n" + diff)
        sys.exit(1)

    Path(a.out).write_text(result["patch"])
    print("\n" + "=" * 70)
    print(f"ROOT CAUSE:\n{result['root_cause']}\n")
    print(f"SUMMARY:\n{result['summary']}\n")
    print(f"VALIDATION:\n{result['validation']}\n")
    print(f"FILES: {', '.join(result['files'])}")
    print(f"Patch written to {a.out}")


if __name__ == "__main__":
    main()
