"""prd-roast: grades a product spec, roasts it, then tells you how to fix it.

Runs on your machine. No model calls, no network, no dependencies.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from html import escape
from pathlib import Path

__version__ = "0.3.2"

BUZZ = ["leverage", "seamless", "seamlessly", "delight", "delightful", "synergy", "robust", "best-in-class", "world-class",
        "cutting-edge", "revolutionary", "revolutionize", "game-changing", "game changer", "empower", "holistic", "frictionless",
        "next-gen", "next-generation", "paradigm", "disrupt", "disruptive", "supercharge", "unlock", "state-of-the-art",
        "turnkey", "ecosystem", "low-hanging fruit", "move the needle", "north star", "ai-powered", "ai-driven", "magical"]
VAGUE = ["fast", "quick", "quickly", "easy", "easily", "intuitive", "simple", "user-friendly", "scalable", "performant",
         "responsive", "modern", "flexible", "smooth", "clean"]
WEASEL = ["should", "could", "might", "ideally", "hopefully", "probably", "maybe", "as needed", "if possible", "where appropriate", "etc"]
METRIC = re.compile(r"(?<![\w.])(?:[$€£]\s?\d[\d,.]*|\d[\d,.]*\s?(?:%|percent\b|x\b|ms\b|s\b|sec|min|hour|day|week|users?\b|customers?\b|tickets?\b))", re.I)
METRIC_WORD = re.compile(r"metric|success|goal|target|measure|kpi|increase|reduce|decrease|improve|cut|grow|raise|lower|conver|retention|adoption|from .* to", re.I)
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d|q[1-4]\b|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\b", re.I)
AI = re.compile(r"\b(ai|llm|gpt|claude|gemini|copilot|chatbot|machine learning|generative|agent)\b", re.I)

# The mitigation check. These patterns are shared, letter for letter, with docs/prd-roast/index.html.
RISK_HEAD = r"(?<![A-Za-z-])risks?(?![A-Za-z-])|what could go wrong|pre-?mortem"
MITIGATION_HEAD = r"mitigat|contingenc|monitoring"
RISK_LINE = r"^(?:\d+[.)]?\s*)?(?:[a-z]+ )?risks?(?:\s*(?:and|&|/|,|\+)\s*[a-z ]+)?\s*:?$"  # a heading with no # in front, as pasted from a doc
OTHER_HEAD = r"^(?:\d+[.)]\s*)?(?:the )?(?:problem(?: statement)?|goals?|objectives?|(?:target )?(?:users?|audience|customers?)|user stories|non-?goals?|(?:out of |in )?scope|timeline|milestones?|(?:success |key )?metrics?|success(?: metrics| criteria)?|(?:[a-z-]+ )?requirements?|(?:proposed )?solution|appendix|launch(?: plan)?|open questions?|dependenc(?:y|ies)|overview|background|context|what we.*|who .*|when .*|how .*|next steps?|roll-?out(?: plan)?|pricing|business (?:case|model)|commercials?|commercial viability|viability|why this(?: [a-z ]+)?|prioriti[sz]ation|(?:alternatives|options|problems) (?:we )?(?:considered|weighed|rejected)|go-?to-?market(?: plan)?|gtm(?: plan)?|adoption(?: plan)?|costs?(?: to [a-z ]+)?|evidence|alternatives|competition|competitors|design|assumptions?|approvals?|sign-?off|stakeholders?|team)(?:\s*(?:and|&|/|,)\s*.*)?\s*:?$"
GOAL_HEAD = r"^(?:\d+[.)]?\s*)?(?!non)(?:[a-z]+ )?(?:metrics?|success|goals?|targets?|kpis?|objectives?|okrs?)(?: (?:metrics?|criteria|measures?))?(?:\s*(?:and|&|/|,)\s*[a-z ]+)?\s*:?$"
ARROW = r"\d[\d.,]*\s*%?\s*(?:→|->|=>)\s*[$€£]?\d"
SEP = r"(?:\s*[:=]|\s+[–—-](?=\s))\s*"
LABEL = r"(?:owner|dri|detection|metric|signal|trigger|monitoring|mitigation|fallback|contingency|containment|response|plan|action|impact|likelihood|severity|probability)(?:s|\(s\))?"
FIELD = r"^\s*(?:(?:[-*+•●▪–]|\d+[.)])\s+)?(?:\*\*|__)?(?:risk )?" + LABEL + r"(?:\*\*|__)?" + SEP
NUMBERED = r"^\s*(?:(?:[-*+•●▪–]|\d+[.)])\s+)?(?:\*\*|__)?risk\s*#?\d+(?!\d)"
CARRIES_ON = r"^\s*(?:we|if|mitigat|fallback|owned|owner|detect|monitor|pm |then)"
EMPTY = LABEL + SEP + r"(?:(?:tbd|tbc|todo|none|n/a|unknown|unassigned|nobody|\?+|-+)(?![A-Za-z])|(?=$|[|;,.]|" + LABEL + r"\s*[:=]))"
NEGATED = r"\b(?:no|without|missing|lacks?)\s+(?:[A-Za-z-]+\s+){0,2}[A-Za-z-]+|\b(?:not|never|nobody|no one)\s+(?:yet |currently |being |be )*[A-Za-z-]+"
SPOT = r"\b(?:monitor|dashboard|threshold|audit|early warning|metric|alert(?! fatigue)|track(?:s|ed)?\b|detection|(?:detected|measured) (?:by|with|when|via|weekly|daily)|(?:signal|trigger)\s*:|we(?:'ll| will)? (?:check|review|watch|sample|notice|test|detect|measure|track)\b|(?:check|review|sample)s? (?:\d|every|each|weekly|daily|monthly)|(?:weekly|daily|monthly) (?:check|review|report)|if [^.;]*(?:exceeds?|above|below|under|over|falls? to) \d|how we(?:'ll| will)? (?:notice|know|spot))"
CATCH = r"\b(?:fall(?:s|ing)?[ -]?back|roll(?:s|ed|ing)?[ -]?back|revert|mitigat|contingenc|containment|kill switch|feature flag|(?:response|plan|action)\s*:|we(?:'ll| will)? (?:pause|stop|switch|disable|hide|contain|escalate)\b|(?:switch|turn)(?:s|ed)? (?:it |them |this )?(?:back|off)|pause the|by hand|manual(?:ly)? (?:review|process|reply|replies|handling|approval)|escalat|back-?up plan|if (?:it|this|that)\b[^.]*\bwe\b)"
OWNER = r"\b(?:owner|dri|responsible|accountable|lead|assignee)(?:s|\(s\))?(?: (?:for|of) [a-z ]{1,30})?" + SEP + r"\S|\b(?:owned by|assigned to)\s+\S|\b[a-z]+ (?:owns|is responsible for|is accountable for|to own)\b|(?:^|\s)@[a-z]|[(\[](?:pm|eng|engineering|product|design|ops|legal|compliance)(?: lead| manager)?[)\]]"
OWNER_NAME = r"\b[Oo]wner\s+(?:is\s+)?[A-Z]"
NEEDS = ["a way to spot it", "a fallback", "an owner"]
BULLET = r"^\s*(?:[-*+•●▪–]|\d+[.)])\s+"

# The name check: "Owner: Sam" passes, "Owner: PM" and "Owner: TBD" do not. Shared with docs/prd-roast/index.html.
NAME_LABEL = r"(?<![A-Za-z])(?:owner|dri|author|lead|pm)(?:s(?![A-Za-z])|\(s\)|(?![A-Za-z]))"
NOT_A_NAME = set("pm po tpm apm product program project manager management eng engineering engineer engineers lead leads head of the team teams tech technical design designer ux ops operations qa data science scientist analyst analytics legal compliance risk fraud support marketing sales security finance business growth platform mobile ios android web infra research ml ai staff senior junior principal chief officer director vp ceo cto cpo coo cfo ciso backend frontend developer developers dev devs on-call oncall squad department dept group customer success owner owners author dri stakeholder stakeholders vendor both shared everyone someone and or tbd tbc todo none n/a na unknown unassigned nobody pending open vacant hiring role name due target date status draft version".split())
BLANK = set("tbd tbc todo none n/a na unknown unassigned nobody pending open vacant name".split())
GROUP = set("team teams squad department dept group lead leads manager head director engineer officer owner".split())
SENTENCE = set("is are will to we not for who what that this can must should owns reviews".split())


def is_name(value):
    """True if the text after "Owner:" holds a person's name or an @handle."""
    for part in re.split(r"[,/()&+]|\s[-–—]\s|\sand\s", value):
        w = [x for x in (y.strip(":\"'[]<>?!") for y in part.split()) if x and x not in "-–—"]
        if any(len(x) > 1 and x[0] == "@" for x in w):
            return True
        rest = [x for x in w if x.lower() not in NOT_A_NAME]
        if not rest or len(w) > 6 or any(x.lower() in SENTENCE for x in w):
            continue
        if len(rest) == 1 and len(w) > 1 and w[-1].lower() in GROUP:
            continue  # "Onboarding team"
        if re.search(r"\d", rest[0]) or not (rest[0][0] != rest[0][0].lower() or len(w) <= 2):
            continue
        return True
    return False


def owner_values(lines):
    """[(line number, text)] for whatever follows an owner label, in a sentence or a table."""
    found, column = [], None
    for i, raw in enumerate(lines, 1):
        l = re.sub(r"[*`]|__", "", raw).strip()
        if l.startswith("|"):
            cells = [c.strip() for c in l.strip("|").split("|")]
            if re.match(r"^[\s|:-]+$", l):
                continue
            if column is not None:
                if column < len(cells):
                    found.append((i, cells[column]))
                continue
            k = next((k for k, c in enumerate(cells) if len(c) <= 40 and re.search(NAME_LABEL + r"\s*:?$", c, re.I)), None)
            if k == 0 and len(cells) == 2:
                found.append((i, cells[1]))
            elif k is not None:
                column = k
            continue
        column = None
        for m in re.finditer(NAME_LABEL + r"\s*[:|=]\s*|^\W*" + NAME_LABEL + r"\s+[–—-]\s+", l, re.I):
            found.append((i, re.split(r"[.;|]|\s[^\s:]+:", l[m.end():])[0].strip()))
    return found


def risk_items(lines):
    """[(line number, text)] for each risk in the risks section, plus text that covers all of them."""
    start = level = None
    body = []
    # a real heading beats a bare "Risks" line, and both beat an earlier line such as "Risk level: low"
    headed = any(re.match(r"^\s*#+\s", l) and re.search(RISK_HEAD, l, re.I) for l in lines)
    bare = lambda l: len(l.strip()) <= 40 and re.search(RISK_LINE, re.sub(r"[*_]", "", l).strip(), re.I)
    lined = not headed and any(bare(l) for l in lines)
    first = next((i for i, l in enumerate(lines, 1) if l.strip()), 0)
    for i, l in enumerate(lines, 1):
        h = re.match(r"^\s*(#+)\s+(.*)$", l)
        name = re.sub(r"[*_#]", "", h.group(2) if h else l).strip()
        plain = not h and len(name) <= 40 and not re.search(BULLET, l) and not re.search(r"[.|]", name)
        label = re.match(r"^\s*(?:\*\*)?([^.:|*]{0,40}):(?:\*\*)?\s*(.*)$", l) if not h and not re.search(BULLET, l) else None
        if start is None:
            if h or headed or lined:
                if h and re.search(RISK_HEAD, name, re.I):
                    start, level = i, len(h.group(1))
                elif lined and bare(l):
                    start, level = i, 0
            elif label and re.search(RISK_HEAD, label.group(1), re.I):
                start, level = i, 0
                body.append((i, label.group(2)))
            elif plain and i != first and re.search(RISK_HEAD, name, re.I):
                start, level = i, 0
            continue
        if h and (level == 0 or len(h.group(1)) <= level) and not re.search(MITIGATION_HEAD, name, re.I):
            break
        if not h and len(name) <= 40 and re.search(OTHER_HEAD, name, re.I) and not re.search(MITIGATION_HEAD, name, re.I):
            break
        body.append((i, l))
    shared, items = [], []
    if any(re.match(r"^\s*#+\s", l) and not re.search(MITIGATION_HEAD, l, re.I) for _, l in body):
        kind = "head"
    elif any(l.strip().startswith("|") for _, l in body):
        kind = "table"
    elif any(re.search(BULLET, l) for _, l in body):
        kind = "bullet"
    else:
        kind = "para"
    if kind == "table":
        cells = lambda l: [c.strip() for c in l.strip().strip("|").split("|")]
        rows = [(i, l) for i, l in body if l.strip().startswith("|") and not re.match(r"^[\s|:-]+$", l)]
        shared = [l for _, l in body if not l.strip().startswith("|")]
        head = cells(rows[0][1]) if rows else []
        renamed = []
        for c in head:
            low = c.lower()
            renamed.append("owner" if re.search(r"owner|dri|who|responsible", low) else
                           "detection" if re.search(r"detect|signal|metric|monitor|trigger|notice|spot", low) else
                           "mitigation" if re.search(r"mitigat|fallback|contingen|contain|response|plan|action", low) else "")
        for i, l in rows[1:]:
            c = cells(l)
            parts = [(renamed[k] + ": " if k < len(renamed) and renamed[k] else "") + v for k, v in enumerate(c)]
            if c and c[0]:
                items.append([i, c[0], "; ".join(parts)])
        return [tuple(x) for x in items], " ".join(shared)
    indent = min([len(l) - len(l.lstrip()) for _, l in body if re.search(BULLET, l)] or [0])
    gap, sharing, before = True, False, ""
    for i, l in body:
        if not l.strip():
            gap = True
            continue
        mitigation_head = re.match(r"^\s*#+\s", l) and re.search(MITIGATION_HEAD, l, re.I)
        begins = (re.match(r"^\s*#+\s", l) if kind == "head" else
                  re.search(BULLET, l) and len(l) - len(l.lstrip()) == indent if kind == "bullet" else
                  gap or (re.match(r"[A-Z0-9]", l.strip()) and (re.search(r"[.!?]$", before) or len(before) < 60) and not re.search(CARRIES_ON, l, re.I)))
        gap, before = False, l.strip()
        field = kind != "head" and items and re.search(FIELD, l, re.I)  # "Mitigation: ..." belongs to the risk above it
        if kind != "head":
            begins = not field and (begins or re.search(NUMBERED, l, re.I))
        if mitigation_head:
            sharing = True
        elif kind == "head" and begins:
            sharing = False
        if sharing:
            shared.append(l)
        elif begins:
            clean = re.sub(r"^[\s#]+", "", re.sub(BULLET, "", l)).strip()
            items.append([i, clean, clean])
        elif items:
            items[-1][2] += (" ; " if field else " ") + re.sub(BULLET, "", l).strip()
        else:
            shared.append(l)
    return [tuple(x) for x in items], " ".join(shared)


def risk_gaps(lines):
    """What each listed risk is missing: a way to spot it, a fallback, a named owner."""
    items, shared = risk_items(lines)
    out = []
    for i, name, text in items:
        t = re.sub(r"[*_]", "", text + " ; " + shared).replace("’", "'")
        t = re.sub(NEGATED, " ", re.sub(EMPTY, " ", t, flags=re.I), flags=re.I)
        have = [re.search(SPOT, t, re.I), re.search(CATCH, t, re.I), re.search(OWNER, t, re.I) or re.search(OWNER_NAME, t)]
        short = re.sub(r"[*_]", "", name)
        short = re.sub(r"^risk\s*#?\d*\s*[:.)–—-]\s*(?=\S)", "", short, flags=re.I)
        short = re.split(r"[.:;](?:\s|$)", short)[0].strip() or short.strip()
        if len(short) > 60:
            short = short[:59].rstrip() + "…"
        out.append({"line": i, "risk": short, "missing": [n for n, h in zip(NEEDS, have) if not h]})
    return out


# The business check and the adoption check. Each pattern is tried on one sentence at a time, with its heading in front.
# Shared, letter for letter, with docs/prd-roast/index.html.
NOT_PLANNED = r"non-?goals?|out of scope|not doing|won't do|not in scope|open questions?"
FOUND_HEAD = r"^(?:\d+[.)]\s*)?(?:[a-z]+ ){0,2}(?:research|findings|insights|pain points|validation)(?: [a-z]+)?$"
NOT_DECIDED = r"(?<![A-Za-z])(?:tbd|tbc|todo|unknown|unclear|undecided|unsure|to be (?:decided|confirmed|defined|agreed)|figure out|(?:don't|do not|haven't|have not|cannot|can't|nobody has|no one has) (?:yet )?(?:know|decided|agreed|set|priced|estimated|asked|worked|tested|spoken|talked))(?![A-Za-z])|\?\s*$|\?\?|:\s*(?:none|nothing|nobody|no one|n/a|no|-+)(?![A-Za-z-])"
COUNT = r"(?:\d[\d.,]*|an?|one|two|three|four|five|six|seven|eight|nine|ten|twelve)"
MONEY = r"(?:[$€£₹]\s?\d|\b(?:aed|usd|eur|gbp|inr|sar|rs\.?)\s?\d|\d[\d,.]*\s?(?:k|m)?\s?(?:aed|usd|eur|gbp|inr|sar|dollars?|euros?|pounds?|dirhams?|rupees?|cents?)\b)"
PAYER = r"\b(?:who (?:pays|is paying|will pay|buys)(?: for (?:it|this))?|payers?|(?:economic )?buyers?|budget (?:owners?|holders?)|paying customers?)\s*(?::|=|\bis\b|\bare\b|[–—-]\s)\s*[A-Za-z]|\b(?:paid for by|funded by|billed to|charged to|comes out of|out of the [a-z ]{2,30}budget|(?:sell|sold) (?:it |this )?to|we(?:'ll| will)? (?:charge|bill|invoice))\b|(?:^|[^A-Za-z-])(?!(?:who|and|or|to|not|nobody) )[a-z-]+ (?:already |now |will |would )?(?:pays?|paid)(?= (?:us|for (?:it|this|the|a)|extra|monthly|yearly|annually|per|an?|nothing|up to|about|around|between)\b| [$€£₹\d]| (?:aed|usd|eur|gbp|inr|sar)\b)"
FREE = r"\bfree (?:for|with|tier|plan|of charge|to use)\b|\bincluded in (?:the|their|every|all|our)\b[^.;]*\b(?:plan|price|subscription)|\bno (?:extra |added )?charge\b"
PRICE = r"\b(?:pric(?:e|es|ed|ing)|pays?|paid|charg(?:e|es|ed|ing)|fees?|subscriptions?|tiers?|per (?:seat|licen[cs]e)|how much (?:they|people|customers) pay|sells? for)\b"
SHARE = r"\d\s?%\s(?:fee|commission|take rate|of (?:each|every|the))\b|\b(?:fees?|commissions?|take rate)\s*(?:of|is|are|:)\s*\d"
TODAY = r"\b(?:today|currently|right now|at the moment|existing (?:tool|process|solution|workflow|way|product)s?|status quo|work-?arounds?|alternatives?|competitors?|competition|competing|incumbents?|instead of|(?:switch|move|moving|switching) (?:away )?from|replac(?:e|es|ing) (?:their|the|a|an|our)|by hand|manually|spreadsheets?|cop(?:y|ies|ying)[ -]and[ -]past(?:e|es|ing))\b"
BUILD = r"\b(?:build|builds|building|built|develop(?:ment|ing)?|effort|up-?front|one-?off|engineers?|engineering|developers?|devs?|ftes?|headcount|person-(?:days?|weeks?|months?))\b"
EFFORT = MONEY + r"|\b" + COUNT + r"[ -](?:(?:full-time|senior|backend|frontend|software|product) )?(?:engineers?|developers?|devs?|designers?|people|ftes?|sprints?|person-(?:days?|weeks?|months?)|weeks?|months?)\b"
RUN = r"\b(?:run|runs|running|operat(?:e|es|ing|ions?|ional)|hosting|infra|infrastructure|inference|api|tokens?|cloud|maintenance|maintain|ongoing|opex)\b"
SOME = r"\b(?:\d[\d.,]*|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|dozens?|hundreds|half)\b"
DID = r"\b(?:pre-?(?:paid|ordered|orders?)|(?:wait|waiting)[ -]?list|letters? of intent|lois?|deposits?|signed|sign-?ups|renewed|renewals?|re-?ordered|joined|subscribed|clicked|upvoted|votes|upvotes|requested|requests for|most[ -]requested|(?:ask|asks|asked|asking|begged) (?:us )?for|bought|purchased|already pay|\d+\s?% (?:of )?(?:[a-z-]+ ){0,3}?(?:want|prefer|would (?:pay|buy|use|switch))|paying (?:customers?|users?|pilots?)|paid (?:for|us|up)|offered to pay|came back|come back|still us(?:e|ing)|kept using|keep using|switched|chose|said yes|lost [^.;]{0,20}(?:deals?|sales|customers?)|deals? lost|(?:reason|why) (?:for leaving|they (?:left|leave|cancel(?:led)?))|(?:built|hacked together|made) their own)\b"
STUDIED = r"\b(?:interview(?:s|ed|ees?)?|survey(?:s|ed)?|respondents|pilot|beta|testers?|usability tests?|user research|customer calls|trial|we (?:asked|spoke|talked|tested|showed|called|visited|met)|told us|experiment|fake[ -]door|smoke test|concierge|a/b test)\b|\b(?:\d[\d.,]*\s?%?|" + COUNT + r") (?:of|out of|in) (?:the |our |all |every )?(?:\d|" + COUNT + r"\b)|\b(?:evidence|proof)\s*:"
ACTED = r"\b(?:said|told|asked|wanted|agreed|offered|tried|applied|signed|upgraded|extended|renewed|bought|sold|paid|prepaid|left|kept|chose|picked|preferred|switched|joined|registered|enrolled|downloaded|clicked|visited|complained|cancell?ed|churned|returned|came|completed|finished|used (?:it|this|the)|voted|backed|pledged|raised|logged|reported|flagged|ordered|booked|reserved|donated|subscribed|replied|responded|confirmed|requested|invited|shared|recommended|rated|committed|mentioned|named|described|admitted|stayed|converted|opted|spent|hired|begged|wrote|emailed|queued|showed up|turned up)\b"
CROWD = r"(?:\d[\d.,]*\s?%?|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|dozens?|hundreds|half|a (?:third|quarter)))\s+(?:of\s+)?(?:(?:the|our|all|every|those|them)\s+)?(?:[A-Za-z-]+\s+){0,3}?(?:[A-Za-z-]+s|people)\b|\b\d+\s?%|\b\d+ (?:had|have|said|asked|wanted|signed|paid|agreed|tried|booked|bought|left|kept|chose)\b"
MEASURED = r"\b(?:was|were|rose|fell|grew|went|had)\b"
OURSELVES = r"\b(?:stakeholders?|vendors?|engineers|developers|designers|suppliers|(?:our|the) team|bugs?|issues?|servers?|(?:shown|sent|visible|available|displayed) to|(?:we|team) (?:fixed|shipped|migrated|released|interviewed \d+ (?:candidates|agencies)))\b"
WANTS = r"\b(?:wants?|wanted|pay|paid|buy|switch|would (?:use|pay|buy|switch|choose|recommend)|uses? it|used it|prefer(?:s|red)?|chosen?|yes|need(?:s|ed)?)\b"
GUESS = r"\b(?:we|i|ceo|team|pm|sales) (?:all )?(?:think|thinks|believe|believes|assume|assumes|guess|expect|expects|hope|hopes|feel|feels)\b|\b(?:assum(?:e|ed|es|ing|ptions?)|hypothes[ie]s|gut feel(?:ing)?|obviously|surely|must|should|prove|validate|forecast|projected|after launch|lets?|can|ask if|(?:see|check|find out|learn) (?:if|whether)|good looks like)\b|(?:^|: )(?:when|once|if) |^(?![^:]*\b(?:problem|research|evidence|findings)\b)[^:]{0,40}\b(?:goals?|targets?|success|metrics?|kpis?|objectives?|requirements?|what we will build|solution|features?)\b[^:]{0,40}:"
NOBODY = r"(?<![\d.,])0 (?:of|out of|in|people|users|customers)\b|\b(?:zero|none|nobody|no one|nothing)\b|\bno (?:[a-z]+ ){1,2}(?:has|have|had|said|asked|would|wanted)\b|\b(?:would not|wouldn't|did not want|didn't want|don't want|do not want|refused)\b|\bonly (?:\d|an?\b|one|two|a few)"
CHOSEN = r"\b(?:we|team|i) (?:chose|picked|prioriti[sz]ed|ranked|selected|put|are (?:doing|solving|fixing)) (?:this(?: (?:one|problem|idea|bet|first))?|it|(?:the|our) [a-z -]{0,40}(?:problem|issue|idea|bet|opportunity))\b[^.;]{0,40}\b(?:over|ahead of|above|instead of|rather than|before|from)\b|\b(?:this|it|problem|idea) (?:(?:was|is) )?(?:chosen|picked|prioriti[sz]ed|ranked|beat|beats|won|wins|came (?:first|top))\b[^.;]{0,40}\b(?:(?:over|ahead of|above|instead of|rather than|before|from)|out of|of|beat|beats|against)\b|\b(?:this|it) beats? [a-z]|\bwe (?:considered|weighed|compared|ranked|looked at|scored)\b[^.;]{0,60}\b(?:problems|options|ideas|opportunities|requests|alternatives|bets)\b|\bwe (?:parked|passed over|deprioriti[sz]ed|put off|said no to|turned down)\b|\b(?:problems|options|alternatives|ideas|opportunities) (?:we )?(?:considered|weighed|rejected|passed over|parked)\s*:\s*[A-Za-z0-9]|\bwhy this(?: (?:one|problem|first|now|and not [a-z ]+))?\s*:\s*[A-Za-z0-9]|\b(?:chosen|picked) over\s*:\s*[A-Za-z0-9]|\bopportunity cost\s*:\s*[A-Za-z0-9]"
NOT_CHOSEN = r"\b(?:no|not|never|without|didn't|did not|haven't|have not|nobody|none)\b[^.;]{0,30}\b(?:consider|compar|weigh|rank|prioriti|cho|pick|alternative|option|other)|:\s*(?:none|nothing)\b"
PLANNED = r"\b(?:we|team|pm) (?:will|plan to|are going to|want to|need to|hope to)\b|\bwe'll\b|(?:^|: )\s*(?:[-*]\s*)?(?:run|do|conduct|plan|send|ask|find|recruit|talk to|speak to|(?:interview|survey|call|pilot with) (?:\d|at least|some)) |\b(?:pilot|beta|trial|test|survey) (?:starts|begins|runs|will)\b"
SPREAD = r"\b(?:launch(?:es|ed|ing)?|roll(?:s|ed|ing)?[ -]?out|announc(?:e|es|ed|ing|ement)|reach(?:es)?|market(?:ing)?|promot(?:e|es|ed|ing|ion)|distribut(?:e|es|ion)|channels?|gtm|acquisition|acquire|sell|sold|invit(?:e|es|ed|ing)|tell|hear|find|discover|adoption|email (?:all|every|each|the|our)|contact)\b"
CHANNEL = r"\b(?:e-?mails?|newsletters?|in-app|in-product|banners?|app store|play store|marketplaces?|sales|account managers?|customer success|partners?|resellers?|seo|search ads?|ads|advert(?:s|ising)|social media|linkedin|instagram|tiktok|youtube|facebook|whatsapp|sms|webinars?|communit(?:y|ies)|forums?|referrals?|word of mouth|outbound|cold calls?|push notifications?|website|landing pages?|blog|product hunt|slack|teams channel|events?|conferences?|influencers?|existing customers|app update|home ?page|dashboard)\b"
ADOPT = r"\d\s?% of (?:[a-z-]+ ){1,4}(?:use|using|try|trying) [a-z]|\b(?:adopt(?:s|ed|ion|ing)?|activat(?:e|es|ed|ion)|active|us(?:e|es|ed|ing) (?:it|this|the)|usage|uptake|sign-?ups?|sign up|retention|retained?|wau|dau|mau|opt(?:ed|s)?[ -]in|turn(?:s|ed)? it on|tr(?:y|ies|ied) it|installs?|come back)\b"
TACTIC = r"\b(?:onboarding (?:call|email|session|checklist)s?|tutorials?|walk-?throughs?|demos?|training|webinars?|templates?|tooltips?|nudges?|reminders?|free trials?|trial|incentives?|discounts?|referrals?|champions?|on by default|default(?:s)? (?:to )?on|pre-?filled|sample data|office hours|help (?:cent(?:er|re)|article|page)s?|product tour|quick[ -]start|follow(?:s|ing)?[ -]?up|call (?:each|every|the first)|we(?:'ll| will)? (?:set (?:it|them) up|walk|teach|train|sit with|call)|invite a|in-app (?:guide|message|tip|prompt)s?)\b"
BUSINESS = ["who pays", "how much they pay", "what people use today", "what it costs to build and run", "evidence that people want it"]
EXAMPLE = 'Evidence means something people did or said, with a number, such as "9 of 12 owners said they would pay".'
ADOPTION = ["how people find out about it", "what good adoption looks like, with a number", "what gets people to start using it"]


def facts(lines):
    """[(line number, sentence)] for everything the spec states, with its heading in front of it.

    Left out: non-goals, open questions and risks, headings with nothing under them, and anything still undecided.
    """
    out, heading, skip, columns = [], "", None, None
    for i, raw in enumerate(lines, 1):
        l = re.sub(r"[*`]|__", "", raw).replace("’", "'").strip()
        l = re.sub(r"\[[^\]]{3,}\](?!\()", " ", l).strip()  # "[add a quote here]" is a blank in a template
        if not l:
            continue
        h = re.match(r"^(#+)\s+(.*)$", l)
        name = (h.group(2) if h else l).strip().rstrip(":?").strip()
        name = re.sub(r"^(?:(?:step|phase|part|section) )?\d+(?:\.\d+)*[.):]?\s+", "", name, flags=re.I)  # a section number is not a count
        if h or re.search(r"^appendi(?:x|ces)\b", name, re.I) or (len(name) <= 40 and ":" not in name and (re.match(r"[0-9]", l) or not re.search(BULLET, l)) and any(re.search(rx, name, re.I) for rx in (OTHER_HEAD, RISK_LINE, GOAL_HEAD, FOUND_HEAD, NOT_PLANNED + "$"))):
            depth = len(h.group(1)) if h else 1
            if skip is None or depth <= skip:
                skip = depth if re.search(NOT_PLANNED, name, re.I) or re.search(RISK_HEAD, name, re.I) else None
            heading, columns = name, None
            continue
        if skip is not None:
            continue
        if l.startswith("|"):
            cells = [c.strip() for c in l.strip("|").split("|")]
            if re.match(r"^[\s|:-]+$", l):
                if out and out[-1][0] == i - 1 and columns:
                    out.pop()  # the row above was a header, not a fact
                continue
            if columns is None:
                columns = cells
                said = [": ".join(cells)] if len(cells) == 2 else []
            else:
                said = [f"{columns[k]}: {c}" for k, c in enumerate(cells) if c and k < len(columns)] + [": ".join(cells[:2])]
            out += [(i, x) for x in [" ; ".join(said)] if x]
            continue
        columns = None
        text = re.sub(BULLET, "", l)
        for part in re.split(r"(?<=[.;!?])\s+", text):
            out.append((i, f"{heading}: {part}" if heading else part))
    return [(i, t) for i, t in out if not re.search(NOT_DECIDED, t, re.I) and not re.search(r"^(?:" + NOT_PLANNED + r")\s*:", t, re.I)]


def is_evidence(t):
    """True for something people did or said, with a number. Plans, guesses, features and targets do not count."""
    has = lambda rx, x: re.search(rx, x, re.I) is not None
    return has(SOME, re.sub(MONEY, " ", t, flags=re.I)) and (has(DID, t) or has(ACTED, t) and has(CROWD, t) or has(STUDIED, t) and (has(WANTS, t) or has(ACTED, t) or has(MEASURED, t))) and not (has(PLANNED, t) or has(GUESS, t) or has(NOBODY, t) or has(OURSELVES, t) or has(CHOSEN, t))


def business(said):
    """Line numbers for who pays, how much, what they use today, what it costs and the evidence. None where it is missing."""
    def first(test):
        return next((i for i, t, full in said if test(t, full)), None)
    has = lambda rx, t: re.search(rx, t, re.I) is not None
    build = first(lambda t, f: has(BUILD, t) and has(EFFORT, t))
    run = first(lambda t, f: has(RUN, t) and has(MONEY, t))
    found = [first(lambda t, f: has(PAYER, t)),
             first(lambda t, f: has(FREE, f) or has(SHARE, t) or has(PRICE, t) and has(MONEY, t)),
             first(lambda t, f: has(TODAY, t)),
             build and run and min(build, run),
             first(lambda t, f: is_evidence(f))]
    names = list(BUSINESS)
    if build and not run:
        names[3] = "what it costs to run"
    elif run and not build:
        names[3] = "what it costs to build"
    return names, found


def adoption(said):
    """Line numbers for how people hear about it, what good adoption is and what gets them started."""
    has = lambda rx, t: re.search(rx, t, re.I) is not None
    tests = [lambda t: has(SPREAD, t) and has(CHANNEL, t), lambda t: has(ADOPT, t) and has(r"\d", t), lambda t: has(TACTIC, t)]
    return list(ADOPTION), [next((i for i, t, _ in said if test(t)), None) for test in tests]


def split_up(names, found):
    """The missing ones, and a line for the report that says what was found and where."""
    missing = [n for n, i in zip(names, found) if not i]
    there = [f"{n} (line {i})" for n, i in zip(names, found) if i]
    return missing, ["Missing: " + "; ".join(missing) + "."] + (["Already there: " + "; ".join(there) + "."] if there else [])



def join(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


class Spec:
    def __init__(self, text):
        raw = text.splitlines()
        self.lines, fenced = [], False
        for l in raw:  # code samples are not prose, so they are left out
            if l.lstrip().startswith("```"):
                fenced = not fenced
                self.lines.append("")
            else:
                l = "" if fenced else re.sub(r"`[^`]*`|https?://\S+", " ", l)
                cells = re.sub(BULLET, "", l).strip()
                # a table pasted from a doc arrives with tabs between its cells
                self.lines.append("| " + re.sub(r"\s*\t\s*", " | ", cells) + " |" if "\t" in cells else l)
        self.text = "\n".join(self.lines)
        self.words = re.findall(r"[A-Za-z][\w'-]*", self.text)
        first = next((l for l in self.lines if l.strip()), "")
        name = re.sub(r"[*_#]", "", first).strip()
        ok = name and len(name) <= 80 and not re.search(r"[.|]$", name) and not re.search(BULLET, first) and not re.search(NAME_LABEL + r"\s*:", name, re.I)
        self.title = next((l.lstrip("# ").strip() for l in self.lines if l.startswith("# ")), name if ok else "Untitled spec")
        self.goal = self.goal_line()

    def goal_line(self):
        """The first line that puts a number on a goal."""
        goals = False
        for i, l in enumerate(self.lines, 1):
            name = re.sub(r"[*_#]", "", l).strip()
            if len(name) <= 40 and re.search(GOAL_HEAD, name, re.I):
                goals = True
            elif re.match(r"^\s*#+\s", l) or len(name) <= 40 and (re.search(OTHER_HEAD, name, re.I) or re.search(RISK_LINE, name, re.I)):
                goals = False
            if re.search(ARROW, l) or METRIC.search(l) and (goals or METRIC_WORD.search(l)):
                return i
        return None

    def find(self, rx):
        rx = re.compile(rx, re.I) if isinstance(rx, str) else rx
        return next((i for i, l in enumerate(self.lines, 1) if rx.search(l)), None)

    def has_section(self, rx):
        return self.find(r"^\s*(?:#+\s*|\*\*\s*|[-*]\s+\**)?(?:\d+[.)]\s*)?[^.:\n]{0,30}(?:%s)" % rx) is not None

    def hits(self, terms):
        """[(term, line)] for whole-word matches."""
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")(?![\w-])", re.I)
        return [(m.group(1).lower(), i) for i, l in enumerate(self.lines, 1) for m in rx.finditer(l)]


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def top(hits, n=3):
    seen = list(dict.fromkeys(t for t, _ in hits))
    return ", ".join(f'"{t}"' for t in seen[:n])


def review(text):
    s = Spec(text)
    burns, wins = [], []

    def burn(id, cost, line, roast, fix):
        burns.append({"id": id, "cost": cost, "line": line, "roast": roast, "fix": fix})

    measurable = s.goal
    if measurable:
        wins.append(f"It has a goal with a number in it (line {measurable}).")
    else:
        burn("metric", 18, None, "Success is undefined, so this project cannot fail. Clever.",
             "Add one number you will move, from what to what, and by when.")

    if s.has_section(r"problem|pain|why now|background|opportunity|context"):
        wins.append("It says what the problem is.")
    else:
        burn("problem", 14, None, "It opens with the answer and never mentions the question.",
             "Start with the problem: who has it, how often, and what it costs them.")

    if s.has_section(r"non-?goals?|out of scope|not doing|won't do|not in scope"):
        wins.append("It says what you will not build. Rare and beautiful.")
    else:
        burn("scope", 12, None, "No non-goals. Every stakeholder has just heard \"yes\".",
             "List three things people will ask for that you are not building.")

    # these two checks share facts, so the roast never contradicts what it praises
    risks = s.has_section(r"risks?|assumptions?|open questions|what could go wrong|dependenc")
    plan = s.find(r"\bevals?\b|accuracy|hallucinat|fallback|human (?:review|hand|agent)|when it(?:'s| is) wrong|confidence") if AI.search(s.text) else None
    if risks:
        wins.append("It admits something could go wrong.")
    else:
        burn("risks", 9, None, "It plans for the AI being wrong and for nothing else going wrong. Optimistic." if plan else
             "No risks listed. Congratulations on the first risk-free project in history.",
             "Write the two ways this most likely fails, and how you would notice.")

    listed = risk_gaps(s.lines)
    gaps = [g for g in listed if g["missing"]]
    if listed and not gaps:
        wins.append("Every risk has a way to spot it, a fallback and an owner.")
    elif gaps:
        n, k = len(listed), len(gaps)
        roast = ("It lists a risk, then leaves it there." if n == 1 else f"It lists {n} risks and a full plan for none of them." if k == n else
                 f"{k} of its {n} risks {'has' if k == 1 else 'have'} no full plan.") + " Admitting it was the easy part."
        burn("mitigation", max(3, -(-3 * sum(len(g["missing"]) for g in gaps) // n)), gaps[0]["line"], roast,
             "For each risk, say how you will spot it, what you fall back to and who owns it.")
        burns[-1]["details"] = gaps

    # would anybody pay for it, and how would they start using it?
    said = [(i, re.sub(NEGATED, " ", t, flags=re.I), t) for i, t in facts(s.lines)]
    pick = next((i for i, _, t in said if re.search(CHOSEN, t, re.I) and not re.search(NOT_CHOSEN, t, re.I)), None)
    if pick:
        wins.append("It says what this problem was chosen over.")
    else:
        burn("choice", 3, None, "It never says what this problem beat. Something else lost, and its owner is in the meeting.",
             "Add one line: what else you could have worked on, and why this came first.")
    names, found = business(said)
    missing, notes = split_up(names, found)
    if BUSINESS[4] in missing:
        notes.insert(1, EXAMPLE)
    if missing:
        k = len(missing)
        burn("business", 3 * k, None, "It never says who would pay for this, or why. Building it is cheap now. Building the wrong thing still isn't." if k == 5 else
             f"The business case is missing {missing[0]}. Finance will find it in about four seconds." if k == 1 else
             f"The business case has {k} holes in it. Finance will find them in about four seconds.",
             "Say who pays, how much, what they use today and what it costs to build and run. Then say how you know. For an internal tool, say whose budget it is.")
        burns[-1]["details"] = notes
    else:
        wins.append("It makes a business case, with evidence.")
    names, found = adoption(said)
    missing, notes = split_up(names, found)
    if missing:
        k = len(missing)
        burn("adoption", 3 * k, None, "It ships, and then people find out about it by magic." if k == 3 else
             f"The launch plan is missing {missing[0]}." + " Shipped and used are different words." if k == 1 else
             "The launch plan is mostly the word \"launch\".",
             "Say how people hear about it, what share of them using it counts as good, by when, and what gets them to start.")
        burns[-1]["details"] = notes
    else:
        wins.append("It says how people will find it, start using it and what good looks like.")

    if s.has_section(r"users?|audience|persona|customers?|who (?:is|it)"):
        wins.append("It names who this is for.")
    else:
        burn("user", 9, None, "It is for \"users\", a group that includes everyone and describes no one.",
             "Name one specific person and what they are trying to get done.")

    if DATE.search(s.text):
        wins.append("It has a date.")
    else:
        burn("date", 6, None, "There is no date. It will ship on the 12th of Never.", "Add a target date, even a rough one, and what it depends on.")
    owners = owner_values(s.lines)
    roles = [(i, v) for i, v in owners if v and v.lower().strip("?-–— ") and v.lower() not in BLANK]
    if any(is_name(v) for _, v in owners):
        wins.append("Someone's name is on it.")
    elif roles:
        burn("owner", 5, roles[0][0], f'The owner is "{roles[0][1][:40]}". A job title has never answered a message at 2am.',
             "Put a person's name next to the role.")
    else:
        burn("owner", 5, None, "Nobody's name is on it. When it breaks, that will turn out to be a strategy.", "Put one owner's name at the top.")

    buzz = s.hits(BUZZ)
    if len(buzz) >= 2:
        burn("buzzwords", min(4 + 2 * len(buzz), 16), buzz[0][1],
             f"{plural(len(buzz), 'buzzword')}{', including' if len(buzz) > 3 else ':'} {top(buzz)}. Somewhere a consultant felt a warm glow.",
             "Swap each one for what the person will actually see or do.")
    vague = [(t, i) for t, i in s.hits(VAGUE) if not METRIC.search(s.lines[i - 1])]
    if len(vague) >= 2:
        burn("vague", min(3 + len(vague), 10), vague[0][1],
             f"It promises {top(vague)} and gives no numbers. So does every mattress advert.",
             "Give each one a number, such as \"loads in under 2 seconds\".")
    weasel = s.hits(WEASEL)
    if len(weasel) >= 4:
        burn("hedging", min(2 + len(weasel) // 2, 8), weasel[0][1],
             f"It hedges {len(weasel)} times ({top(weasel)}). This spec wants to see other people.",
             "Turn each one into \"will\", or move it to non-goals.")
    tbd = s.hits(["tbd", "todo", "tbc", "fixme", "???"])
    if tbd:
        burn("tbd", min(3 + 2 * len(tbd), 10), tbd[0][1], f"{plural(len(tbd), 'TBD')}. The best parts are still in the author's head.",
             "Give each one an owner and a date, or decide it now.")

    if AI.search(s.text):
        if plan:
            wins.append(f"It has a plan for when the AI is wrong (line {plan}).")
        else:
            burn("ai", 12, s.find(AI), "It lists risks, but has no way to catch a bad AI answer and no backup when one gets through. The AI will not mention it." if risks else
             "It adds AI with no way to catch a bad answer and no backup when one gets through. The AI will not mention it.",
                 "Say how you will test it, how good is good enough, and what people see when it fails.")

    mvp = s.find(r"\bmvp\b")
    reqs = sum(bool(re.match(r"\s*(?:[-*]|\d+[.)])\s+\S", l)) for l in s.lines)
    if mvp and reqs > 25:
        burn("mvp", 7, mvp, f"An MVP with {reqs} bullet points. The M appears to stand for Maximum.", "Keep the five that prove the idea. Move the rest to \"later\".")
    n = len(s.words)
    if n < 80:
        burn("short", 10, None, f"{n} words. That is not a spec, it is a mood.", "Cover the problem, the person, the goal and the non-goals.")
    elif n > 3000:
        burn("long", 8, None, f"{n:,} words. The only one who will finish it is the AI you ask to summarise it.", "Put a one-page version on top and move the rest to an appendix.")

    burns.sort(key=lambda b: -b["cost"])
    score = max(0, round(100 - 0.75 * sum(b["cost"] for b in burns)))
    # a tidy spec for something nobody has shown they want does not get a top grade
    case = next((b for b in burns if b["id"] == "business"), None)
    if case:
        cap, why = (77, "Without any business case, C is the best grade it can get.") if case["cost"] == 15 else (89, "Without evidence, B is the best grade it can get.") if BUSINESS[4] in case["details"][0] else (100, "")
        if score > cap:
            score = cap
            case["details"].append(why)
    grade = next(g for limit, g in ((90, "A"), (78, "B"), (64, "C"), (48, "D"), (0, "F")) if score >= limit)
    return {"title": s.title, "score": score, "grade": grade, "verdict": VERDICT[grade], "words": n, "burns": burns, "wins": wins}


VERDICT = {
    "A": "Annoyingly good. Ship it.",
    "B": "Solid. Fix the holes before engineering finds them.",
    "C": "There is a good spec in here, asking for help.",
    "D": "This is a wish list wearing a lanyard.",
    "F": "This is a horoscope with a Jira ticket.",
}


def details(b, most=5):
    """One line per risk that is missing something, or a list of what is there and what is not."""
    d = b.get("details", [])
    if d and isinstance(d[0], str):
        return list(d)
    return [f'Line {g["line"]}, "{g["risk"]}": needs {join(g["missing"])}.' for g in d[:most]] + ([f"And {len(d) - most} more."] if len(d) > most else [])


def where(b):
    return f"line {b['line']}: " if b["line"] else ""


def to_text(r):
    out = ["", f"  prd-roast   Spec graded: {r['title']}", f"  GRADE {r['grade']}   {r['score']}/100", f"  {r['verdict']}", ""]
    for b in r["burns"]:
        out += textwrap.wrap(where(b) + b["roast"], 84, initial_indent="  * ", subsequent_indent="    ")
        out += textwrap.wrap("Fix: " + b["fix"], 84, initial_indent="    ", subsequent_indent="    ")
        for d in details(b):
            out += textwrap.wrap(d, 84, initial_indent="      - ", subsequent_indent="        ")
    if r["wins"]:
        out += ["", "  In fairness:"] + [f"  + {w}" for w in r["wins"]]
    return "\n".join(out + [""])


def to_md(r):
    out = [f"# prd-roast: {r['grade']} ({r['score']}/100)", "", f"Spec graded: {r['title']}", "", f"_{r['verdict']}_", ""]
    if r["burns"]:
        out += ["| The roast | The fix |", "| --- | --- |"]
        out += [f"| {(where(b) + b['roast']).replace('|', chr(92) + '|')} | {'<br>'.join([b['fix']] + details(b)).replace('|', chr(92) + '|')} |" for b in r["burns"]]
    if r["wins"]:
        out += ["", "**In fairness**", ""] + [f"- {w}" for w in r["wins"]]
    return "\n".join(out + [""])


INK = {"A": "#1b7f4b", "B": "#3b7a1e", "C": "#b26a00", "D": "#c2410c", "F": "#c81e1e"}


def to_svg(r):
    """A 1200 x 1200 card, the size that fits a LinkedIn or X post."""
    ink = INK[r["grade"]]
    title = textwrap.shorten(r["title"], 44, placeholder="…")
    font = "Georgia,'Times New Roman',serif"
    sans = "Helvetica,Arial,sans-serif"
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1200" width="1200" height="1200" role="img" '
           f'aria-label="prd-roast of {escape(title)}: grade {r["grade"]}, {r["score"]} out of 100">',
           '<rect width="1200" height="1200" fill="#fdf8ec"/>']
    out += [f'<line x1="0" x2="1200" y1="{y}" y2="{y}" stroke="#d6e2ee" stroke-width="2"/>' for y in range(170, 1200, 58)]
    out.append('<line x1="96" x2="96" y1="0" y2="1200" stroke="#f0b8b8" stroke-width="3"/>')
    out.append(f'<text x="130" y="86" font-family="{sans}" font-size="50" font-weight="bold" fill="#22303c">Tool: prd-roast</text>')
    out.append(f'<text x="528" y="84" font-family="{sans}" font-size="25" fill="#5d6b78">Grades your product spec and shows how to fix it</text>')
    out.append(f'<text x="130" y="140" font-family="{sans}" font-size="31" fill="#5d6b78">Spec graded: {escape(title)}</text>')
    # the teacher's red-pen grade, circled
    out.append(f'<g transform="translate(975 330) rotate(-9)"><ellipse rx="150" ry="136" fill="none" stroke="{ink}" stroke-width="9"/>'
               f'<ellipse rx="158" ry="129" fill="none" stroke="{ink}" stroke-width="4" transform="rotate(5)"/>'
               f'<text text-anchor="middle" y="66" font-family="{font}" font-size="200" font-weight="bold" fill="{ink}">{r["grade"]}</text></g>')
    out.append(f'<text x="130" y="274" font-family="{font}" font-size="92" font-weight="bold" fill="{ink}">{r["score"]}<tspan font-size="46">/100</tspan></text>')
    y = 344
    for l in textwrap.wrap(r["verdict"], 30):
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-style="italic" font-size="42" fill="{ink}">{escape(l)}</text>')
        y += 54
    y = 530
    wins = r["wins"][:4 if r["burns"] else 7]
    floor = 1110 - (52 * len(wins) + 20 if wins else 0)  # keep room for what passed
    for b in r["burns"][:5]:
        lines = textwrap.wrap(b["roast"], 58)
        if y + 46 * (len(lines) - 1) > floor:
            break
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="36" fill="{ink}">✗</text>')
        for l in lines:
            out.append(f'<text x="180" y="{y}" font-family="{font}" font-size="35" fill="#22303c">{escape(l)}</text>')
            y += 46
        y += 26
    if not r["burns"]:
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="38" fill="#22303c">Nothing to roast. The reviewer is upset.</text>')
        y += 80
    for w in wins:
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="36" fill="{INK["A"]}">✓</text>')
        out.append(f'<text x="180" y="{y}" font-family="{font}" font-size="35" fill="{INK["A"]}">{escape(re.sub(r" [(]line [0-9]+[)]", "", w))}</text>')
        y += 52
    out.append(f'<text x="130" y="1158" font-family="{sans}" font-size="28" fill="#5d6b78">Roast your own spec: github.com/jaybaner/ai-pm-tools</text>')
    return "\n".join(out + ["</svg>", ""])


def browser():
    names = ["google-chrome", "chromium", "chromium-browser", "chrome", "msedge", "microsoft-edge"]
    spots = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    return next((p for p in map(shutil.which, names) if p), None) or next((p for p in spots if Path(p).exists()), None)


def save_card(r, path):
    path = Path(path)
    svg = to_svg(r)
    if path.suffix.lower() != ".png":
        path.write_text(svg, encoding="utf-8")
        return path
    exe = browser()
    if not exe:
        path = path.with_suffix(".svg")
        path.write_text(svg, encoding="utf-8")
        print("No Chrome or Edge found to make a PNG, so this is an SVG instead.", file=sys.stderr)
        return path
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "card.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><body style="margin:0">{svg}', encoding="utf-8")
        cmd = [exe, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/profile",
               "--window-size=1200,1200", f"--screenshot={path.resolve()}", page.as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")  # Chrome refuses to run as root without this
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="prd-roast", description="Grades your product spec, roasts it, then tells you how to fix it.")
    ap.add_argument("spec", help="a Markdown or text file, or - to read from the keyboard or a pipe")
    ap.add_argument("--card", metavar="FILE", help="also save a shareable image (.png or .svg)")
    ap.add_argument("--format", choices=["text", "md", "json"], default="text")
    ap.add_argument("--min", type=int, metavar="SCORE", help="exit 1 if the score is below this, for use in CI")
    ap.add_argument("--version", action="version", version=f"prd-roast {__version__}")
    a = ap.parse_args(argv)
    if a.spec == "-":
        text = sys.stdin.read()
    elif Path(a.spec).is_file():
        text = Path(a.spec).read_text(encoding="utf-8", errors="replace")
    else:
        ap.error(f"file not found: {a.spec}")
    if not text.strip():
        ap.error("the spec is empty")
    r = review(text)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print({"text": to_text, "md": to_md, "json": lambda x: json.dumps(x, indent=2)}[a.format](r))
    if a.card:
        print(f"Card saved to {save_card(r, a.card)}", file=sys.stderr)
    return 1 if a.min is not None and r["score"] < a.min else 0


if __name__ == "__main__":
    sys.exit(main())
