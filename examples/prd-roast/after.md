# SmartInbox: suggested replies

Owner: Sam Lee. Target: 14 April.

## Problem

Support agents at small online shops answer the same five questions all day. In our made-up sample, 60% of tickets are about delivery or returns, and each one takes 4 minutes.

## Why this problem

We chose it over two others: slow refunds and late review requests. Each is under 15% of tickets.

## Who it is for

Dana answers 80 tickets a day on her own. She wants to finish by 5pm without copying and pasting.

## Goal

Cut the median reply time from 4 minutes to 2 minutes for delivery and returns tickets within 6 weeks of launch.

## What we will build

- A suggested reply under each delivery or returns ticket
- Dana edits it and presses send. Nothing is sent without her.
- A thumbs down that removes the suggestion and records why

## Business case

- Who pays: the shop owner, as an add-on to the help desk plan.
- Price: $29 a month per shop.
- What they use today: saved replies, copied and pasted by hand.
- Cost to build: two engineers for six weeks, about $40,000.
- Cost to run: about $3 a month per shop in AI fees.
- Evidence: we interviewed 12 shop owners. 7 of the 12 said they would pay $29, and 3 have signed up for the pilot.

## Launch and adoption

- We email the 400 shops already on the help desk plan and put a banner in their inbox.
- Good looks like 120 shops using it every week, 8 weeks after launch.
- Each shop gets a 15-minute onboarding call and a 14-day free trial.

## Non-goals

- Sending replies automatically
- Any other ticket type
- Slack or Teams

## When the AI is wrong

We test on 200 past tickets before launch. Launch needs 90% accuracy, judged by two agents. If the model is unsure, no suggestion is shown.

## Risks

- Agents trust it too much and send wrong answers. We check 20 sent replies a week. If more than 1 is wrong, we switch suggestions off for that topic. Owner: Sam Lee.
- Shop policies change and the replies go stale. Detection: an alert when a policy page is edited. Fallback: no suggestion until Dana confirms the new policy. Owner: Dana.
