# Unicheck Manage Skills

[Manage Soft Skills](skills/manage-soft-skills/SKILL.md) helps managers review and edit bilingual
scenarios, skeletons, skills and prompts, compare versions and inspect personal tests in Unicheck
and SkillScreen. Install the plugin and describe the task in a new conversation.

> Посмотри наши сценарии DEMO. Проверь, везде ли старший коллега доступен для консультации.
> Где нет — подготовь исправления.

The assistant reads the library through the operator API and returns findings and suggested wording.
It uses stage for reads unless you select another environment. For production, specify Unicheck or
SkillScreen. Saving shared drafts and running paid tests require your approval for that environment.
You control publication in Django Admin. The assistant opens a browser only if you ask.

## Connect once

Use a trusted computer with an employee account that has Soft Skills content access. The assistant
uses the system credential store under your OS account. Access configured with version 0.3.0 or
0.3.1 still works. If no account is saved, the assistant gives you one command to run in a private
terminal for the selected environment. Enter both values there, then ask the assistant to continue.
Keep credentials, cookies and interview links out of chat.

The bundled client needs network access and either uv or Python 3.11+ with its two dependencies.
See [connection and troubleshooting](skills/manage-soft-skills/references/operator-api.md).
You can also ask for wording suggestions using anonymized inputs without connecting an account.

## Install

### Codex plugin

In Codex, open **Plugins**, add `unicheck-ai-dev/manage-skills` as a marketplace, and install
`unicheck-skills` from the `unicheck` marketplace. To select the skill explicitly in a new session,
type `$unicheck-skills:manage-soft-skills`.

The equivalent commands for a CLI installation are

```sh
codex plugin marketplace add unicheck-ai-dev/manage-skills
codex plugin add unicheck-skills@unicheck
```

### Claude Code plugin

```text
/plugin marketplace add https://github.com/unicheck-ai-dev/manage-skills.git
/plugin install unicheck-skills@unicheck
```

In a new session, describe your task or run `/unicheck-skills:manage-soft-skills`.

### Standalone skill

With Node.js 22.20 or newer, run the following command. Keep only the agents you use.

```sh
npx skills add unicheck-ai-dev/manage-skills --skill manage-soft-skills --agent codex claude-code --global
```

Version 0.4.0 combines scenario authoring and library management in one skill. If you previously
installed `author-library-scenario` separately, disable that copy to avoid its older browser workflow.
