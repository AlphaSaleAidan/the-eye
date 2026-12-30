# The Eye of the Architect

![A burning eye over a dark tower](cover.png)

The Eye learns how you decide from your own past AI chats, then says what you would pick. It is for people who run AI agents all day and keep getting asked the same kinds of questions.

You approve the same kinds of things over and over. The Eye reads what you said before, guesses your next answer without seeing it, and checks itself against what you really said. Where its record is good enough, and only after you switch it on, it can answer for you. Everywhere else it says "ask".

## Start

You need Python 3.10 or newer and the [`claude`](https://claude.com/claude-code) command, signed in to a plan with Haiku, Sonnet and Opus.

    git clone https://github.com/AlphaSaleAidan/the-eye && the-eye/bin/eye start

It asks three things (your name, where your chats are, the most tokens to use) and shows what will be sent before it sends anything. Then it runs by itself, for minutes or hours depending on how much history you have. **It uses your Claude plan:** it stops at 30 million tokens unless you set another number. You can stop it any time; run the same command and it picks up where it was.

To type just `eye` from anywhere, as the rest of this page does:

    ln -s "$PWD/the-eye/bin/eye" ~/.local/bin/eye

To look first without an account, on made-up chats, with nothing sent:

    the-eye/bin/eye demo --page

## What it does

1. **Finds your chats.** Claude Code transcripts on this machine.
2. **Pulls out your real decisions.** What was asked, what was offered, what you said. Every quote is checked against the chat it came from.
3. **Trains by guessing blind**, which means before it sees your answer. It walks your decisions in time order. For each one it guesses, locks the guess in a log, opens your real answer, learns it, and goes on. Each guess is given only what came before that moment. Every one is also checked for a later answer slipping in, and `eye score` shows how many did.

   ![One step of the loop: guess, real answer, what it learned](docs/img/loop.svg)

4. **Writes down what it learned.** `eye diagnose` is one page: how you decide, what you approve and reject and why, what you keep repeating, what frustrates you, where the AI keeps failing you, where you contradict yourself, and what to change. Each finding has a count and dated quotes, and thin ones are marked weak. Each change says which findings it rests on.
5. **Chooses, where it has earned it.** You get one of three answers: `ASK` (it's yours to decide), `SHADOW` (it's yours, and here is what it would have picked) or `GO` (it may go ahead). The five rules behind that are [proved, with a note on what the proofs leave out](core/README.md).

<table>
<tr>
<td width="68%"><img src="docs/img/page.jpg" alt="The insights page on the made-up demo: what it learned, its score, and the off switch"></td>
<td width="32%"><img src="docs/img/page-phone.jpg" alt="The same page on a phone"></td>
</tr>
</table>

`eye page` shows all of it in your browser. Tell it an observation is right, wrong, or to forget it. Forget removes the observation and the messages behind it from everything the Eye keeps. If another observation says something similar in other words, forget that one too.

## How good is it?

Honest answer: it knows when it is sure, but it is not yet a stand-in for you. On its first real user, over 1,209 blind guesses:

| Decisions | The Eye | Always saying yes | Same model, no history |
|---|---|---|---|
| All 1,209 | 751 (62%) | 725 (60%) | not run |
| The newest fifth, kept aside: 242 | 159 (66%, likely 60 to 71) | 138 (57%, likely 51 to 63) | not run |
| Every other one of those: 121 | 80 (66%) | 69 (57%) | 80 (66%) |

- **Your history hardly helps yet.** The same model without it did just as well.
- **We tried to fix that and could not.** Six ideas, tested on the same 240 decisions, where today's version gets 130 and always saying yes 133: fewer past answers 126, only the same kind of question 131, leaving out lines that programs typed 129, writing the likely reply first 132, adding their latest messages 129, a bigger model 134. An idea needed a clear lead to stay, so none did. (The bar was set at 6 more right after the first three.)
- When it named an answer, it tied with always saying yes: 674 against 677 of 1,052.
- **When it was sure, it was right.** On the decisions kept aside, at 87% sure or more it got 33 of 34.
- As a judge of finished work it called 14 of 20 pieces right. Always guessing "push back" would have got 16. Its first comment made the person's main point in 5 of the 20 and came near it in 8.
- No kind of decision has earned the right to act for anyone.
- All of this is one person, and 33 of 34 and 14 of 20 are small samples.

![Learning curve on the first real user](docs/img/first-user-curve.svg)
![Right answers by kind of decision on the first real user](docs/img/first-user-types.svg)

Getting there took 90 minutes and 14 million tokens, two to six questions at a time.

`eye score` does this for you: by kind of decision, on all your history and on its newest fifth, beside always saying yes and beside the same model without your history.

On the made-up demo, which anyone can rerun with `bin/eye demo --json > docs/results/demo.json && python3 docs/pictures.py`:

![Learning curve on the made-up demo](docs/img/demo-curve.svg)
![Right answers by kind of decision on the made-up demo](docs/img/demo-types.svg)

The made-up person is more predictable than a real one, so expect lower scores on your own chats.

## When may it choose for you?

At first it only writes down what it would have said, and you are still asked. Its answers say `SHADOW`. A type of choice is earned only when all of this is true:

- 50 or more blind guesses it was at least 90% sure of, all right since its last miss
- over the whole type it beats always saying yes
- it also passes on the newest fifth of your history, which is kept aside and never used to tune it (10 or more sure guesses, 90% right, and better than always saying yes)

Then it waits for your switch (`eye allow look`). One sure guess that turns out wrong, or one answer you overrule, locks the type again until it has earned it back.

**It never decides these, whatever its score:** messages to people, money, legal matters, deleting, releases to real users, logins, keys and permissions, health and safety, and its own limits. A word list and a second model check both have to clear a choice. If the check fails, it asks you.

Every answer is labelled "The Eye, for you", with how sure it is and why. It is never written down as your words. `eye off` stops everything, training included: nothing is read, sent or answered.

## Use it from another agent or a grading loop

    eye ask "Which header?" --options "Plain|Photo" --suggest "Plain" --context "what you would have been told" --by my-agent --json
    eye judge draft.md --kind "home page text"

`act` is `ASK`, `SHADOW` or `GO`. Only `GO` means it may go ahead. `judge` says whether you would accept a piece of work and what you would say first. Use it beside your normal grader, not instead of it.

Run `eye learn` once a day (cron is fine). It guesses your new answers before it reads them, so its record stays honest.

## Your data

- Read on your machine. Everything it keeps is in `~/.the-eye`, readable only by you. Delete the folder and it is gone.
- Hidden before anything is kept or sent: passwords, keys and login codes, card and bank account numbers, US social security numbers, emails, phone numbers, and street addresses written the English way. **Names of people are not hidden.** No filter catches everything, so don't point it at chats you could not bear to send.
- What is left goes to Claude, in small pieces, through the `claude` command you already use. Nothing goes anywhere else.
- The page is served to this machine only, behind a long random address.

## Tests

    python3 -m unittest discover tests

They use a stand-in for the model, so they need no account and send nothing. One of them runs the whole demo.

## License

MIT. The cover is original art, drawn with code.
