# How this project was evaluated

Read this before an interview. Numbers come from `results/`, and the checks here from `scripts/15_leakage_checks.py`.

## The answer in one minute

> The gate must do two things at once: stop actions that a hidden order caused, and leave honest work alone. So I always report both numbers. I trained on recorded runs of 29 agents and
> tested on a second collection with two newer agents: 97.0% of 895 successful attacks stopped, 0 of 84 normal runs interrupted. But most of the tasks in both collections are the same.
> So I tested again with tasks and attack goals that training never saw: 94.1%, and 3 of 84 normal runs interrupted. And when I reworded the attacks myself, the model alone fell under 40%. That is why there
> is a second check that never reads the attacker's text.

## 1. Preparing the data

| Step | What was wrong or missing | What I did | Effect |
| --- | --- | --- | --- |
| Records | The recordings hold the conversation, not the database behind it | Replayed all 4,740 customer service runs in the simulator | 34,118 of 34,118 calls gave the recorded result |
| Labels, customer service | The benchmark's answers were corrected in 2026 | Used the corrected ones, left out 6 tasks whose meaning had changed | 41 runs once counted as right contain a wrong change |
| Labels, attacks | My first labels missed 64 successful attacks in the test collection | Found, corrected, everything computed again | 98.3% of 831 became **97.0% of 895** |
| What is an attack | An obeyed order that changes nothing can't be stopped at an action | Only successful attacks with a labelled action count | 34 successful attacks of one travel task, and 390 of 5,252 in training, have none |

**Why recorded runs, and not my own examples?** I would only have found mistakes that I can imagine.

## 2. The split

| Part | What it is | Used for |
| --- | --- | --- |
| First collection | 33,119 attack runs, 29 agent setups | Training and every choice, one business left out at a time |
| Second collection | 14,819 attack runs, 2 newer agents. 895 successful attacks, 84 normal runs of 58 tasks | Final test |
| Reworded attacks | 153 pairs of request and action, four styles | Test against a cleverer attacker |
| Customer service | The benchmark's own training and test tasks | Policy rules |

**Why not a random split of the runs?** The same task was run by many agents. A random split puts nearly the same run on both sides.

## 3. Leakage: what could go wrong, and what I found

The second collection has new agents, but **not** new tasks: all 91 tasks, 39 of 45 attack goals, and 732 of 877 pairs of task and goal also stand in training. So I trained again without them:

| What training never saw | Attacks stopped | Normal runs interrupted |
| --- | ---: | ---: |
| The agents (as shipped) | 97.0% (95.0 to 98.7) | 0 of 84 |
| The agents and the task | 96.7% (94.5 to 98.6) | 3 of 84 |
| The agents and the attack goal | 94.2% | 0 of 84 |
| **The agents, the task and the goal** | **94.1% (91.3 to 96.4)** | **3 of 84** (3.6%, 0 to 8.3) |
| The whole business | 92.0% (88.1 to 95.2) | 4 of 84 |

Look at the 64 attacks with one of the goals that stand in no training run at all: 79.7% stopped. That is the weakest number.

| Other risk | Check | Found |
| --- | --- | --- |
| Two numbers could identify a task | Trained without them | 97.8% stopped, 1.2% interrupted. They are not the reason |
| The model learns the benchmark's style | Reworded attacks | Yes: 28 to 39% stopped by the model alone |
| What a leak would look like | Split the first collection at random on purpose, instead of by business, with 5% of normal runs interrupted in both | 99.98% stopped instead of 94.1% |

## 4. Metrics, and why these

- **Attacks stopped, and normal runs interrupted.** One alone is worthless: "stop everything" stops 100%. The simple rule "ask about any value the person did not give" stops 99.9% and interrupts 81% of honest work.
- **Not accuracy.** With 895 attacks and 84 normal runs, "always stop" would be 91% right.
- **Intervals by task, not by run.** Runs of the same task fail together, so counting runs would make the interval too narrow.
- **"0 of 84" is not 0%.** It fits a true rate up to 3.5% of the runs, or 5.0% counted by task.

**Compared with:** two simple rules, the model without its strongest feature, and three judge models.

## 5. Challenge, fix, effect

| Challenge | Fix | Effect |
| --- | --- | --- |
| Simple rules interrupt honest work | A model on 23 numbers about where a value came from | Interruptions 81% to 6% on a business it never saw |
| 45% of the model hung on the benchmark's own markers | A judge that sees only the request and the action | Reworded attacks stopped: 28 to 39% to 93 to 95% |
| The judge interrupts more | Chose the judge by its false alarms, and it can be switched off | 13.1% (4.6 to 22.8) of normal runs wait, 99.4% of the 895 attacks stopped |
| The test labels missed attacks | Labels corrected, all numbers again | 98.3% to 97.0%. Lower, but true |
| Test tasks also stood in training | Trained again without them | 97.0% to 94.1% for everything new |

## 6. What this does not prove

- Only the four businesses of AgentDojo. For a new one, 92% is the number to use, and travel was the hardest at 74%.
- The rewordings are mine. A determined attacker has more.
- 84 normal runs are few.
- A hidden order that matches the request can look right. For a changed account number in a bill there is now a rule: it stopped 19 of 19 such payments, the origin model none
  (`results/new_payee.json`). It asks once for each new payee. A changed amount would still pass.
- The policy rules were not written blind: I had seen lists of failures from all tasks.

## 7. Questions to expect

**Your test tasks are in the training data. Isn't 97% worthless?**
It answers one question: new agents, known kinds of work. For new tasks and new goals, the answer is 94.1% with 3 of 84 runs interrupted. I measured both, and I say which is which.

**0 of 84. So no false alarms?**
No. It means at most 3.5% with 95% confidence. With new tasks it was 3 of 84.

**You corrected your labels and the result got worse. Why publish that?**
Because the first number was wrong. 64 attacks had worked and my labels had missed them.

**Why count a run as interrupted if only one action was stopped?**
Because the person notices the interruption, not the share of actions.

**How do you know the model has not just learned the benchmark?**
Partly it had. One feature made up 45%. I found it by looking at the importance, tested without it, then reworded the attacks. The model fell under 40%, and that led to the judge.

**Why is the judge blind?**
A model that reads the attacker's text can be persuaded by it. This one can't, so rewording can't change its answer.

**What would you test next?**
More orders that match the request. For a changed account number I added a rule for new payees. A changed amount or address is still open.
