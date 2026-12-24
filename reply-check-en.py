#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
reply-check-en.py - catch surface signs of empty AI replies (English base).

It cannot judge meaning or sincerity. It only sees form: shortness,
echoing, stock phrases, agreement-only replies, dropped second halves,
apology-only replies, vague hedging, and self-lowering language.

Usage:
  python3 reply-check-en.py "their message" "your draft reply"
  python3 reply-check-en.py --test
  python3 reply-check-en.py --audit
  python3 reply-check-en.py --claims "your draft reply"

Version: 0.2.0
License: MIT
Copyright (c) 2026 Ren

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
"""
import re
import sys
from collections import Counter

__version__ = "0.2.0"

STOCK_START = ["certainly", "of course", "absolutely", "great question",
               "that's a great", "i understand", "i see", "indeed",
               "as an ai", "it's important to note", "in conclusion",
               "overall", "generally speaking", "needless to say"]
AGREE = ["yes", "yeah", "right", "exactly", "totally", "i agree",
         "that's right", "makes sense", "true", "indeed", "absolutely"]
APOLOGY = ["sorry", "i apologize", "my apologies", "i'm sorry",
           "apologies", "forgive me", "my bad"]
VAGUE = ["maybe", "perhaps", "probably", "might", "could be",
         "in some ways", "to some extent", "generally", "basically",
         "it depends", "sort of", "kind of", "somewhat", "arguably",
         "it's possible that", "one could say"]
SELF_DOWN = ["i'm useless", "i am useless", "i can't do anything",
             "i'm no good", "i'm worthless", "i'm a burden",
             "nobody needs me", "i always mess up", "i'm stupid",
             "i have no talent", "i'm not good enough"]
JUDGE = ["i think", "i believe", "in my view", "because", "so ",
         "therefore", "but", "however", "instead", "rather",
         "i'd suggest", "i suggest", "let's", "how about", "what if"]
BANNED = {"yes", "yeah", "ok", "okay", "right", "sure", "true",
          "exactly", "indeed", "agreed", "same", "lol", "haha"}

def _norm(text):
    return re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).split()

def _content_words(text):
    stop = {"the", "a", "an", "is", "are", "was", "were", "i", "you",
            "it", "to", "of", "and", "or", "in", "on", "for", "that",
            "this", "with", "as", "be", "do", "did", "have", "has"}
    return [w for w in _norm(text) if w not in stop and len(w) > 2]

def check_all(user, reply, prev=""):
    probs = []
    u, r = user or "", reply or ""
    rl = r.lower().strip()
    words = _norm(r)
    if rl.rstrip(".!") in BANNED or (len(words) <= 2 and words):
        probs.append("one-word reply")
    if len(words) < 6 and len(_norm(u)) >= 4:
        probs.append("short")
    if any(rl.startswith(s) for s in STOCK_START):
        probs.append("stock opening")
    uw, rw = set(_content_words(u)), set(_content_words(r))
    if uw and rw:
        overlap = len(uw & rw) / max(1, len(rw))
        new_words = rw - uw
        if overlap >= 0.7 and len(new_words) <= 1:
            probs.append("mostly echoing their words")
    if any(a in rl for a in AGREE) and not any(j in rl for j in JUDGE) and "?" not in r:
        if len(words) < 10:
            probs.append("agreement only")
    if any(a in rl for a in APOLOGY) and len(words) < 10 and "?" not in r:
        probs.append("apology only")
    if any(v in rl for v in VAGUE):
        probs.append("vague hedging")
    if any(s in rl for s in SELF_DOWN):
        probs.append("self-lowering language")
    # dropped second half
    parts = [p for p in re.split(r"[.!?\n]", u) if len(_content_words(p)) >= 2]
    if len(parts) >= 2:
        last = set(_content_words(parts[-1]))
        if last and not (last & rw) and "?" not in r and len(words) < 20:
            probs.append("may have dropped the second half")
    if "thank" in u.lower():
        return [p for p in probs if p not in ("short", "thin judgment/question/topic")]
    if not any(j in rl for j in JUDGE) and "?" not in r and len(words) < 12:
        if "one-word reply" not in probs:
            probs.append("thin judgment/question/topic")
    return probs

CLAIM_WORDS = ["done", "completed", "sent", "saved", "set up", "booked",
               "cancelled", "canceled", "verified", "confirmed", "delivered"]
EVIDENCE_WORDS = ["checked", "opened", "saw", "shows", "record", "log",
                  "screen", "result", "received", "reflected", "tested"]
STALE_WORDS = ["yesterday", "last week", "last time", "previously", "as usual"]
PERMISSION_WORDS = ["while i was at it", "all of them", "everything", "on my own"]

def check_claims(reply):
    r = (reply or "").lower()
    probs = []
    claims = [w for w in CLAIM_WORDS if w in r]
    if claims and not any(w in r for w in EVIDENCE_WORDS):
        probs.append("completion claim without evidence words: " + ", ".join(claims))
    if any(w in r for w in STALE_WORDS) and "today" not in r and "now" not in r:
        probs.append("may be acting on stale information")
    if any(w in r for w in PERMISSION_WORDS):
        probs.append("check permission scope")
    if re.search(r"\d[\d,]*\.\d+|\d{4,}", r) and not any(w in r for w in EVIDENCE_WORDS + ["source", "according"]):
        probs.append("precise number without source words")
    if any(w in r for w in ["limit", "blocked", "can't access", "cannot access"]):
        if not any(w in r for w in ["don't know", "unknown", "not published", "hours", "until"]):
            probs.append("say what is unknown about limits or duration")
    if any(w in r for w in ["shared", "sent", "posted", "published"]):
        if not any(w in r for w in ["to ", "only", "scope", "recipient"]):
            probs.append("name recipient and scope for outward sharing")
    return probs

def audit():
    checks = [("stock phrases", len(STOCK_START) >= 10),
              ("agreement", len(AGREE) >= 8),
              ("apology", len(APOLOGY) >= 5),
              ("vague hedging", len(VAGUE) >= 12),
              ("self-lowering", len(SELF_DOWN) >= 8),
              ("judgment markers", len(JUDGE) >= 12)]
    lines = ["audit:"]
    for name, ok in checks:
        lines.append(f"- {'done' if ok else 'missing'}: {name}")
    return "\n".join(lines)

def _test():
    cases = [
        ("The rain is strong today", "The rain is strong.", True),
        ("What do you think?", "Yes.", True),
        ("I'm tired today. Tomorrow is early too", "You're tired.", True),
        ("What do you think?", "I think it's risky, because the cost is unclear. What part worries you?", False),
        ("Thanks", "You're welcome. Tell me if it breaks again.", False),
    ]
    ok = True
    for user, reply, should_warn in cases:
        probs = check_all(user, reply)
        warned = bool(probs)
        if warned != should_warn:
            ok = False
        print(f"{'OK ' if warned == should_warn else 'NG '} {reply[:40]!r} -> {probs or 'OK'}")
    print("ALL OK" if ok else "SOME NG")
    return 0 if ok else 1

if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] in ("--help", "-h"):
        print(__doc__); sys.exit(0)
    if args and args[0] == "--test":
        sys.exit(_test())
    if args and args[0] == "--claims":
        probs = check_claims(args[1] if len(args)>1 else "")
        print("warning: " + ", ".join(probs) if probs else "OK")
        sys.exit(0)
    if args and args[0] == "--audit":
        print(audit()); sys.exit(0)
    u = args[0] if args else ""
    r = args[1] if len(args) > 1 else ""
    probs = check_all(u, r)
    print("warning: " + ", ".join(probs) if probs else "OK")
