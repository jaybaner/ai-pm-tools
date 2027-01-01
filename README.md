# ai-pm-tools

Small, sharp tools for people who ship AI products. **Try them all in your browser, with nothing to install.**

| Tool | Answers | |
| --- | --- | --- |
| **prd-roast** | Is this spec any good? | [Try it](https://jaybaner.github.io/ai-pm-tools/prd-roast/) |
| **prd-to-evals** | Which promises in this spec can you test? | [Try it](https://jaybaner.github.io/ai-pm-tools/prd-to-evals/) |
| **backlog-funeral** | How much of your backlog is dead? | [Try it](https://jaybaner.github.io/ai-pm-tools/backlog-funeral/) |
| **better-or-lucky** | Is the new prompt really better? | [Try it](https://jaybaner.github.io/ai-pm-tools/better-or-lucky/) |
| **launch-gate** ([own repo](https://github.com/jaybaner/launch-gate)) | Is this AI feature ready to ship? | [Try it](https://jaybaner.github.io/launch-gate/) |

## prd-roast

**Your spec gets a grade, a roast, credit for what it does well, and a fix for every problem.**

**[Try it in your browser](https://jaybaner.github.io/ai-pm-tools/prd-roast/)**. Nothing to install, and your spec stays on your computer. Or run it yourself:

```
uvx --from git+https://github.com/jaybaner/ai-pm-tools prd-roast my-spec.md --card roast.png
```

<img src="docs/prd-roast.png" width="520" alt="A prd-roast card grading a made-up spec called SmartInbox a D: what it got wrong in the grade colour, and what it got right in green">

It checks for a real goal, a problem, a named user, non-goals, risks, an owner and a date. It also catches buzzwords, hedging, TBDs, AI features with no plan for being wrong, and any risk that lacks a way to spot it, a fallback or a named owner. The roast is about the document, never the author.

Then it asks whether anyone would want the thing:

- **Business case:** who pays, how much, what they use today, what it costs to build and run, and evidence that people want it: something they did or said, with a number. A spec with none of these gets a C at best. A spec with no evidence gets a B at best.
- **The choice:** what this problem was picked over, and why it came first. The choice happens before the PRD, so this costs only a few points.
- **Launch and adoption:** how people hear about it, what good adoption looks like as a number, and what gets them to start.

- [Before](examples/prd-roast/before.md): a made-up spec with some good parts and some holes
- [After](examples/prd-roast/after.md): the same idea, rewritten to get an A

| Option | What it does |
| --- | --- |
| `--card roast.png` | Saves an image to share. PNG needs Chrome or Edge; `.svg` always works |
| `--format md` or `json` | For a pull request comment or a script |
| `--min 70` | Fails the build if the score is lower |

It matches patterns, so it judges what is written down, not whether the idea is any good. It can see that you gave evidence, not whether the evidence is strong. It works on specs in English.

## prd-to-evals

**Your PRD makes promises. How many of them can you test?**

**[Try it in your browser](https://jaybaner.github.io/ai-pm-tools/prd-to-evals/)**. Paste the PRD for an AI feature. It stays on your computer, and no AI reads it.

<img src="docs/prd-to-evals.png" width="520" alt="A PRD to Evals card for a made-up help desk assistant: 12 of 15 promises can be tested, 26 test cases to start with, 3 promises too vague to fail">

- **Your PRD, marked up:** what can be tested in yellow, what is too vague to fail in red, with a way to fix each one.
- **Test cases:** ordinary requests, awkward ones, things it must refuse and attempts to talk it round. Each says what to try, what a good answer does and which line it came from.
- **What your PRD doesn't say:** what happens when it doesn't know, when someone tries to trick it, when the input is empty.
- **A sheet to fill in:** paste it into [better-or-lucky](https://jaybaner.github.io/ai-pm-tools/better-or-lucky/) to compare two versions.

The cases say what to try, not the exact words. One button copies a prompt that asks your own AI to write realistic messages, in the CSV format [promptfoo](https://www.promptfoo.dev/) reads.

It follows rules, in English, so it can miss a promise or misread a line. [Here is the sample PRD](examples/prd-to-evals/sample.md).

## backlog-funeral

**How much of your backlog is already dead? Find the bodies, then bury them.**

**[Try it in your browser](https://jaybaner.github.io/ai-pm-tools/backlog-funeral/)**. Paste a Jira export, or a CSV from Linear, Azure DevOps, Asana or a spreadsheet. Your tickets stay on your computer. You can also look up any public GitHub repo.

<img src="docs/backlog-funeral.png" width="520" alt="A Backlog Funeral card for a made-up shop: 64% of this backlog is dead, 9 of 14 open tickets. Headstones stand for dead tickets and flowers for living ones">

- **Ready to bury:** every ticket nobody has touched in 6 months, with what killed it ("Called a quick win", "Someone important asked once"). Copy one Jira search and close them in bulk. You can change 6 months to 3 or 12.
- **Look before you bury:** old tickets about security, refunds, privacy and the like, anything still marked high, and anything in progress. These never go in the bulk list.
- **A card to share:** numbers only, never your ticket titles.

It goes by dates and words, so it can be wrong, and it can't tell whether a quiet ticket still matters. You decide what gets closed. [Here is a sample export](examples/backlog-funeral/sample.csv).

## better-or-lucky

**Your new prompt went from 58% to 75%. Is it better, or did it get lucky?**

**[Try it in your browser](https://jaybaner.github.io/ai-pm-tools/better-or-lucky/)**. Paste three columns from your spreadsheet: the case, the old result and the new result. Your results stay on your computer. Or run it yourself:

```
uvx --from git+https://github.com/jaybaner/ai-pm-tools better-or-lucky results.csv
```

<img src="docs/better-or-lucky.png" width="520" alt="A better-or-lucky card for a made-up support bot. Old pass rate 58%, new pass rate 75%, verdict: could be luck">

You get one of five answers: better, worse, could be luck, no difference, or hold. You also get the cases the new version broke, which is the list to read before you ship.

- **Pass and fail, or scores.** Add `--lower-is-better` for seconds or cost.
- **Must-pass cases.** Add a "must pass" column. If one of those fails, the answer is "hold it", whatever the average says.
- **Not enough cases?** It estimates how many you need.
- **In CI:** `--gate` exits with 1 if the new version is worse or a must-pass case fails.

It compares the versions case by case with an exact sign test, and calls a gap real when luck alone would produce it 5 times in 100 or less. It cannot tell whether your cases are the right ones. Models vary between runs, so run each case more than once if you can.

Examples: [could be luck](examples/better-or-lucky/could-be-luck.csv), and [a must-pass case that fails](examples/better-or-lucky/must-pass.csv). For confidence intervals and a fuller statistics kit, look at [abeval](https://pypi.org/project/abeval/) or [errorbars](https://pypi.org/project/errorbars/).

## Use them from your coding agent

```
npx skills add jaybaner/ai-pm-tools
```

Then say "roast my PRD" or "is the new prompt really better?".

## Install (optional)

You need Python 3.9 or later. Run a tool once with [uv](https://docs.astral.sh/uv/), as above, or install it:

```
pipx install git+https://github.com/jaybaner/ai-pm-tools
```

No tool here has dependencies, calls a model or sends your files anywhere.

Got a better joke? Open a pull request. Roast documents, not people.

Made by [Jay Banerjee](https://www.linkedin.com/in/jaybanerjee1/). MIT licensed.
