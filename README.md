![EXPORT AI AGENTS — make AI work your way](images/cover.png)

# EXPORT AI AGENTS

**English** · [Русский](README.ru.md)

A kit of rules and settings for your AI assistant: Codex, Claude, Antigravity or an ordinary AI chat.
You answer questions on a page, and the AI adjusts to you: how it talks, when it asks for permission, how it shows tables and progress.
Nothing changes without your "yes".

**Current version: EAIA 1.4.0** · [Download](../../releases/latest) · [What is new](../../releases) · [Leave feedback](../../issues/new/choose)

## How it works
![Answer the questions, copy the message, paste it into your AI chat, say yes](images/steps.png)

## What is inside
![The main parts of the kit](images/inside.png)

| Part | What it is responsible for | On by default |
|---|---|---|
| **Rules** | How the AI answers: plain words, the conclusion first, the length and language you chose | yes |
| **Safety** | Money, passwords and personal data only after your "yes". Things you do not need are moved to a `TO DELETE` folder, only you empty it | yes |
| **Tables** | How options, results in numbers and the progress of a big job look: a plain table or cards with colour | plain table |
| **Skills** | Ready instructions: plan first, research with sources, handoff to a new chat, splitting into tasks, review | no |
| **Restore points** | A Git snapshot of your project before a big change, and the way back | yes, if you have Git |
| **Long memory** | Short facts about you and your work in plain files on your computer. A new chat reads the list, "forget this" takes a fact away | no |
| **Updates** | Finds out the number of the latest version once a day and shows what changed | yes |
| **Look of Orca** | Numbers and signs on the tabs of the Orca app: working, waiting for you, done | no |
| **Kill Switch** | Windows: the chosen apps cannot go online outside your VPN. There is no VPN in the kit | no |
| **Password vault** | Windows: you type a password in a local window, the AI uses it and does not see it in the chat | no |

## How to install
**With an AI on your computer.** Copy this message to it:

```
Set me up with the kit export-ai-agents/Export-AI-Agents from GitHub.
1. Download two files from the latest release (Releases): Export-AI-Agents.zip and release.json.
2. Compare the size and SHA-256 of the archive with release.json. They differ - stop.
3. Unpack the archive into a new empty folder and read README.md inside.
4. Open the page START.html for me. Do not install anything without my "yes".
```

**By yourself.** Open [Releases](../../releases/latest), download `Export-AI-Agents.zip`, unpack it and open `START.html`. The page speaks seven languages.

**Only an AI website so far.** Open the page and choose "Help me install an app" on the first step.

Installing into a program needs Python 3.9 or newer. An ordinary chat does not need it.

## Your computer, your yes
![What the kit does, does not do and what you can do](images/safety.png)

Before the installation the AI shows a list: which files change, where the copies are and how to bring everything back.
How to report a hole — in [SECURITY.md](SECURITY.md).

## How updates look
Every version has a page in [Releases](../../releases). On top is a cover with the number and how much is new, changed and fixed. Below it are the changes in plain words and the checksum of the archive.

- The number `EAIA 1.2.3`: the second digit is a big update, the third is a small one.
- With updates switched on the kit opens the page "what changed" by itself. No news — it stays silent.
- It installs only after your "yes". The previous version can be brought back.
- No data about you is sent. GitHub, like any website, sees the address of your computer.

## How to change the settings
Write "my settings" to your AI. A page opens, already filled in with what is set now. You change what you need and see "before → after", and nothing is written without your "yes".
You can also name the change at once: "answer me briefly". An update keeps your choices and the lines you edited by hand.

## Feedback
Write `/exporttest` to your AI and choose the quick feedback. It makes a file without your name, paths and the texts of your rules and shows it to you. Read it again before sending, then open [a new issue](../../issues/new/choose).

❗ Do not publish passwords, keys, `vless://` links, the file `profile.json` and the texts of your rules.

## What lies here
| Folder | What it is |
|---|---|
| `ai-rules-kit` | the same kit unpacked: every file can be read before the installation |
| `dist` | the ready archive and its description with the checksum |
| `ci` | the check that GitHub runs on Windows, macOS and Linux before every release |
| `images` | the pictures of this page and of the releases |

Terms of use — in [LICENSE.md](LICENSE.md): free for personal and work use, no selling and no republishing.
