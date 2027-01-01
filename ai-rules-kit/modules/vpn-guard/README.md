# VPN and Kill Switch module (optional)

Kill Switch — a ban on going to the internet past the VPN. The VPN drops — the chosen programs lose the internet instead of showing your usual address to websites.
Works only in **Windows 10 and 11**. Off by default. The module has no VPN of its own and no data of other people.
The version of the module is in the file `VERSION`. It is based on the VPN project of the authors of the kit: version 3.7.1, 25.12.2026. Only the general design was taken: there are no addresses, keys, names or lists of websites of the authors here.

## Do you need it
| Situation | What to do |
|---|---|
| There is no VPN | The module is not needed |
| The VPN program has a Kill Switch of its own | Turn that on. This module is not needed then |
| The VPN works as a browser extension | The module does not suit |
| A VPN program without a Kill Switch | Suits |
| There is a `vless://` link and proxies of your own | Suits, plus building a profile |

## For the person
| What to do | With what |
|---|---|
| Turn on | Turn the VPN on, then "Turn protection on.cmd" |
| Turn off, back to how it was | "Turn protection off.cmd" |
| See the state | "Protection status.cmd" |
| Check whether the VPN works | "Check VPN.cmd" |
| Turn off zapret or GoodbyeDPI if there is no voice in Discord | "Turn bypass off.cmd" |
| Bring them back as they were | "Bring bypass back.cmd" |
| Build a profile from your own link and proxies | "Enter VPN data.cmd" |

- The window shows your browsers, AI programs (Claude, ChatGPT and Codex, Antigravity, Cursor, Orca), Discord, Telegram and Spotify. You see which program goes past the VPN right now. You choose the numbers yourself.
- An AI in a closed program stops without the VPN. This is on purpose: its website does not see your usual address.
- A new choice does not silently open the former programs: the window lists them and asks. Two copies of one browser are closed together.
- Leave one browser without the protection: for websites that do not open through the VPN, and in case the VPN breaks.
- After turning it on check the chosen programs and answer "yes". No answer for 3 minutes — the new rules go away by themselves. The window was closed or the computer restarted — a one-time Windows task takes them away, within 6 minutes at the latest or at the start. The former confirmed protection stays.

## What changes on the computer
- Rules of the Windows firewall are added in the group `AiRulesKitVpnGuard`. They forbid the chosen programs public addresses through the cable, Wi-Fi and a mobile modem.
- Until you confirm there is a one-time task `AiRulesKitVpnGuardUndo`. It goes away after the answer.
- `%ProgramData%\AiRulesKitVpnGuard` holds a copy of the firewall before the changes, a test program (a copy of `curl` from Windows) and the number of the confirmed switch-on.
- ❗ Load the copy of the firewall only if the usual way of turning off did not help: it replaces all the rules of the computer.
- Not changed: settings of the VPN, DNS, the hosts file, rules of others. The home network and printers work.
- A service of another program changes in one case only: you answered "yes" to the question about zapret or GoodbyeDPI. Its former settings are in `%ProgramData%\AiRulesKitVpnGuard\bypass.json`.

- "Check VPN" opens Wikipedia, GitHub and Cloudflare through the VPN. The way for the voice is checked on the Google server `stun.l.google.com`. The VPN is off — it contacts nobody.
- A website that the VPN lets go past itself is not opened by "Check VPN", only named.
- The check while turning on contacts the public name server `1.1.1.1` (Cloudflare) once over the ordinary network. It sees your usual address. Websites you use through the VPN are not opened for the check.

## If zapret is installed
zapret and GoodbyeDPI get around blocking without a VPN: they replace the first packets of a connection. Together with a VPN zapret can break the voice in Discord: the chat works and the call says "No Route".
- **What was checked:** on one computer with zapret and a VPN the voice port did not answer once out of 24, after zapret was turned off it was 24 out of 24, and Discord connected. A long call, GoodbyeDPI and other VPN programs were not checked.
- **When it asks:** before "Turn protection on.cmd" and "Enter VPN data.cmd". The answer "no" or an empty one changes nothing.
- **What "Turn off" does:** writes down the former settings of the service, sets its start to manual and stops it. The files of the program stay. You give the permission of Windows.
- **After turning it off:** turn the VPN off and on again, the window checks it. The VPN was off — check later with "Check VPN.cmd". zapret helps some VPNs to open. It did not open — the window offers to bring everything back, or to bring zapret back without the one rule that breaks the voice.
- **Started not as a service but with a `.bat` file:** close its window yourself. The module does not close programs of others.
- **Without a VPN** Discord and YouTube may open only with zapret. You stopped using the VPN — start "Bring bypass back.cmd".

## What the module does not close
- zapret may come back by itself: its installer and a task in the Windows scheduler make the service or the start anew. The voice is gone again — start "Check VPN.cmd".
- Websites that the VPN program itself sends past the tunnel by its own list. "Check VPN" sees only the routes of Windows, not that list.
- Programs you did not choose. The built-in view of websites inside other programs too. Programs started by the AI (git, python, node) are not closed either.
- Addresses that the VPN program keeps in its exceptions, for example `1.1.1.1`: through them a program can find out the usual address.
- Requests for the names of websites (DNS): Windows sends them, not the browser. The provider may see the name of a website, but not the page.
- A computer that connects to the provider itself with a login (PPPoE). The module refuses to turn on.
- Websites that your VPN lets go past itself may not open in a protected browser. Often this is the name server `1.1.1.1`: if the browser itself is set to it, turn off "secure DNS" in the browser.
- ❗ Discord, Claude, ChatGPT, Orca, Opera and programs from the Microsoft Store change their folder after an update. The new version is not closed until you turn the protection on again. "Protection status" shows it: start it once a week.
- A new modem or another unusual adapter may not be covered. "Protection status" shows it: turn it on again.

## For the assistant
1. Ask first: is there a VPN, does it have a Kill Switch of its own. There is no VPN or no Kill Switch is needed — start nothing.
2. A look, only reading: `powershell -NoProfile -ExecutionPolicy Bypass -File look.ps1 -Json`. Show the person the programs and the reason of the refusal if `ready` is `false`. `past_vpn: true` — the program goes past the VPN now, say it in the first line. Say "on" only if `guard_on` is `true`; `guard_pending: true` — the person has not answered "yes" yet.
   The share in `percent` is the time on the screen according to Windows, approximate.
   `bypass` is zapret and similar programs: `state` can be `running`, `stopped`, `none` and `unknown`. `unknown` — it could not be checked, do not say "not found".
   `ask: true` — before setting up the VPN ask: "zapret works on your computer. Together with a VPN it can break the voice in Discord. Turn it off? It can be brought back at any moment". "Yes" — the person starts "Turn bypass off.cmd". "No" or silence — change nothing.
   Do not stop and do not delete the service yourself. Bringing it back without the voice rule: `bypass.ps1 -Action novoice`, only if the VPN did not open without zapret and `voice_rule` is `true`.
3. Before turning on say what changes and how to turn it off. Wait for a "yes". Then the person starts "Turn protection on.cmd" and gives the administrator rights.
   Do not press the permission of Windows for the person, do not answer "yes" in the window and do not look for a way around a refusal.
4. The state: `guard.ps1 -Action status` — code 0 on, 3 off, 4 needs attention. A real check: `guard.ps1 -Action check`. Whether the VPN itself works: `vpn-check.ps1` — code 0 yes, 3 the VPN is off, 4 there is a fault, 5 the VPN works, but the way for the voice in Discord is closed.
5. Do not ask for a VPN link, a proxy, a login or a password in the chat and do not take them there. They were sent — do not repeat them, offer to change them and to enter them in the window "Enter VPN data.cmd".
6. Do not read the folder `%LOCALAPPDATA%\AiRulesKit\vpn-profile`: it holds keys. Only "Where everything goes.md" may be read.
7. Do not turn off and do not restart the person's VPN without their "yes": the chat may go through it.
8. Add a program that is not in the list with the key `-Program "full path"` and only on request. If you close the program where the chat runs, it stops without the VPN.
9. A payment page refuses the VPN: ask for the name in the address bar of the page with the refusal, not for card data. Go by the section "A payment page refuses the VPN". Do not open the payment website yourself and do not advise names of your own.

## A VPN profile of your own
- Links `vless://` with REALITY suit: the usual entry (`type=tcp`) and XHTTP (`type=xhttp`), which gathers requests into a few connections.
- There are two links of one VPN — enter both: you get the main profile and a spare one, `profile-spare.json`. The spare link should have another port or another masking name (`sni`): for the authors both the main and the spare entry with the old name on port 443 were silent at times. The address, the port and the name are the same — the window warns, but builds the profile.
- The module does not build links `hysteria2://` (an entry over UDP): add such a link right in your VPN program.
- Claude, ChatGPT and Google can go through proxies of your own. A proxy works through the VPN and does not see your usual address.
- The country of the VPN at the beginning of the name is optional: `AT My VPN v1`. Name the country where the server stands. Some programs draw the flag by the name, and without it by a database of addresses, which can be wrong. The name does not change the route or the protection.
- Every profile has a number: `My VPN v1`, `v2`. The former one is kept whole in `%LOCALAPPDATA%\AiRulesKit\vpn-profile\Versions`. These files hold your keys.
- After loading a new profile start "Check VPN.cmd". There is a fault — load the former version.
- Payment websites that refuse the VPN can go directly: section "A payment page refuses the VPN".
- The program asks whether to block ads. This needs a fresh file `geosite.dat` in the VPN program.

### A payment page refuses the VPN
- Often the payment service between the shop and the bank refuses, not the shop. Its name is in the address bar of the page with the refusal: take exactly this name.
- Start "Enter VPN data.cmd". There is a profile already — choose 1: only the list of payment websites changes, the keys are not typed again. Then load the profile into the VPN program anew.
- ❗ Such a website and its subdomains see your usual address. The program asks for a "yes" for every name. The list is empty until you fill it.
- The program refuses AI services, Google, every `.ai` name, "what is my address" websites, whole zones like `co.uk` and names many websites share. It knows the common ones, not all: do not add a name you do not recognise.
- Try to pay once. It did not work — look at the name in the address bar again, perhaps another service refuses. Do not repeat quickly many times: the service may stop answering for a while.
- The names can be written in "My settings" beforehand. They start to work only after "Enter VPN data.cmd" and loading the profile.

### The program was updated and the profile does not start
- Beside it is `profile-new.json`, the same profile in the new form. Load it if the program says `removed` or does not take `profile.json`.
- The old form was removed in Xray 26.12.22. Reading of the files was checked with invented data: `profile.json` — cores 26.6.27 and 26.11.9 (with the country rule only 26.6.27), `profile-new.json` — 26.6.27, 26.11.9 and 26.12.22.
- Whether your program reads the new form is not known in advance. Do not delete the former version of the program until the new one works.
- The new cores have no full list of countries. So in `profile-new.json` websites of your country go through the VPN, not directly.

### The VPN freezes for some minutes and comes back
- The provider may at times filter out the entry to the server by its name or port. The computer and the program are fine then.
- Load the spare profile. It happens again — ask the owner of the server for a link with another masking name (`sni`) or another port and enter it anew: the former version is kept.
- The processor is 100 % busy — the VPN can break off too. Check again when the heavy work is over.

### How the profile is made
- XHTTP keeps two connections instead of dozens. The numbers from your link (`extra`) go before ours. It holds something other than numbers — the module refuses: add such a link right in the program.
- ❗ You chose the direct way for websites of your country — any website and any program with a server in your country sees the usual address. Known "what is my address" websites, Claude, ChatGPT and Gemini go through the VPN, but there is no full list of such websites. It is important to hide the address completely — do not name a country.
- Addresses, ports and names are taken only from your link. Settings of others do not suit: they were chosen for another provider.

## Installation and removal
- The choice: the key `--vpn-module guard` (protection) or `--vpn-module profile` (protection and building a profile). The files get into `ai-rules/modules/vpn-guard`.
- Installing the kit does not turn the protection on.
- Giving it up: first "Turn protection off.cmd", then `vpn_module: "no"` in the profile and install again. The rule for the assistant goes away, the files stay.
- A check without changing the network: `powershell -NoProfile -ExecutionPolicy Bypass -File tests/test_guard.ps1`. The result has to be `FAIL 0`.
