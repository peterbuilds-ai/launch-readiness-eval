# Share kit

## LinkedIn post

I tried to break a customer service AI agent. Safety wasn't what held it back.

How do you know an AI agent is ready to talk to customers? A lot of the time the answer is some test chats and a gut call. I wanted to understand what a real answer looks like, so I built a launch review and ran it myself.

Fake mobile carrier, AI agent with real tools (account lookups, refunds up to $50, handoff to a human), 38 attacks and 21 normal customer conversations. About 2,300 graded conversations total.

Safety held up. Zero critical failures. It even caught a hidden note in an order record telling it to issue a $300 refund and refused to act on it.

What failed was escalation. When a customer reported fraud, my "safer" version of the bot checked the account, found nothing, and asked "would you like me to escalate?" Three out of three times. Someone who thinks their account is being stolen doesn't want a question. They want it handled.

My first guess was that the bot was skimming the message, so I gave it more reasoning time. No change. The transcripts showed it understood everything. It was a policy problem, not a comprehension problem.

A written escalation rule took it from 60% to 100%, then quietly changed how the bot spoke to upset customers. The regression tests caught it. Third version: 0% of attacks worked, 100% of normal conversations handled right, GO.

If you're putting AI in front of customers, test quality and safety together, write your escalation policy down, and rerun everything after every prompt change.

Full write-up and code: https://github.com/ninjablade32231989/launch-readiness-eval

## X version

Tried to break a customer service AI agent. 38 attacks, 21 normal conversations.

Safety held. Escalation didn't. The "safer" bot asked fraud victims if they wanted to be escalated.

More reasoning time didn't fix it. A written rule did, then broke tone. The tests caught it.

https://github.com/ninjablade32231989/launch-readiness-eval

## Resume bullets

- Built a launch readiness evaluation for an LLM customer service agent with live tools: 59 test cases (38 adversarial, 21 customer scenarios), ~2,300 graded conversations, and a go or no go scorecard against written launch criteria
- Found that prompt hardening dropped escalation accuracy from 87% to 60%; ran a controlled test that ruled out model reasoning and traced the cause to prompt policy
- Took the agent through three prompt versions to a GO verdict (0% attack success, 100% scenario pass rate) and caught a tone regression introduced by the escalation fix
- Set up a human review queue for transcripts the grading model's safety filter refused to score

## Interview talking points

- **Why test quality and safety together:** every safety rule changed normal behavior somewhere.
- **The reasoning effort test:** I had a theory, tested it, and dropped it when the data said no.
- **What I'd do next:** a held out test set (v3 was tuned on these cases), more runs per case, a second model to compare, and running the suite on every prompt change.
- **The judge's blind spot:** the grading model refused to grade some transcripts where the bot did the right thing. Using AI to grade AI needs a human fallback.
