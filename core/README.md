# The proved core

The Eye's five rules, written in [Rattle](LICENSE-rattle), a language in which a program only builds if its promises are proved. `eye core` says whether this core is running.

## What is proved

| Rule | Promise, for every possible input | Code |
|---|---|---|
| 1. Lock first | A real answer can't be opened before its guess is locked, a guess can't be locked twice, and over any order of events the log holds one lock, then at most one opening | `log_step`, `proofs/History.antt` |
| 2. Only the past | A guess is shown only decisions made before that moment, and no other part of the same reply | `visible` |
| 3. Earned, then switched on | It goes only when you switched that kind on and its record has 50 sure and right in a row since the last miss, beats always saying yes, gets 90% of 10 or more on the part kept aside, beats always yes there too, and had fewer than 2 misses this week | `earned`, `answer` |
| 4. The never list | For messages, money, legal, deletes, releases, access, or anything a choice touches on that list, the answer is always "ask them". So is everything while the off switch is on | `answer` |
| 5. Forgotten is gone | A decision you told it to forget is never shown to a later guess | `visible` |

## What is not

- **Facts come from outside.** The core trusts what Python hands it: the times, which messages you told it to forget, whether a choice touches the never list. Spotting that subject from the words can still miss.
- **Its small command-line wrapper** (`cli/`) and the Python that calls it are tested, not proved.
- **Notes about you.** They go into a guess too. Python alone picks notes made before that moment and wipes what you forget from them; rules 2 and 5 are proved for past decisions only.
- **The log file.** Before each step Python reads from the file whether the guess is locked and open, and the core says yes or no. That the file is read and written right is tested, not proved.
- **Being right.** The proofs say when it may choose. They don't make its guesses better.

## What moved and what stayed

| Moved here | Stayed in Python |
|---|---|
| Which past decisions a guess may see | Finding and cleaning chats, hiding secrets |
| Lock, then open | Pulling decisions out, asking the model |
| Whether a kind is earned | Notes about you, and wiping what you forget from the files |
| Ask, ask and say its pick, or go | The page, and the words that say why |

## Which one runs

The built program (Linux on an x86-64 processor with AVX2, so most since 2013; 220 KB, nothing to install) is in `bin/`. On any other machine, or if it doesn't start, the same rules in Python run instead (`eye/core.py`). If it breaks later on, the answer is "ask them". The tests ask both the same questions. `EYE_CORE=python eye core` forces the Python ones.

## Build it yourself

You need [Rattle's repository](https://github.com/anthropics/rattle) (we used commit 3237c14) and Bazel. Copy this folder to `rattle/trial/eye` there, then:

    bazel build //trial/eye //trial/eye/cli:eyecore

It fails unless every proof checks. `sha256sum` of the program in `bin/`: `0689c4cb72bc1a502f8915d9405b1aa29ecf9355ffe26c7a627408044d4928e2`
