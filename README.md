# ai-pm-tools

Small, sharp tools for people who ship AI products. One command each. They run on your machine.

## prd-roast

**Your spec gets a grade, a roast, credit for what it does well, and a fix for every problem.**

**[Try it in your browser](https://jaybaner.github.io/ai-pm-tools/prd-roast/)**. Nothing to install, and your spec stays on your computer. Or run it yourself:

```
uvx --from git+https://github.com/jaybaner/ai-pm-tools prd-roast my-spec.md --card roast.png
```

<img src="docs/prd-roast.png" width="520" alt="A prd-roast card grading a made-up spec called SmartInbox a C: what it got wrong in the grade colour, and what it got right in green">

It checks for a real goal, a problem, a named user, non-goals, risks, an owner and a date. It also catches buzzwords, hedging, TBDs, and AI features with no plan for being wrong. The roast is about the document, never the author.

- [Before](examples/prd-roast/before.md): a made-up spec with some good parts and some holes
- [After](examples/prd-roast/after.md): the same idea, rewritten to get an A

| Option | What it does |
| --- | --- |
| `--card roast.png` | Saves an image to share. PNG needs Chrome or Edge; `.svg` always works |
| `--format md` or `json` | For a pull request comment or a script |
| `--min 70` | Fails the build if the score is lower |

It matches patterns, so it judges what is written down, not whether the idea is any good. It works on specs in English.

## Use it from your coding agent

```
npx skills add jaybaner/ai-pm-tools
```

Then say "roast my PRD". Your agent runs the checks, drops false alarms and offers to rewrite the weakest section.

## Install

You need Python 3.9 or later. Run a tool once with [uv](https://docs.astral.sh/uv/), as above, or install it:

```
pipx install git+https://github.com/jaybaner/ai-pm-tools
```

No tool here has dependencies, calls a model or sends your files anywhere.

## Also by me

[launch-gate](https://github.com/jaybaner/launch-gate) compares your spec with your code and gives a go or no-go scorecard.

Got a better joke? Open a pull request. Roast documents, not people.

Made by [Jay Banerjee](https://www.linkedin.com/in/jaybanerjee1/). MIT licensed.
