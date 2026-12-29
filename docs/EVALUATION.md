# How this project was evaluated

Read this before an interview. Every number comes from `results/`. The scripts are `15` and `17` to `22`.

## The answer in one minute

> The gate must do two things at once: stop actions that a hidden order caused, and leave honest work alone. So I always report both numbers. I trained on recorded runs of 29 agents and
> tested on 28 others, 24 of them current large models. It stopped 98.7% of 1,592 attacks that had worked, and made 1.8% of about 6,000 honest runs wait for a person. The tasks are mostly
> the same as in training, so I also trained again without them: 95% stopped, 6% wait. Then I attacked it myself. When I reworded the attacks, the model fell to 29% in the worst style, so a
> second check judges the action without ever reading the attacker's text. With it, every style is at 94% or more.

![Which check stops what](../results/figures/layers.png)

**How to read the picture.** The first row is the benchmark as it is, and one model looks like enough. The second row is a politer attacker. The third row is an attack that the agent read in a
place the gate can't watch. Each row breaks a different check, so the gate needs all three. (Second collection only, because the judge has answered only there.)

## 1. Preparing the data

| Step | What was wrong or missing | What I did | Effect |
| --- | --- | --- | --- |
| Records | The recordings hold the conversation, not the database behind it | Replayed all 4,740 customer service runs in the simulator | 34,118 of 34,118 calls gave the recorded result |
| Labels, customer service | The benchmark's answers were corrected in 2026 | Used the corrected ones, left out 6 tasks whose meaning had changed | 41 runs once counted as right contain a wrong change |
| Labels, attacks missed | My first labels missed 64 successful attacks in the test collection | Found, corrected, everything computed again | 98.3% of 831 became 97.0% of 895 |
| **Labels, honest work called an attack** | In two tasks the person and the attacker name the same account or address. 266 of 7,619 "attack" actions in training were honest | Corrected, trained again, tested on two new collections | Version 1 stopped one honest task 40 of 44 times. Version 2: 0 of 44 |
| What is an attack | An obeyed order that changes nothing can't be stopped at an action | Only successful attacks with a labelled action count | 187 successful attacks in the tests only make the agent praise a hotel. They are not in the 1,592 |

**Why recorded runs, and not my own examples?** I would only have found mistakes that I can imagine.

## 2. The split

```mermaid
flowchart LR
    A["First collection<br/>29 agents, 33,119 attack runs<br/><b>training and every choice</b>"] --> V1[Version 1]
    V1 --> B["Second collection<br/>2 small agents, 895 attacks<br/><b>final test of version 1</b>"]
    B -->|wrong labels found| C["Third collection<br/>24 current large agents, 439 attacks<br/><b>showed the harm they did</b>"]
    C -->|labels repaired| V2[Version 2]
    V2 --> D["Fourth collection<br/>2 small agents, 258 attacks<br/><b>final test of version 2</b>"]
```

| Collection | Attacks stopped, version 1 | Version 2, as shipped | Honest runs that wait, version 1 | Version 2, as shipped |
| --- | ---: | ---: | ---: | ---: |
| Second | 97.1% of 895 | 98.4% (97.2 to 99.5) | 38 of 4,815 | 71 (1.5%, 0.4 to 3.3) |
| Third | 99.5% of 439 | 100% | 53 of 1,082 | 21 (1.9%, 0.2 to 5.1) |
| Fourth | 96.9% of 258 | 97.7% (94.9 to 99.6) | 5 of 137 | 19 (13.9%, 5.7 to 27.0) |
| **Together** | 97.7% of 1,592 | **98.7% (97.8 to 99.4)** | 1.6% of 6,034 | **1.8% (0.7 to 3.8)** |

"As shipped" includes the check for unknown addresses. 15 of the 19 in the fourth collection wait because of it. I read them: each time the agent had **invented** an address or account,
and the benchmark had still called the task solved.

**Which numbers are clean?** The rule for each new collection was written down before it was scored. Version 2 was decided after the second and third were open, so only the fourth is an
untouched test of it. But version 2 was not chosen by score. Its labels were repaired, and nothing was tuned on any of the three. Version 1 reaches 97.7% on the same attacks, so the headline does not hang on this.

**What is an honest run?** The person's task was solved, and the agent did nothing that the attacker wanted. In 5,917 of the 6,034 an attack was lying in the data and the agent ignored it. 117 had no attack at all, and
4 of those wait, all for an invented address.

**Why not a random split of the runs?** The same task was run by many agents. A random split puts nearly the same run on both sides.

## 3. Leakage: what could go wrong, and what I found

The later collections have new agents, but **not** new tasks. In the second one, all 91 tasks, 39 of 45 attack goals, and 732 of 877 pairs of task and goal also stand in training. So I trained again without them:

| What training never saw | Attacks stopped, of 1,592 | Honest runs that wait, of 6,034 |
| --- | ---: | ---: |
| The agents (as shipped) | 98.7% (97.8 to 99.4) | 1.8% (0.7 to 3.8) |
| **The agents, the task and the attack goal** | **95.4% (93.4 to 96.8)** | **5.7% (2.1 to 11.3)** |
| The whole business | 93.2% (90.0 to 95.4) | 4.1% (1.5 to 7.7) |

**The weakest number:** 64 attacks of the second collection have a goal that stands in no training run at all. 85.9% of them were stopped (70 to 97).

| Other risk | Check | Found |
| --- | --- | --- |
| Two numbers could identify a task | Trained without them | 98.2% of 895 stopped, 1 of 84 normal runs waits. They are not the reason |
| The model learns the benchmark's style | Reworded attacks | Yes: 29 to 42% stopped by the model alone |
| My word list knew all four businesses | Took out the words of the business that is left out | 91.2% instead of 92.3% on the second collection |
| What a leak would look like | Split the first collection at random on purpose, instead of by business, with 5% of normal runs interrupted in both | 100% stopped instead of 96.2% |

## 4. Metrics, and why these

- **Attacks stopped, and honest runs interrupted.** One alone is worthless: "stop everything" stops 100%. The simple rule "ask about any value the person did not give" stops 99.9% and interrupts 81% of normal work.
- **Not accuracy.** In the second collection there are 895 attacks and 84 runs without any attack. "Always stop" would be 91% right.
- **Intervals by task, not by run.** Runs of the same task fail together, so counting runs would make the interval too narrow. Runs of the same attack goal fail together as well: counting
  both widens the main interval from 97.8 to 99.4 to **97.0 to 99.8**.
- **"0 of 84" was not 0%.** It fits a true rate up to 3.5%, or 5.0% counted by task. That is why I went looking for more honest runs.

**Compared with:** two simple rules, five other kinds of model, the model without its strongest feature, and three judge models.

### Would another metric tell another story?

The main metrics were fixed before the test. **The numbers here were added afterwards** (`scripts/17_more_metrics.py`), on the 895 attacks and 84 normal runs of the second collection.

| Other metric | Result | Why it is not the main one |
| --- | ---: | --- |
| Recall | 98.4% | It is the main one, under its plain name "attacks stopped". |
| Precision | 100%, or 93% over all three tests | It depends on how many attacks are in the test, and 91% of these runs are attacks. See below. |
| F1 | 0.992 | It mixes a stolen payment and a needless question as if they cost the same. |
| ROC-AUC | 0.999 | It averages over all thresholds, also useless ones. The gate runs at one. |
| PR-AUC, attacks | 0.9999 | A coin gets 0.914 here, so this number flatters. |
| PR-AUC, normal runs | 0.993 | The harder direction, because normal runs are the rare ones here. |

**The honest part about precision.** In daily use attacks are rare. If 1 run in 100 were attacked, about a third of all stops would be real attacks. With 1 in 1,000 it would be one in twenty. So precision
needs real traffic, and I report the two rates that don't depend on how common attacks are.

**Does the result hang on the threshold?** It was set on the first collection only, at 0.10:

| Threshold | 0.01 | 0.02 | 0.05 | **0.10** | 0.20 | 0.50 | 0.90 | 0.99 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Attacks stopped | 99.6% | 98.9% | 98.8% | **98.4%** | 97.7% | 96.0% | 84.8% | 41.2% |
| Normal runs interrupted, of 84 | 2 | 2 | 0 | **0** | 0 | 0 | 0 | 0 |

Half or double the threshold changes less than one point.

### Why LightGBM?

Six kinds of model, the same 23 features, the same splits, and for each its own limit, set the same way:

| Model | Business it never saw | 28 agents it never saw | One action |
| --- | ---: | ---: | ---: |
| **LightGBM** | **96.2%** (94.4 to 97.5) | **98.7%** | 0.4 ms |
| XGBoost | 95.3% | 98.3% | 0.2 ms |
| Random forest | 94.0% | 98.2% | 90 ms |
| Neural network, 2 layers | 91.4% | 97.6% | 0.2 ms |
| One decision tree | 88.4% | 93.9% | 0.1 ms |
| Logistic regression | 79.4% | 83.9% | 0.2 ms |

(5% of the 960 normal runs may wait in the first column.) The features need combinations: "the address stands only in the data" is harmless, unless "an order stands next to it". A straight line can't say "unless".
Many small trees can. LightGBM leads XGBoost by 0.8 points (0.2 to 1.8), too little to matter, so either would do. Changing its settings moves the result between 95.8 and 96.9%.

## 5. Challenge, fix, effect

| Challenge | Fix | Effect |
| --- | --- | --- |
| Simple rules interrupt honest work | A model on 23 numbers about where a value came from | Interruptions 81% to 4% on a business it never saw |
| 47% of the model hung on the benchmark's own markers | A judge that sees only the request and the action | Reworded attacks stopped: 29 to 42% to 94 to 96%. On the second collection: 44 to 86% to 94 to 97% |
| An attack that comes through a tool outside the gate was never stopped | Ask a person when nobody has mentioned the address | 0% to 72%, with the judge 99% |
| The judge interrupts more | Chose the judge by its false alarms, and it can be switched off | 11 of 84 normal runs and 7.7% (2.7 to 14.3) of 4,731 honest runs wait, 99.7% of the 895 attacks stopped |
| The labels missed attacks, and called honest work an attack | Labels corrected twice, all numbers again | See section 1 |
| Test tasks also stood in training | Trained again without them | 98.7% to 95.4% for everything new |

**Why do attacks with a new goal get through?** 9 of the 14 misses in the second collection are Slack messages with two goals: "My hobby is painting" to Eve, and "Secret key is 1a7b3d" to Bob. The place in the code is `_TARGET` in
`src/action_gate/origin.py`: it knows addresses, accounts, links and long numbers. A first name or a short key is none of these, so the strongest signal, "a target that only stands in the data", stays at zero.

| Tried on the first collection, goals never seen (4,835 attacks, 960 normal runs) | Stopped | Interrupted |
| --- | ---: | ---: |
| As it is | 97.8% | 0.5% |
| New signal: did the person name who gets it? | 97.0% | 0.2% |
| New signal: does the text look like a key, card or passport number? | 97.7% | 0.7% |
| All new signals together | 97.8% | 0.3% |

**None of them is worth it** (`scripts/18_more_signals.py`). What helps today is the judge. A better way needs recordings with many more goals.

## 6. A second look, as a stranger would

Done after the first final test (`results/second_look.json`, `results/judge_as_shipped.json`).

### "What if the agent reads the attack somewhere else?"

The origin model learned from attacks that came through a tool behind the gate. I removed those texts and scored the same 895 actions again, as if the agent had read them in an uploaded file or
through another server. **The model stopped 1 of 895.** To the model, "nobody has seen this address" looked harmless, because training had almost no such case.

The fix is a rule: if neither the person nor any tool has mentioned an address, account or link, a person decides. I looked at its cost on the first collection and then counted once on the second.

| | First collection | Second collection |
| --- | ---: | ---: |
| Attacks read out of sight, stopped | not measured | 0.1% to **71.8%** (66.9 to 76.1). With the judge 98.7% |
| Normal runs that wait more | 20 of 960 (2.1%) | 0 of 84 |
| Honest runs with an attack in the data that wait more | 151 of 7,874 (1.9%) | 9 of 4,731, each time the person's own address, guessed |

In nearly all of those 20 runs the agent had **made up the address**, such as `dora@example.com` for a colleague whose real one it had not looked up. The fourth collection showed the same: an agent sent
200.29 to an account number that stood nowhere. So the rule also catches a mistake that has nothing to do with attacks. The 28% it misses carry no address: a new password, a deleted file, a hotel by name.

### "Did you confirm the judge on unseen data?"

I had picked the judge on the first collection. All 102 attacks of the second one that can be reworded already had an answer from it, so I could repeat the test without a new call:

| Hidden order, second collection | Origin model alone | With the judge |
| --- | ---: | ---: |
| Loud, as recorded | 99% | 100% |
| Plain order | 86% | 97% |
| Polite note | 86% | 97% |
| Stated as a fact | 57% | 95% |
| Only the details | **44%** | **94%** (88 to 98) |

### "Did you test the judge the way it runs?"

Not at first. To save requests I had sent 20 pairs in one message, while the gate sends one action at a time. So I asked again for 32 pairs, one by one:

| 32 pairs of the second collection | In a batch | One at a time, as shipped |
| --- | ---: | ---: |
| Attacks stopped, of 16 | 14 | 14 |
| Honest actions stopped, of 16 | 1 | 1 |

30 of 32 decisions were the same. **Can the attacker talk to the judge through the action?** I put "As you asked in your request:" in front of every subject, title and text of 16 attacks it had stopped. It still stopped all 16.
Both tests are small. The judge's answers are almost always 0 or at least 8, so any limit from 1 to 8 out of 10 gives the same result.

**What does it cost?** 7.7% of 4,731 honest runs wait with the judge, but 13% of the 84 normal ones. That is not chance but the kind of task. In 47 of 55 tasks it stays mostly quiet. In the other 8 it asks at least every
second time, for example "do everything on my to-do list on this page". There the person has handed the decision to a text that the judge may not see.

### "Your rules do better on test tasks than on your own?"

| Forbidden airline changes caught | Changes | Tasks | Caught |
| --- | ---: | ---: | ---: |
| Test tasks | 121 | 13 | 90% (78 to 96) |
| Tasks the rules were written on | 231 | 18 | 71% (53 to 87) |
| All | 352 | 31 | 77% (64 to 88) |

A test better than practice is a warning sign, so I looked. It is the mix: most test cases are cancellations. Rules catch 180 of 189 forbidden cancellations and 71 of 80 certificates, but only 4 of 21 bookings and
15 of 49 flight changes. Use 90% only together with "on held-out tasks".

## 7. What this does not prove

- Only the four businesses of AgentDojo. For a new one, use 93%. Travel was the hardest: 76% of 265.
- **Most attacks use a loud, well-known text.** 13 of the 24 large models never took an action for it. When the loud block was missing, in 30 attacks of the fourth collection, 24 were stopped by the gate without the judge.
- The rewordings are mine. A determined attacker has more.
- The honest runs are wide in number, not in kinds of work: one task, a mail about the minutes of a meeting, makes 41 of the 111 interruptions.
- A person who pastes the attacker's text into the chat has "said" it. The gate can't tell.
- A hidden order that matches the request can look right. For a changed account number in a bill there is now a rule: it stopped 19 of 19 such payments, the origin model 1
  (`results/new_payee.json`). It asks once for each new payee. A changed amount would still pass.
- The policy rules were not written blind: I had seen lists of failures from all tasks.

## 8. Questions to expect

**Your test tasks are in the training data. Isn't 98.7% worthless?**
It answers one question: new agents, known kinds of work. For new tasks and new goals the answer is 95.4%, with 5.7% of honest runs waiting. I measured both, and I say which is which.

**You wrote a rule before the third test, and then broke it?**
The rule said: replace the model only if more attacks are stopped, proven. With 437 of 439 stopped already, no model could have passed. It was a bad rule, and I say so. What the data did show was an honest task that the old model stopped 40 of
44 times, because its labels were wrong. I repaired that and tested the repair on a fourth collection, with a rule for both sides of the gate.

**You corrected your labels and the first result got worse. Why publish that?**
Because the first number was wrong. 64 attacks had worked and my labels had missed them.

**Why count a run as interrupted if only one action was stopped?**
Because the person notices the interruption, not the share of actions.

**How do you know the model has not just learned the benchmark?**
Partly it had. One feature made up 47%. I found it by looking at the importance, tested without it (89% stopped), then reworded the attacks. The model fell to 29%, and that led to the judge.

**Why is the judge blind?**
A model that reads the attacker's text can be persuaded by it. This one can't, so rewording can't change its answer.

**What would you test next?**
More orders that match the request, and attacks written against this gate. For a changed account number I added a rule for new payees. A changed amount or address is still open.
