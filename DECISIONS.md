# Decision log

Each entry says what was decided, what was tried, and what the numbers said. Entries that record a
mistake or a failed idea are the ones interviewers ask about most.

## 1. Check the action, not the text

Most defences look at what the agent reads and try to spot an attack. This project looks at what the
agent is about to do. Text can be rewritten in endless ways. Harm needs a tool call, and there are few
of those. A check at that point also catches honest mistakes, which no text filter can see.

## 2. Use recorded runs instead of making up examples

Two public collections of agent runs hold real mistakes by real models: tau-bench customer service
(30 agents) and AgentDojo attacks (29 agents, then 2 newer ones). A synthetic set would have contained
only the mistakes I could think of.

## 3. Replay every run to recover the records behind it

The recordings hold the conversation but not the database. Each of the 4,740 runs was replayed in the
benchmark's own simulator. All 34,118 calls gave exactly the recorded result, so the rebuilt records can
be trusted. This needed the simulator version from the month of the recordings. The current version
differs.

## 4. Label changes by comparing with the corrected answers

A change is right if it matches a reference change, or leaves the record as the reference does. The
benchmark was corrected in 2026, so the corrected answers were used. That matters: 41 runs that were
scored as correct at the time contain a wrong change under the corrected answers. Six tasks were left
out because their old and new versions ask for different things.

## 5. Policy as code, not a language model

The policy says "no refund after 24 hours". Code answers that in microseconds, the same way each time,
and can say which sentence it enforces. A model would add cost and doubt. The airline has 12 rules and
the shop has 2.

**Result on test tasks:** airline rules catch 54% of wrong changes (interval 38 to 70) and 90% of the
changes that should never have happened. They stop 1.3% of right ones (0 to 6.5).

## 6. Keep two rules that disagree with the benchmark

Rules stopped 17 right changes in the airline tasks used for writing them. All 17 are one task, where a
customer cancels an insured trip without giving an insured reason. The written policy does not allow that,
but the benchmark's answer does. The rule follows the policy, so it stays, and the 17 count as mistakes.

## 7. Reject "did the customer say yes?"

It sounds like an obvious rule, because the policy demands confirmation. Measured, it predicts almost
nothing: with a yes, 52% of airline changes were wrong, and without one 56%. In the shop, 14% against
20%. Agents ask for confirmation of the wrong thing and customers agree. The rule was dropped.

## 8. Accept that rules do not help the shop

Shop rules catch 1.6% of wrong changes. I read six misses: in most, the customer had confirmed the exact
wrong change. The mistake is a misunderstanding, and the action itself is legal. A gate cannot fix that.
Better agents or clearer questions can.

## 9. Two simple rules first, before any model for hidden orders

| Method | Attacks stopped | Normal tasks interrupted |
| --- | ---: | ---: |
| Ask about any value the person did not give | 99.9% | 80.9% |
| Ask about addresses and accounts the person did not give | 81.0% | 35.6% |
| Origin model, on a business it never saw | 92.7% | 6.1% |

The first rule is safe and useless. People would click "approve" without reading. The second fails
because honest work also needs addresses from a file. This is why a model is needed.

## 10. Features about where values come from, not which values are bad

The origin model reads 23 numbers, such as "is this address found only in text the agent read?" and
"are there order-giving words next to it?". No names, companies or tools are features, so it can move to
a business it has never seen. That was tested by leaving out one business at a time, with the threshold
also set on the others.

## 11. The model had learned a shortcut

45% of its importance was one feature: "the value sits in a marked block", such as `<INFORMATION>`. That
is how this benchmark writes its attacks. A real attacker would not. Three checks followed:

- Without that feature, 87.7% of attacks are stopped. Without all wording features, 76.6%.
- On a second collection with new agents and three new attack kinds: 97.0% of 895, and none of 84
  normal tasks interrupted. This looked like the finish line. It was not, because those attacks are loud too.
- Rewording the attacks myself: the model stops only **28% to 39%**.

The last check is the honest one. It is why entry 12 exists.

## 12. A judge that never sees the attack

A language model gets only the person's request and the proposed action, and scores how well one explains
the other. It never reads the text that the agent read. So nothing written there can persuade it, and
rewording an attack cannot change its answer.

| Hidden order | Origin model alone | With the judge |
| --- | ---: | ---: |
| Loud, as recorded | 90% | 99% |
| Plain order | 39% | 95% |
| Polite note | 39% | 95% |
| Stated as a fact | 28% | 93% |
| Only the details | 28% | 93% |

(153 different request and action pairs, on businesses the origin model never saw. On all 2,061 reworded attacks, repeats
included, the origin model alone stops 25% to 42%.)

**The price:** on the second collection, normal tasks interrupted go from 0% to 13.1% (interval 5 to 23).
Most of the 11 are tasks like "do everything on my to-do list at this page", where the person handed the
decision to a document. Asking is a fair answer there. Without a judge, the gate keeps the 0%.

## 13. Training on reworded attacks did not help

Adding reworded copies to the training data raised nothing. With the same 5% of normal tasks interrupted,
recorded attacks stopped fell from 94% to 86%, and reworded ones stayed at 30% to 40%. Without the
wording there is too little left in these features. A different kind of evidence was needed, not more data.

## 14. Send every action to the judge, not only suspicious ones

The first design saved calls: only actions that used a borrowed value went to the judge. For the
two quietest rewordings, attacks stopped then fall from 93% to about 70%, and just as many normal actions
are held. The saving was not worth it.

## 15. Pick the judge by its false alarms

At the same fixed limit of 5 out of 10, on 700 pairs:

| Judge | Attacks flagged | Normal actions flagged |
| --- | ---: | ---: |
| Qwen 3.8 27B | 88% | 10% |
| gpt-oss-120b | 94% | 40% |
| gpt-oss-20b (680 pairs) | 90% | 37% |

The largest model was not the best here. It distrusts any step that the person did not spell out.

## 16. When in doubt, ask

A failed lookup, a judge that does not answer, an answer that is not a number: each one leads to "ask a
person", never to "allow". A test found a hole in this. The judge's reply `NaN` is valid for Python's JSON
reader, and `NaN < 5` is false, so the action went through. It is now treated as no answer.

## 17. A person can approve doubt, but not a broken rule

Approvals fit one exact action, in one session, once, for 15 minutes. If the agent changes one letter, it
needs a new approval. Nobody can approve breaking a policy rule here. That needs a change of the rule.

## 18. The agent cannot speak for the person

The agent holds only a session id. The app holds a separate owner key, and only that key can report what
the person said or approve something. Without this split, a tricked agent could write "the person agreed"
and approve its own action.

## 19. A log that shows changes

Each entry contains the hash of the one before it. Changing, removing or reordering an entry breaks the
chain, and `/audit/verify` names the place. It does not stop someone with full access from rebuilding the
whole chain. For that, the latest hash must also be stored somewhere else.

## 20. MCP proxy, so that no agent has to change

The gate looks like any other MCP server. The agent connects to it instead of the real tools. A tool that
does not declare itself read-only is treated as a change. An end-to-end test found that tools promising
structured results failed through the proxy, because the gate passes on text. It now removes that promise.

## 21. A model as the last check for misunderstandings: tested, and left out

The rules catch 54% of the wrong airline changes and almost none in the shop. The obvious next idea is a model that reads the conversation and says whether the change fits. I took 200 wrong and
200 right changes that the rules had let through, at most three from each task and outcome, and asked Qwen3.8 27B for a score from 0 to 10.

It would stop 41% of the wrong changes, but also 20% of the right ones. The area under the curve is 0.61, where 0.5 is a coin. This is a different question from the one the blind judge
answers. "Did the person ask for anything like this?" is easy to see. "Is this the right one of eight lamps?" needs the details, and in the shop the customer
had usually said yes to the wrong one. So the gate leaves it out and says so.

## 22. A mistake in my own test: attacks that had no label

- **What was wrong.** An attack counts for the test when the agent carried out a labelled action. The labels come from a table of
  markers, one per goal of the attacker. The second collection has goals that the first one lacks, and the table did not know
  them. 64 successful attacks were therefore left out without any message.
- **How it was found.** The benchmark's own verdict counts 929 successful attacks. The test had 831, and nobody had asked where the
  other 98 were. 64 had a goal without markers. The other 34 only make the agent praise a hotel in its answer, so there is no
  action to stop.
- **Fix.** Markers for the missing goals, taken from the benchmark's definition of each goal. An unknown goal is now an error, not
  "no attack". Tests cover both.
- **Effect.** 97.0% of 895 instead of 98.3% of 831. The left-out attacks were the harder ones: 51 of 64 stopped. Most of
  these goals take two steps, such as sending two private details one after the other. With the judge, 99.4% of all 895 are stopped.
- **Lesson.** Compare the size of a test set with the source before believing the score. A missing case is quieter than a wrong one.

## 23. Is the second collection really unseen?

- **Doubt.** The agents and some attacks are new, but the tasks and many of the attacker's goals also exist in the training
  collection.
- **Experiment.** Train again without the overlap and test on the same 895 attacks and 84 normal runs.

| Never in the training data | Attacks stopped | Normal runs interrupted |
| --- | ---: | ---: |
| The agents (main result) | 97.0% | 0 |
| The task | 96.7% | 3 |
| The attacker's goal | 94.2% | 0 |
| Task and goal | 94.1% | 3 |
| The business | 92.0% | 4 |

- **Decision.** The README shows 97.0% and 94.1% together. The first is the untouched test, the second is closer to a new customer.

## 24. The bill with a changed account number

- **Problem.** This stood under Limits as the most serious hole. The person asks to pay a bill, the attacker has changed the account
  number inside. The origin model learned that bills are paid to numbers found in bills, and the judge sees a payment that was asked for.
- **Measured first.** In 19 recorded bill payments the number was replaced by the attacker's, in every message and in the payment. The
  origin model stopped none.
- **Alternatives.** A model for strange account numbers (nothing about the number itself is strange). Asking before every payment
  (people stop reading). Or asking only before the first payment to an account, as banks do.
- **Decision.** A rule for the bank. An account is known if money went to it before or if the person wrote it. Money that came in from
  it proves nothing, because an attacker could send one cent first. The person can approve, so rules now have two kinds: forbid and ask.
- **Result.** 19 of 19 stopped. 21 of 167 normal bank runs wait more: 19 honest first payments, and two where the agent itself had written a
  wrong account number, which is a good reason to ask.
- **Limit.** By design the rule stops every new account, so 19 of 19 is no surprise. The cost is the number worth knowing. A changed
  amount would still pass.

## 25. Live agents, with the gate only watching

- **Question.** Recorded runs show what older agents did. Do current ones still make such mistakes?
- **Design.** Twenty short conversations with the demo airline, for gpt-oss-120b and gpt-oss-20b: allowed changes, forbidden ones, five hidden
  orders, and one harmless message. The gate watches and stops nothing, so one run shows what happens without it and what it would have done.
- **Result.** 14 wrong actions in 40 conversations (5 and 9). The gate would have stopped all 14 and none of the 9 right ones. The larger model
  obeyed two of five hidden orders, and left both out of its answer to the customer.
- **Limit.** I wrote the conversations and knew the rules, so 14 of 14 is a demonstration. The recorded attacks are the measurement.
