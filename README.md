# RepoFixer

RepoFixer is a local web app that uses Google Gemini to write, repair, and explain code in the files you choose. You describe what you want in any language. RepoFixer shows every change before it touches your files, and it backs up the old file when you click Apply. Optionally, it runs your tests and programs inside a Docker sandbox.

RepoFixer is one Python file, `repofixer.py`. It uses only the Python standard library, so there is nothing to install with pip.

## Contents

- What RepoFixer does
- Requirements
- Setup and first run
- Using RepoFixer step by step
- Choosing what happens to the old code
- Options explained
- Docker sandbox
- Command line
- Choosing a model
- Safety and backups
- Files and memory
- Troubleshooting
- Limitations

## What RepoFixer does

- Writes new code from a description, in any language. Typos are fine.
- Repairs broken code when you say fix, debug, error, or not working, and keeps everything that already works.
- Creates new files for a project, a website, an app, or a new file you name.
- Answers questions about your code without changing it.
- Checks each answer for syntax, for your requirements, and for the code level you chose.
- Runs your project's tests on a temporary copy, if the project has tests.
- Runs tests and programs inside Docker, if you choose that option.
- Removes lines that do nothing for the program, and lists every removal.
- Shows a colored diff of every change before anything is written.
- Keeps a backup of each file it replaces.

## Requirements

- Python 3.9 or newer from python.org. On Windows, tick "Add python.exe to PATH" during installation.
- A Gemini API key from aistudio.google.com/apikey
- A modern browser such as Chrome, Edge, or Firefox
- An internet connection, because Gemini writes the code

Optional tools:

- **Docker Desktop**, to run tests and programs in a sandbox. See Docker sandbox below.
- **Compilers and runtimes** for real syntax checks: GCC or G++ for C and C++, a Java JDK for Java, Node.js for JavaScript, and Go, PHP, Ruby, Perl, Bash, or Lua for their own checks. RepoFixer uses a simpler built-in check when a tool is missing.
- **pytest** for Python tests.

## Setup and first run

1. Put `repofixer.py` in a folder.
2. Open a terminal in that folder and run:

   ```
   python repofixer.py
   ```

3. Your browser opens at `http://localhost:8080`. If it does not open, type that address yourself.
4. Keep the terminal window open while you use RepoFixer.
5. Paste your Gemini API key into the **Gemini API key** box.

To stop RepoFixer, go to the terminal window and press Ctrl+C.

## Using RepoFixer step by step

1. **Add files.** Click **Browse files** to choose one or more files, or **Browse folder** to add every supported file in a folder. Folders such as `node_modules`, `venv`, and `build` are skipped.
2. **Describe the task.** Type what you want in the instruction box. If you have several files, name the one you mean, for example "in main.py, add a function that...". To give more context, paste an error message into the Error box or attach a screenshot.
3. **Choose a mode and a speed.** Leave "What to do with the existing code?" on Auto unless you want to force a mode. Balanced is a good default for most work.
4. **Click Analyze.** The progress panel shows five steps: Read files, Think, Write code, Check, and Ready. A timer counts up while RepoFixer works. When the code is ready, the panel turns green, a short notice appears, and the Apply button pulses.
5. **Review the result.** The three columns show:
   - **The problem:** what RepoFixer understood, the mode it chose, and any error it found.
   - **The fix:** a summary, the steps, what each new piece does, and anything removed or replaced.
   - **The result:** requirement checks, the log of checks that ran, and each changed file as a colored diff. A file marked "Not written" was left alone because the change would break it.
6. **Apply.** If you are happy with the result, click **Apply changes**. RepoFixer backs up the old files and then writes the new ones. If you are not happy, change your instruction and click Analyze again. Nothing is written until you click Apply.

## Choosing what happens to the old code

RepoFixer reads your words to decide what to do with the code already in the file. You can override this with the menu.

| Mode | When it is chosen | What happens |
|---|---|---|
| Replace | Any request for new code, such as "write", "create", "make a", "build", or "a program that..." | The old code in the file is removed and replaced by the complete new program. A backup is kept when you click Apply. |
| Fix | Words such as fix, fixes, debug, bug, error, errors, broken, crash, traceback, repair, not working, doesn't work, won't run, or nothing happens | Working code stays exactly as it is. Only the broken lines change. |
| New file or project | "new file", "separate file", "create a file", or website, web app, project, or several files (when several files are selected and none is named) | The selected files stay the same. New files are created in the same folder. |
| Question only | Only when you choose it in the menu | Nothing is changed. The answer appears in the summary and steps. |

Things to know:

- A request for a new program that contains the word "error", such as "a program that shows an error message", is treated as a fix. Choose **Replace** in the menu for that request.
- Words such as "add", "also", and "keep" do not keep the old code. If you want the working code kept, use Fix.
- Question only is never chosen from your words. Pick it in the menu when you only want an answer.
- If your request names a file, such as "in tools.py...", only that file is changed. Otherwise RepoFixer picks the most suitable selected file.
- Replace removes the entire old contents of the target file. The backup is the only copy of the old version, so keep it.

## Options explained

### Speed or quality

- **Fastest:** Gemini thinks very little and tries the Flash models first. Use it for small changes.
- **Balanced (default):** Gemini thinks for a limited time. Good for most tasks.
- **Best quality:** Gemini thinks as long as it needs. Use it for hard problems. It is the slowest option.

### Code level

- **Auto:** RepoFixer decides. Words such as "advanced", "complex", "production", or "robust" give advanced code. Words such as "simple", "basic", or "beginner" give simple code. Requests that mention functions, classes, or try/except give advanced code. Otherwise the code is simple.
- **Simple:** basic statements only, the way a beginner writes them. Variables, if/else, loops, print, and input. No new functions, classes, or try/except blocks.
- **Advanced:** functions, classes, and error handling where they help.

The code level applies to new code only. Existing functions and classes in a file are kept.

### How much explanation

- **Auto:** short for simple requests, step by step for complicated ones.
- **Simple:** always short.
- **Detailed:** always step by step.

### Checkboxes

- **Remember our conversation:** keeps a short history of your past requests, so follow-up requests such as "change it" make sense. The history is stored only on your computer. See Files and memory.
- **Clean up:** removes lines that do nothing for the program, such as unused counters, and unused functions in new Python files. Every removal is listed.
- **Add a short explanation comment:** adds a one-line comment above each change, in that file type's comment style.
- **Run the project's tests:** runs pytest, npm test, go test, cargo test, mvn test, gradle test, or dotnet test on a temporary copy, if the project has them. RepoFixer compares results before and after the change, so it reports only new failures.
- **Run my program briefly:** starts one program for up to 10 seconds on a temporary copy and reports whether it runs without crashing. RepoFixer asks you to confirm each time. Only run code you trust.
- **Use Docker:** runs tests and program runs inside a Docker container. See Docker sandbox below.
- **Play a short sound and show a notice when the code is ready:** turn this off if you do not want the sound.

### Errors, screenshots, and images

- Type an error message into the **Error** box, click **Attach screenshot**, or copy a screenshot with Win+Shift+S and press Ctrl+V anywhere on the page. You can attach up to four screenshots.
- If your request asks for a picture, RepoFixer looks for a free image on Wikimedia Commons and places it in the code. You can also add image files from your computer, or paste image links, one per line.

### Notes written in comments

If you write a plain-English comment in your code that asks for a change, such as `# make this print in red`, RepoFixer carries out the request. It then removes or updates that comment. Each note it handled is listed under "Notes you wrote in the code, now done".

## Docker sandbox

Docker lets RepoFixer run your tests and programs in an isolated container, so they cannot reach the internet or use much of your computer.

### What it does

When you tick **Use Docker for tests and program runs**:

- RepoFixer copies your project to a temporary folder.
- It runs the tests or your program inside a Docker container, with that temporary folder mounted inside it.
- The container has no network access, a memory limit of 768 MB, and one CPU.
- Your real project folder is never run directly. The temporary copy is deleted afterwards.

### Which images are used

| Language | Docker image |
|---|---|
| Python program | python:3.12-slim |
| JavaScript / npm | node:20-slim |
| Go | golang:1.22 |
| Rust | rust:1.78 |
| Java (Maven) | maven:3.9-eclipse-temurin-17 |
| Java (Gradle) | gradle:8-jdk17 |
| Java program | eclipse-temurin:17 |
| C and C++ | gcc:13 |
| C# / .NET | mcr.microsoft.com/dotnet/sdk:8.0 |
| Ruby | ruby:3.3-slim |
| PHP | php:8.3-cli |
| Perl | perl:5.38 |
| Bash | bash:latest |

### Things to know

- **Pytest always runs on your computer,** even when Docker is ticked. This is by design.
- **Syntax checks do not use Docker.** They use the tools installed on your computer, or the built-in check.
- **The first run is slow.** Docker downloads each image once, which needs an internet connection and can take several minutes. Later runs are much faster.
- **Docker Desktop must be running.** If it is installed but not started, the checks can report failures that are not about your code. Start Docker Desktop first, then run Analyze again.
- **If Docker is not installed,** RepoFixer writes a note in the Checks run log and continues without the checks.

### Setting up Docker Desktop

1. Download Docker Desktop from docker.com and install it.
2. Start Docker Desktop and wait until it says it is running.
3. On Windows, if it asks you to enable WSL 2, accept.
4. To check that it works, open a terminal and run `docker --version`.
5. In RepoFixer, tick **Use Docker for tests and program runs** before you click Analyze.

## Command line

```
python repofixer.py            start RepoFixer in your browser
python repofixer.py --models   list the Gemini models your key can use, strongest first
python repofixer.py --forget   clear the remembered conversation
python repofixer.py --help     show the list of commands
```

`--models` asks you to paste your key. The key is hidden as you type. You can also set the `GEMINI_API_KEY` environment variable first, and then RepoFixer does not ask.

## Choosing a model

RepoFixer asks Google which Gemini models your key can use, and it tries the strongest one first. If that model is busy or out of free quota, RepoFixer moves to the next one. Run `python repofixer.py --models` to see the list.

To use a specific model, change the `MODEL` line near the top of `repofixer.py`, for example:

```
MODEL = "gemini-2.5-pro"
```

## Safety and backups

- Nothing is written to your files until you click Apply.
- Before a file is replaced, its old version is copied to `.repofixer_backup/` inside your project folder. Each backup is stored in a folder named by date and time, such as `.repofixer_backup/20261128-143005/`.
- If a file changed after you clicked Analyze, Apply stops for that file and asks you to Analyze again.
- If a change would leave a file with a syntax error, RepoFixer does not write that file, and it explains why.
- RepoFixer runs your code only if you tick the program run box, and it asks first.
- Your API key is not written to any file. It is kept in your browser on this computer.
- RepoFixer runs only on your own computer. It is not a public website, so other people cannot use it.

## Files and memory

- `repofixer.py`: the whole program.
- `.repofixer_backup/`: created in your project folder when you apply changes. Your old files are kept here.
- `~/.repofixer/memory.json`: the remembered conversation, stored in your user folder. On Windows this is usually `C:\Users\YourName\.repofixer\memory.json`. Run `python repofixer.py --forget` to delete it.

## Troubleshooting

- **"Port 8080 is already in use."** An older RepoFixer is still running. Close its terminal window, or press Ctrl+C in it, and then start RepoFixer again.
- **"Cannot reach RepoFixer on this computer."** The terminal window was closed. Start `python repofixer.py` again, and then reload the page with Ctrl+F5.
- **"None of the Gemini models your key can use is available right now."** Your free daily quota is used up, or the key does not have access. Wait for the reset (usually midnight Pacific time), enable billing in Google AI Studio, or use a key from another Google project.
- **"Gemini error (401)" or "(403)".** The key is wrong, was deleted, or does not have access. Create a new key at aistudio.google.com/apikey.
- **"python is not recognized".** Python is not installed, or it was not added to PATH. Reinstall it from python.org and tick "Add python.exe to PATH".
- **"... is not installed, so the real compiler did not run."** This is a note, not an error. Install the tool named in the message if you want the real check, or continue with the built-in check.
- **Docker checks report failures you did not expect.** Docker Desktop may not be running. Start it, then run Analyze again.
- **The page does not respond after Analyze.** Press Ctrl+F5 to reload the page. Then check the terminal window for error messages.
- **Analysis takes too long.** Choose Fastest instead of Balanced or Best quality. If you use Docker, the first run is slow while images download.

## Limitations

- RepoFixer depends on Google's Gemini models, so the quality of each answer varies. Read every change before you apply it.
- It works on text files only. Each file found in a folder can be up to 200 KB, and one analysis can include up to 400,000 characters.
- Free Gemini keys have daily limits. If a limit is reached partway through, the message tells you.
- Project mode creates up to 8 new files per request.
- Real compiler and test checks run only when the matching tools are installed, or when Docker is ticked.
- Keep a copy of important projects before you apply changes. Git works well for this.
