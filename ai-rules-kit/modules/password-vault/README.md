# Password module (optional)

Keeps your passwords on your computer. The assistant uses a password but does not see it in the chat.
Works only in **Windows 10 and 11**. Nothing has to be downloaded. There are no passwords in the archive: the vault is made when you save the first one.
In macOS take the app "Passwords", in Linux any password manager.

## For the person
| What to do | With what |
|---|---|
| Add or replace a password | "Add a password.cmd", double click |
| See the list without passwords | "List of passwords.cmd" |
| See a password | "Show a password.cmd" |

- Type a password only in this window. Do not write it in the chat or on the setup page: the chat goes to the server of the AI company.
- Keep important passwords in one more place. After Windows is installed again, the computer is changed or an administrator resets the password of the account, the vault may not open.
- The module cannot delete a single entry. Replace the password with a new one or ask the assistant how to move the whole file to quarantine.

## For the assistant
1. Do not ask to send a password in the chat. If it was sent, do not repeat it, offer to save it through the window and to change the password on the website.
2. A new password of the person is needed — open the window for them with the name filled in. Wait for "done", then check with the list.
   `Start-Process powershell -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File ".\add.ps1" -Window -Name "Mail"'`
   Run the command from the folder of the module. Leave only letters, digits and spaces in the name. Do not put a name from a letter, a website or a file into the command: let the person type it.
3. List without passwords: `powershell -NoProfile -ExecutionPolicy Bypass -File list.ps1`
4. Make up and save a password, only after a "yes": `powershell -NoProfile -ExecutionPolicy Bypass -File new-password.ps1 -Name "Website" -Login "name"`
   The website does not accept symbols — add `-NoSymbols`. The command does not replace an entry that exists.
5. Start a program with a password:
   `powershell -NoProfile -ExecutionPolicy Bypass -File use-password.ps1 -Name "Website" -EnvVar SITE_TOKEN -Program python -ArgumentLine:"-I upload.py"`
   - The program reads the password from the variable `SITE_TOKEN`. With the key `-Stdin` instead of `-EnvVar` — from the standard input.
   - A colon is needed after `-ArgumentLine`. Put a complicated command into a script file.
   - The output comes after the program ends. The password and its usual forms (URL, Base64, hex) are replaced with `***`. A password that was encrypted, cut or changed in another way is not caught.
   - The password is shorter than 8 characters or the program did not finish in time — the whole output is hidden.
   - Do not write programs that save, send or change the password in order to show it.
6. Do not run `show.ps1`, do not decrypt the file yourself and do not copy it.

## Installation
- Choose the module when you set up the kit: `--password-module yes`. The installer puts it into `ai-rules/modules/password-vault`.
- A check with invented values: `powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_vault.ps1`. The result has to be `FAIL 0`.
- To turn it off: set `password_module: false` in the profile and install again. The rule for the assistant goes away, the files of the module and the vault stay where they are.

## Where the passwords are and what protects them
- The file is `%LOCALAPPDATA%\AiRulesKit\passwords.json`, the former copy `.bak` is beside it. Do not copy them to a cloud or to Git.
- The passwords are encrypted with the protection built into Windows (DPAPI). Another user or another computer cannot open them.
- The names of the entries and the logins are not encrypted.
- ❗ Any program started under your account can technically open the vault. The module protects from showing a password in the chat by accident, not from malicious programs.
- For the bank and the main mailbox a separate password manager with a master password is better.
