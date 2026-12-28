# RepoFixer v26

### An AI-powered coding assistant that understands your code, identifies problems, and helps you fix them.

RepoFixer is an AI-powered software development assistant built with Python, HTML, CSS and JavaScript, powered by Google's Gemini models.

Instead of simply generating code from a prompt, RepoFixer analyzes your selected project files, understands your instructions, identifies the relevant changes, and presents a structured preview before you decide to apply them.

It is designed to make code generation, debugging, project creation and code explanation easier through an interactive browser-based interface.

---

## Demo

<!-- Add your actual GIF at docs/assets/repofixer-demo.gif -->

![RepoFixer Demo](docs/assets/repofixer-demo.gif)

**The three-column interface:**

| The problem | The fix | The result |
|---|---|---|
| Understands the requested task and existing code | Presents proposed modifications and explanations | Shows the final changes, validation results and files ready to apply |

<!-- Add a full UI screenshot at docs/assets/repofixer-ui.png -->

![RepoFixer Interface](docs/assets/repofixer-ui.png)

*The screenshots above are placeholders until you add your own project screenshots or GIF.*

---

## Table of Contents

1. Overview
2. Key Features
3. How RepoFixer Works
4. Interface and Workflow
5. Supported Programming Languages
6. Technologies and Libraries
7. Project Architecture
8. Requirements
9. Installation
10. Configuration
11. Running RepoFixer
12. Available Options
13. Validation and Testing
14. Security and Safety
15. Limitations
16. Future Improvements
17. License

---

## 1. Overview

Traditional AI coding tools often generate code without fully considering the existing project structure or the developer's intention.

RepoFixer aims to improve this workflow by analyzing the selected files before proposing changes.

The developer describes what they want in natural language. RepoFixer then uses Gemini to interpret the request, analyze the supplied code, prepare a structured response, and display the proposed modifications.

The developer remains in control: changes are reviewed before being applied.

**Core objectives:**

- Understand natural-language programming instructions.
- Analyze existing source code and project structure.
- Identify errors and propose targeted fixes.
- Generate complete files and new projects.
- Display readable code differences.
- Validate proposed code where supported.
- Preserve original files through backups when applying changes.

---

## 2. Key Features

### 2.1 Multiple coding modes

RepoFixer supports four primary modes.

**Replace**

Replaces the selected file's existing program with a newly generated complete program.

**Fix**

Attempts to preserve existing working code while correcting the problematic sections.

**Project**

Creates new files for a new application, website or multi-file project.

**Explain**

Explains the selected code or answers a programming question without modifying the files.

### 2.2 AI-powered code understanding

RepoFixer uses Google's Gemini API to interpret instructions and generate code-related responses.

Examples of natural-language instructions include:

- Fix the login button because it does not respond.
- Correct the calculation in the billing function.
- Make the website layout responsive.
- Explain how this Python program works.
- Create a new application with separate files.

### 2.3 Three-column results interface

The interface organizes the workflow into three sections:

**The Problem**
- Understands the developer's request.
- Displays the interpreted requirements.
- Shows relevant error information and context.

**The Fix**
- Presents proposed code changes.
- Displays explanations and implementation steps.
- Shows additions and deletions in a readable diff.

**The Result**
- Displays the final proposed files.
- Shows validation information.
- Identifies files ready to be applied.

### 2.4 Visual code differences

RepoFixer uses colored diff rendering to distinguish:

- Green: added lines.
- Red: removed lines.
- Neutral: unchanged context.
- Highlighted sections: diff boundaries.

This makes reviewing modifications easier.

### 2.5 Code validation

Where supported, RepoFixer can perform checks such as:

- Syntax validation.
- Compiler checks.
- Project test execution.
- Program execution on a temporary copy.
- Rechecking changes after repairs.

### 2.6 Automatic backups

When changes are applied, RepoFixer maintains backups of original files in its backup directory.

### 2.7 Screenshot and image support

The browser interface supports attaching screenshots and selecting image files or image URLs as additional context.

### 2.8 Optional conversation memory

RepoFixer can retain previous request summaries to help understand follow-up instructions.

Memory can also be cleared using:

```bash
python repofixer.py --forget
```

### 2.9 Model selection and speed profiles

The application includes different speed/quality profiles and can discover available Gemini models for the supplied API key.

---

## 3. How RepoFixer Works

RepoFixer follows a structured development workflow.

```text
Developer Instruction
        |
        v
  Select Project Files
        |
        v
  Gemini API Analysis
        |
        v
 Understand the Request
        |
        v
 Analyze Existing Code
        |
        v
 Generate Proposed Changes
        |
        v
 Validate and Review
        |
        v
 Display Three-Column Results
        |
        v
 Developer Reviews Changes
        |
        v
       Apply
        |
        v
 Backups + Updated Files
```

The important design decision is that proposed modifications are displayed before the developer applies them.

---

## 4. Interface and Workflow

### Step 1 — Select files

Choose individual source files or a project folder.

### Step 2 — Describe the task

Enter an instruction describing the required change.

### Step 3 — Configure analysis

Select the coding mode, speed profile and available options.

### Step 4 — Analyze

RepoFixer sends the selected code and instructions to Gemini.

### Step 5 — Review

Inspect the problem analysis, proposed changes, explanations and validation results.

### Step 6 — Apply

Review the modifications and apply the changes you approve.

### Step 7 — Check the output

Review the updated files and backup information.

---

## 5. Supported Programming Languages

RepoFixer recognizes a broad range of source-code and project-file extensions.

| Category | Supported formats |
|---|---|
| Python | `.py` |
| JavaScript | `.js`, `.jsx` |
| TypeScript | `.ts`, `.tsx` |
| Web development | `.html`, `.htm`, `.css`, `.scss` |
| Java | `.java` |
| C | `.c`, `.h` |
| C++ | `.cpp`, `.cc`, `.cxx`, `.hpp` |
| C# | `.cs` |
| Go | `.go` |
| Rust | `.rs` |
| Ruby | `.rb` |
| PHP | `.php` |
| Kotlin | `.kt` |
| Swift | `.swift` |
| Shell scripting | `.sh`, `.ps1`, `.bat` |
| Perl | `.pl` |
| Lua | `.lua` |
| SQL | `.sql` |
| Configuration | `.json`, `.yml`, `.yaml`, `.toml`, `.ini`, `.cfg` |
| Markup | `.xml`, `.vue`, `.svelte` |
| Documentation | `.md`, `.txt` |

Additional special filenames include `Dockerfile`, `Makefile`, `requirements.txt` and `package.json`.

*Recognizing a file extension does not mean every language feature or framework is fully understood or validated.*

---

## 6. Technologies and Libraries

RepoFixer uses several technologies for its frontend, backend, AI integration, file management and code validation.

### 6.1 Main programming languages

| Technology | Purpose |
|---|---|
| Python | Main application logic, backend, file handling and AI integration |
| HTML5 | Structure of the browser interface |
| CSS3 | Styling, layouts, colors and responsive presentation |
| JavaScript | Frontend interactions, API requests, progress updates and dynamic rendering |

### 6.2 Python standard-library modules

The browser application does not require external Python packages for its own main implementation. It uses modules included with Python.

| Module | Purpose in RepoFixer |
|---|---|
| `ast` | Parses Python source code for syntax and structure analysis |
| `difflib` | Generates readable differences between code versions |
| `getpass` | Securely prompts for an API key in the terminal |
| `hashlib` | Generates hashes for file and validation caching |
| `importlib.util` | Checks whether Python modules are available |
| `json` | Handles structured data, API payloads and stored memory |
| `os` | File-system operations, environment variables and paths |
| `re` | Regular expressions for code and text analysis |
| `shutil` | File operations and locating external tools |
| `socket` | Checks local server port availability |
| `subprocess` | Executes tests, programs and external compilers |
| `sys` | Accesses Python runtime information and command-line arguments |
| `tempfile` | Creates temporary directories and working copies |
| `threading` | Manages background tasks and synchronization |
| `time` | Timing, delays and retry handling |
| `uuid` | Generates unique identifiers for jobs and operations |
| `webbrowser` | Opens RepoFixer automatically in the default browser |
| `concurrent.futures` | Runs background tasks using thread pools |
| `datetime` | Records timestamps for conversation memory |
| `http.server` | Hosts the local web application and its API |
| `urllib.error` | Handles HTTP-related errors |
| `urllib.parse` | Parses and encodes URLs and request parameters |
| `urllib.request` | Sends HTTP requests to external services, including Gemini |
| `threading.Timer` | Schedules delayed actions such as opening the browser |
| `tkinter` | Opens native file and folder selection dialogs |

**Why use the Python standard library?**

It keeps the browser application's own Python dependencies small and avoids requiring a large web framework.

### 6.3 Frontend technologies

**HTML5**

Used to create the interface structure, including:

- File selection areas.
- Input fields.
- Buttons.
- Configuration options.
- Progress panels.
- Result columns.
- Code previews.

**CSS3**

Responsible for:

- Layout and spacing.
- Interface styling.
- Diff colors.
- Progress indicators.
- Notifications.
- Responsive presentation.

**JavaScript**

Handles:

- User interactions.
- Browser-side file lists.
- API communication.
- Dynamic rendering.
- Progress polling.
- Diff visualization.
- Applying changes through the local API.
- Browser notifications and optional sound.

### 6.4 Backend technology

**Python HTTP Server**

RepoFixer uses Python's built-in HTTP server functionality rather than a separate web framework.

It provides:

- Local webpage delivery.
- API endpoints.
- File browsing requests.
- Analysis-job communication.
- Applying approved changes.

The interface communicates with the Python backend through HTTP requests on the local machine.

### 6.5 AI integration

**Google Gemini API**

Gemini is the AI engine responsible for interpreting instructions and generating proposed code changes.

The browser application communicates with Google's API through Python's built-in HTTP functionality.

API documentation:

[Google AI Studio – API Keys](https://aistudio.google.com/apikey)

[Gemini API Documentation](https://ai.google.dev/gemini-api/docs)

### 6.6 Optional CLI agent libraries

The separate command-line implementation included in the source files uses additional third-party packages.

| Package | Import | Purpose |
|---|---|---|
| `google-genai` | `google.genai` | Connects the CLI agent to Gemini and Gemma models |
| `python-dotenv` | `dotenv` | Loads environment variables from a `.env` file |

These packages are required for the separate `main.py` CLI implementation, not for the standalone browser application's own Python imports.

### 6.7 Code intelligence and indexing

The separate CLI agent also includes a custom code-indexing implementation.

It uses:

- Python `ast` for Python symbol extraction.
- Regular expressions for identifying symbols in other languages.
- TF-IDF-style scoring for text-based code search.
- Call relationships for finding related functions and methods.
- Optional Gemini embeddings for semantic search.

The default indexing approach is TF-IDF. Gemini embeddings can be enabled through the CLI option.

### 6.8 Optional validation tools

RepoFixer can interact with external development tools depending on the target project's language and configuration.

| Tool | Purpose |
|---|---|
| Pytest | Python project test execution |
| Node.js | JavaScript syntax checking and project workflows |
| GCC | C compilation and syntax checking |
| G++ | C++ compilation and syntax checking |
| Java JDK | Java compilation |
| Go | Go formatting and validation |
| PHP | PHP syntax checking |
| Ruby | Ruby syntax checking |
| Perl | Perl syntax checking |
| Lua | Lua syntax checking |
| Docker | Optional isolated execution environment |
| npm / Yarn / pnpm | JavaScript project test commands |
| Maven / Gradle | Java project test workflows |
| .NET SDK | .NET project test execution |
| Cargo | Rust project test workflows |

These are tools used to validate the developer's target project. They are not all dependencies that need to be installed to launch RepoFixer.

---

## 7. Project Architecture

### Browser application

```text
RepoFixer/
|
|-- repofixer.py
|   |-- Python application logic
|   |-- Gemini API communication
|   |-- File handling
|   |-- Code validation
|   |-- Backup management
|   |-- Local HTTP server
|   |
|   |-- Embedded HTML5
|   |-- Embedded CSS3
|   |-- Embedded JavaScript
|
|-- .repofixer/
|   |-- memory.json
|
|-- .repofixer_backup/
|   |-- Original file backups
|
|-- docs/
    |-- assets/
        |-- repofixer-demo.gif
        |-- repofixer-ui.png
```

### Separate CLI agent files

```text
RepoFixer/
|
|-- main.py
|-- agent.py
|-- tools.py
|-- code_index.py
|-- prompts.py
|-- .env
```

**Architecture explanation**

The browser application uses a locally hosted Python backend and a browser-based frontend.

The CLI implementation separates the AI agent, repository tools, code indexing and prompt instructions into individual Python modules.

---

## 8. Requirements

### Browser application

- Python 3.10 or newer.
- A modern web browser.
- An active internet connection for Gemini API requests.
- A Google Gemini API key.
- Tkinter support for native file and folder selection dialogs.

**External Python packages:** None required by `repofixer.py` itself.

Some Linux Python installations package Tkinter separately.

### Optional CLI implementation

If using the separate `main.py` implementation:

- Python 3.10 or newer.
- `google-genai`.
- `python-dotenv`.
- Gemini API key.

### Optional tools

- Docker Desktop: only when choosing the Docker execution option.
- Pytest: optional, only if your target project uses pytest.
- Language-specific compilers and test runners: only when validating projects that require them.

---

## 9. Installation

### Step 1 — Clone the repository

```bash
git clone YOUR_REPOSITORY_URL
cd RepoFixer
```

Replace `YOUR_REPOSITORY_URL` with your actual GitHub repository URL.

### Step 2 — Check Python

```bash
python --version
```

Use Python 3.10 or newer.

### Step 3 — Configure the API key

Get an API key from:

[Google AI Studio](https://aistudio.google.com/apikey)

The browser application asks for the API key in its interface.

### Step 4 — Start RepoFixer

```bash
python repofixer.py
```

Your default browser should open automatically.

---

## 10. Optional CLI Installation

For the separate command-line implementation, install its additional packages:

```bash
pip install google-genai python-dotenv
```

Create a `.env` file:

```env
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
```

Keep this file private and do not commit it to GitHub.

---

## 11. Running RepoFixer

### Browser application

```bash
python repofixer.py
```

The application runs locally at:

```text
http://localhost:8080
```

Keep the terminal window open while using the application.

Stop the application using:

```text
Ctrl + C
```

### Other commands

Display available options:

```bash
python repofixer.py --help
```

List available Gemini models:

```bash
python repofixer.py --models
```

Clear saved conversation memory:

```bash
python repofixer.py --forget
```

### CLI agent

Example:

```bash
python main.py --repo ./my-project --issue "Fix the login validation bug"
```

Use the CLI-specific options:

```bash
python main.py --help
```

The CLI implementation also supports options such as:

```bash
--model
--max-steps
--embeddings
--out
```

---

## 12. Available Options

The browser interface includes several configurable options.

| Option | Description |
|---|---|
| Coding mode | Replace, Fix, Project or Explain |
| Speed profile | Fastest, Balanced or Best quality |
| Code cleanup | Requests removal of unnecessary code |
| Explanations | Adds explanatory comments above changes |
| Run tests | Runs supported project tests on a temporary copy |
| Run program | Runs a selected program briefly on a temporary copy |
| Docker | Uses Docker for supported test and program execution |
| Conversation memory | Uses previous request summaries |
| Screenshots | Attaches visual context to the request |

---

## 13. Validation and Testing

RepoFixer is designed to check proposed modifications before they are applied.

Depending on the target project, its checks can include:

1. Syntax checks.
2. Compiler checks.
3. Existing project test execution.
4. Program execution.
5. Error-output inspection.
6. Rechecking after a repair.

**Important:** A successful syntax check does not guarantee that an entire application works correctly. Test results depend on the target project's environment, installed tools and available test cases.

Pytest is optional and is only needed when the target project uses pytest and you want RepoFixer to execute those tests.

---

## 14. Security and Safety

RepoFixer includes several precautions:

- Changes are presented for review before applying.
- Original files are backed up when changes are applied.
- File paths are checked against the selected project root in the CLI tool.
- Some potentially destructive shell commands are blocked by the CLI tool.
- Program execution can be performed on a temporary copy.
- Docker can be selected as an optional execution environment.

**Important security considerations:**

- Only analyze code you trust.
- Review generated modifications before applying them.
- Running untrusted code can still be dangerous.
- Docker is an additional isolation layer, not a guarantee of complete security.
- Do not publish your Gemini API key.
- The browser version stores the API key in browser local storage. Avoid using it on shared computers and clear the relevant browser data when necessary.

---

## 15. Limitations

RepoFixer has some practical limitations:

- AI-generated code can contain mistakes.
- Some project-specific frameworks may require additional setup.
- Compiler and test availability depends on the local environment.
- Not every supported extension receives full semantic analysis.
- Large projects may require selecting only the relevant files.
- Gemini API availability, quotas and model access depend on the user's Google account.
- Passing syntax checks does not prove functional correctness.

---

## 16. Future Improvements

Potential future development directions include:

- Separating the embedded frontend and backend into independent modules.
- Adding automated regression tests for RepoFixer's own features.
- Improving repository-wide dependency analysis.
- Expanding language-specific semantic analysis.
- Adding Git integration and change history.
- Improving API-key handling.
- Adding more advanced validation and test reporting.
- Supporting larger projects with more efficient indexing.
- Improving the review and diff experience.

---

## 17. License

Add your chosen open-source license here.

For example, if you decide to use the MIT License, include a `LICENSE` file containing the official MIT license text.

---

## Built With

- **Python** — Backend and application logic
- **HTML5** — Interface structure
- **CSS3** — Interface styling
- **JavaScript** — Frontend interactions
- **Google Gemini API** — AI-powered code analysis and generation
- **Python Standard Library** — HTTP server, file handling, threading and validation
- **Docker** — Optional execution isolation

---

**RepoFixer — Understand the problem. Review the fix. Control the result.**
