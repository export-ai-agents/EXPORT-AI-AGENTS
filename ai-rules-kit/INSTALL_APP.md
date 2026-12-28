# A program for the computer
For a person who has only the website of an AI so far. A program sees folders, and the rules work in it all the time.
Assistant, guide the person one step at a time: one step is one message, in the person's language. The facts come from the official pages on 24.12.2026. If a page says something else, trust the page and say so.

## The order
1. Find out what is already installed. If you work on the computer, look yourself and change nothing. If you work on a website, ask.
2. There is no Codex, Claude Code or Antigravity: offer one program from the table below, for the AI the person already uses. Do not offer a shell yet.
3. One of them is there: a second one is not needed. Ask whether the person wants a shell: section "A shell".
4. Installed: section "After the installation".

## Which program fits
| The person's AI | Program | Plan | Windows, winget package | Official page |
|---|---|---|---|---|
| ChatGPT | ChatGPT for the computer, with the section Codex inside | The free plan works too | `OpenAI.ChatGPT` | https://chatgpt.com/download |
| Claude | Claude for the computer, with the tab Code inside | Needs a Pro plan or higher | `Anthropic.Claude` | https://claude.com/download |
| Gemini | Antigravity | There is a free plan | `Google.Antigravity` | https://antigravity.google/download |

No AI at all yet: advise ChatGPT, the free plan is enough. On macOS and Linux install from the official page.

## Who installs
- **You work on the person's computer**: offer to install it yourself. Show the name of the program, the developer, the source and the exact command. Ask: "Shall I install it myself? (yes / no)".
  On Windows there is one command: `winget install --id <package> -e --source winget`. After a "yes" run only the command you showed. After a "no" give the link and the steps.
- **You work on a website**: you cannot run a command on the person's computer, so say that. Give the official link. If the person wants a command, give one, and they paste it into the Terminal themselves.
- Every program needs its own "yes". Consent to one does not allow another one, a shell or Python.
- The person accepts the developer's agreement: show it and wait for the answer.
- Do not ask for passwords, codes and card data. The person signs in to the program themselves. Do not choose or pay for a paid plan.
- It did not work: show the error in words and give the official link. Do not offer other sites, archives or "cracked" versions.

## After the installation
1. Check that the program is installed: on Windows `winget list --id <package> -e`. Ask the person to open it and sign in to their account.
2. The person opens the folder of the kit in it:
   - ChatGPT: choose Codex in the sidebar and open the ai-rules-kit folder from the unpacked archive.
   - Claude: open the Code tab at the top of the sidebar, choose Local and the ai-rules-kit folder from the unpacked archive.
   - Antigravity: create a project and add the ai-rules-kit folder from the unpacked archive to it.
3. The setup page is already done: the person pastes the ready message there. If not, the program opens `START.html`.
4. Then go to `START_HERE.md`, section "An agent with access to the computer".

## Python
The programs of the kit need Python 3.9 or newer. Check `python --version`, on Windows also `py --version`.
It is not there: explain what it is for and ask for a separate "yes". Windows: `winget install --id Python.Python.3.13 -e --source winget`, the kit was checked on this version. Other systems: https://www.python.org/downloads/.
After the installation open a new terminal window and check again. If the person refused, work by `ONEFILE_PROMPT.md`, without an installation.

## A shell, if the person wants one
A shell (harness) shows several assistants in one window. It has no AI of its own: first there must be an installed assistant the person is already signed in to.
| Shell | Developer | Windows, winget package | Official page |
|---|---|---|---|
| Orca (advised) | Stably AI | `StablyAI.Orca` | https://orca.dev/download |
| T3 Code | T3 Tools | `T3Tools.T3Code` | https://t3.codes/download |

A shell starts an assistant with a command in the terminal. The programs ChatGPT and Claude for the computer may be installed without such a command. Check before installing the shell:
- ChatGPT: Codex CLI, `OpenAI.Codex`. Check it with `codex --version`.
- Claude: Claude Code, `Anthropic.ClaudeCode`. Check it with `claude --version`.
There is no command: this is one more program, and it needs its own "yes". Other assistants are in the list on the page of the shell.
After installing the shell check which settings folder the assistant sees inside it: `START_HERE.md`, section "If the person works through a shell".
