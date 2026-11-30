---
name: natural-voice
description: "Write or rewrite material that people learn from in a natural, human voice: user guides, how-to pages, slide decks, lesson notes, lab sheets and homework briefs. Removes the tells that make text read as AI written, such as groups of three, clever contrast titles and robotic label columns. Triggers: \"make this sound natural\", \"less AI worded\", \"sounds robotic\", \"I dislike the wording\", \"write the guide in my voice\", \"natural voice\", \"/natural-voice\"."
---

# natural-voice

The house voice for text that a person reads to learn something. It sits beside
[ste-writing](../ste-writing/). ste-writing controls the form of engineering prose. This
skill gives learning material a voice.

Strict STE in a guide or a deck reads as robotic. The short, flat sentences and the
banned contractions make a reader feel that a machine wrote it. A course reviewer said it
plainly about one such pack: "content is generally OK but need to be less AI worded".

## Step 1: check the surface

| Surface | Skill |
|---|---|
| User guide, how-to page, onboarding page | natural-voice |
| Slide deck for an audience, lesson slides, speaker notes | natural-voice |
| Lesson notes, lab sheet, homework brief, additional resources | natural-voice |
| Commit, PR body, code comment, error message, runbook | ste-writing |
| Agent instructions, skill files, issue bodies, audit findings | ste-writing |
| Chat replies to the user | the global communication policy |

Some pages do both, such as a README with a getting-started section. Use natural-voice
for the part that teaches and ste-writing for the reference part.

## Step 2: write peer to peer

Write the way an experienced colleague briefs another professional. Assume a competent
reader who is new to this tool, not new to the job. Natural and matter-of-fact, never
stiff, and never talking down.

1. Get to the point. Start with the thing the reader needs. No warm-up paragraph and no
   "In this section we will explore".
2. Define a new term once, briefly, as a fact. "A domain is a group of stands or belts
   with one supervisor." Use an analogy only when it adds precision, and state it in one
   clause.
3. Explain the why in plain words when a rule could look arbitrary. "The seat stays with
   the old supervisor for 10 seconds after the vehicle leaves, so nothing drops mid-move."
4. Describe the system and the role more than the reader. Prefer "The seat moves to the
   domain supervisor" over "Your seat comes to you". Keep "you" for direct instructions.
5. Frame optional work as optional, once, without comfort talk. "Optional: these links
   go deeper." Not "Don't worry, you don't need to memorise this".
6. Correct by reasoning, not by verdict. Say what the common approach does, then why the
   better one wins. "Logging the error works, but returning it lets the caller decide."
7. Use contractions sparingly, where speech would use them.
8. Vary the sentence length. A short line lands a point. A longer one carries the
   reasoning. Ten short sentences in a row read as a machine.
9. Name the real roles and the real screen labels. Keep one grammar for titles across a
   deck. A question title works when the slide answers it: "How is a vehicle stopped?"

## Step 3: remove the AI tells

| Tell | Before | After |
|---|---|---|
| Groups of three | "Watch, Respond and Follow up." | Two real groups, or the one idea that matters |
| Contrast or clever title | "The one rule" / "Two Examples, One Field" | "Seats" / "Input Validation: Two Examples" |
| Title that promises one, body lists three | "The one rule" over 3 numbered rules | One idea, or a title that says "Who gets a vehicle" |
| Robotic label column | "Enters / Leaves / Between / Nobody on" | Full sentences: "When a vehicle enters your domain, ..." |
| Bold label-colon lines | "**Concept:** ... **Duration:** ..." | Plain sentences, timing only in tutor notes |
| Boilerplate box on every slide | "What to expect" on 14 of 14 slides | A box only where it adds something |
| Repeated wrap-up | "Three Ideas to Carry Forward" | One closing line, or none |
| Internal codes | "Block T1.1", "S1-L1", "1 OF 3", issue numbers | Plain section numbers (1.1, 1.2) or nothing |
| Jargon before meaning | "One person holds each vehicle's seat." | "Every vehicle has one person watching it." |
| Hollow reassurance | "Rest assured, the system is robust." | Say what the system does, and stop |
| Talking down | `You don't have to do anything here. The desk handles it.` | "The desk moves the seat at the border." |
| Explain-like-five framing | `Think of a domain as a patch of the airport.` | "A domain is a group of stands or belts." |
| Hand-holding asides | `That's it!`, `Don't worry`, `We call that spot` | Cut them |

## Step 4: keep these limits

- No emojis.
- No em dash or en dash. Use a comma, a colon, a full stop or parentheses.
- Minimal emphasis. Bold a key term once, at most. No italics for decoration.
- Title Case only for real UI labels, such as Take Alert or Complete Step.
- No marketing adjectives, such as `seamless`, `robust`, `powerful` or `effortless`.
- Never invent a fact, a number or a quote to make a sentence flow. Keep every fact the
  draft had. If the new wording needs a fact that you cannot confirm, keep the old one.

## Step 5: self-check

Read the text aloud, or imagine it read aloud.

1. Would a person say this sentence to a colleague? If not, rewrite it.
2. Does any title promise something the body does not deliver?
3. Did you force a list into exactly three items? Cut it to what is real.
4. Is any term used before the reader knows what it means?
5. Would a trained professional find any line condescending? Rewrite it as a plain fact.
6. Any emoji, em dash, en dash, label-colon line or internal code? Remove it.

kilint scores the STE profiles, so it flags contractions in this voice. Do not use a
kilint score as the target for natural-voice text. Use the self-check above.
