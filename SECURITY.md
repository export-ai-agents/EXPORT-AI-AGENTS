# Security

You found a hole: the kit lets a deletion through, shows a password, or the Kill Switch says "on" while a program goes past the VPN.
Do not describe the way in a public discussion. Open the tab **Security → Report a vulnerability** of this repository.
No such tab? Create an Issue with the one phrase "I found a security problem", without details.

## What the kit does and does not do
- It does not send data. The only scheduled request to the internet asks GitHub for the number of the newest version, and only if you chose that.
- The check of the VPN module opens several sites, only when you start it yourself. Which ones is written in the `README.md` of the module.
- An update compares the SHA-256 of the archive with the description of the release. This protects from a file damaged on the way. It does not protect from a break-in into the repository itself, so the kit installs nothing without your "yes".

Fixes come out only for the newest version.
