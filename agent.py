import time

from google import genai
from google.genai import errors, types

from prompts import SYSTEM_PROMPT, build_task_message
from tools import TOOL_DECLARATIONS, RepoTools


class RepoFixer:
    def __init__(self, repo: str, model: str = "gemma-4-31b-it", max_steps: int = 60,
                 use_embeddings: bool = False, temperature: float = 0.2):
        self.client = genai.Client()  # reads GEMINI_API_KEY from the environment
        self.model = model
        self.max_steps = max_steps
        self.tools = RepoTools(repo, client=self.client, use_embeddings=use_embeddings)
        self.config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
            temperature=temperature,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    def _generate(self, contents):
        for attempt in range(6):
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=contents, config=self.config)
            except errors.APIError as e:
                if getattr(e, "code", None) in (429, 500, 503) and attempt < 5:
                    wait = 2 ** attempt * 2
                    print(f"[api] {e.code}; retrying in {wait}s")
                    time.sleep(wait)
                    continue
                raise

    def run(self, issue: str):
        overview = self.tools.list_files(".", 2)
        contents = [types.Content(role="user",
                                  parts=[types.Part(text=build_task_message(issue, overview))])]
        idle = 0

        for step in range(1, self.max_steps + 1):
            resp = self._generate(contents)
            cand = resp.candidates[0] if resp.candidates else None
            if cand is None or cand.content is None or not cand.content.parts:
                idle += 1
                if idle > 3:
                    break
                contents.append(types.Content(role="user", parts=[types.Part(
                    text="Empty response. Continue the workflow using tools.")]))
                continue

            contents.append(cand.content)
            for p in cand.content.parts:
                if p.text and not getattr(p, "thought", False):
                    print(f"\n[step {step}] {p.text.strip()}")

            calls = [p.function_call for p in cand.content.parts if p.function_call]
            if not calls:
                idle += 1
                if idle > 3:
                    print("[agent] Model stopped calling tools.")
                    break
                contents.append(types.Content(role="user", parts=[types.Part(
                    text="No tool was called. Continue the workflow with tools. "
                         "When the fix is validated by tests, call submit_patch.")]))
                continue
            idle = 0

            remaining = self.max_steps - step
            out_parts = []
            for fc in calls:
                args = dict(fc.args or {})
                print(f"  -> {fc.name}({', '.join(f'{k}={str(v)[:60]!r}' for k, v in args.items())})")
                result = self.tools.dispatch(fc.name, args)
                if remaining <= 5:
                    result += (f"\n\n[BUDGET] {remaining} steps left. Converge: validate and "
                               "submit_patch, or report what is blocking.")
                out_parts.append(types.Part.from_function_response(
                    name=fc.name, response={"result": result}))
            contents.append(types.Content(role="user", parts=out_parts))

            if self.tools.submitted:
                return self.tools.submitted

        return None
