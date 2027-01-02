# Knode: fact sheet

Checked against the public repositories on 2 January 2027. What is between square brackets is not
decided yet.

## In one line

One shared memory for all your AI agents.

## Facts

| | |
|---|---|
| **Name** | Knode. Say it like "node": the k is silent, as in "knowledge" |
| **What it is** | A local memory that several AI agents read and write through MCP, a `knode` command, and native apps to see and correct it |
| **Who makes it** | A project by [aaangelmartin](https://aaangelmartin.com), built in public at [github.com/knodemd](https://github.com/knodemd) |
| **Cost** | Free, with no account |
| **Licence** | The code is open source, under Apache 2.0. The name and the logo are reserved, under the Knode Brand License |
| **Agents it sets up** | Claude Code, Claude Desktop, Codex, Cursor, Gemini CLI, VS Code, GitHub Copilot CLI, Windsurf, Cline, Roo Code, OpenCode, Amp and Zed. Any other agent that speaks MCP can use it too |
| **ChatGPT and claude.ai** | Through remote access, which the person turns on, while their computer is on. It needs a free Tailscale account |
| **Where the memory is** | In `.knode` files on the computer of the person: SQLite, with every note in Markdown. The [format](https://github.com/knodemd/format) is public |
| **Search** | By words and by meaning, on the computer. Search by meaning downloads a model of about 490 MB |
| **Telemetry** | None |
| **Made with** | A core in Rust. Swift and SwiftUI for the apps |
| **Languages** | The apps are in English and Spanish |
| **Website** | [knode.md](https://knode.md) |
| **Contact** | [oss@knode.md](mailto:oss@knode.md) |

## What is ready

| | Needs | State |
|---|---|---|
| The `knode` command | macOS or Linux | In beta. The first one, 0.1.0-beta.1, came out on 1 January 2027 |
| Knode for Mac | macOS 26 or later | Built, not released. It can be built from the source code |
| Knode for iPhone and iPad | iOS 26 or later | Built, not released. It can be built from the source code |
| Knode for Apple Watch | watchOS 26 or later | Built, not released. It records, and the iPhone turns it into text |
| First stable version | | [VERSION], on [RELEASE DATE] |

## What it does

- **Shares one memory.** What you tell one agent, the others you allow can find.
- **Asks you who reads what.** Notes live in spaces, such as Work and Personal. Each agent has its own
  key, with none, read or write in each space.
- **Keeps the history.** Every change says who made it, a person or an agent, and can be undone.
- **Brings in what you have.** Notes from Obsidian, Notion and Apple Notes, chats from ChatGPT and
  Claude, and the mail, messages and meetings you connect.
- **Stays on your computer.** Notes leave it only when you turn on sync, share something, connect an
  agent or open remote access.

## What to keep in mind

- What an agent reads goes to the company behind it, like anything you type to it.
- The permissions cover what an agent asks Knode. A program that can open all your files could open a
  space too.
- Knode does not encrypt its files on disk. It encrypts your notes before they sync.
- Knode is not affiliated with the companies whose agents and apps it works with.
