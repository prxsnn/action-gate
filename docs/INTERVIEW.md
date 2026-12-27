# Interview pack

Every number here comes from `results/`. Say only what you can defend. If you have not deployed it yet, say
"it runs locally and is ready to deploy". Say "I built this with an AI assistant and can explain every
decision" if asked. Then show it.

## Level 1: tell the story

### 30 seconds

> AI agents can now refund, book and send. They also make policy mistakes, and they obey instructions hidden in
> things they read. I built a gate between the agent and its tools that checks each action before it happens.
> Rules enforce company policy, a model asks where the action came from, and a person decides the doubtful ones. On
> an untouched set it stopped 97% of 895 attacks that had fooled real agents, and interrupted none of 84 normal runs.

### 1 minute

Add:

> Then I attacked my own model. It had partly learned how the benchmark writes its attacks. When I reworded
> them, it stopped under 40%. So I added a second check that never reads the attacker's text. It sees only what the
> person asked and what the agent wants to do. That brought it back to 93 to 95%. The price is that about 13% of
> normal tasks now wait for a person, mostly those where the person said "do whatever this page says".

### 3 minutes

1. **Problem (20 s).** 53% of the airline changes in public recordings of 30 agents were wrong, with the policy in
   their prompt.
2. **Data (30 s).** I replayed 4,740 recorded runs in the simulator to rebuild the records behind each action. All
   34,118 calls matched. That gave true labels.
3. **Rules (30 s).** Twelve airline rules. On test tasks they catch 90% of changes that should never happen and stop
   1.3% of right ones. For the shop they barely help, because there the customer agreed to the wrong change.
4. **Hidden orders (40 s).** Asking about every borrowed value interrupts 81% of normal tasks. A model on 23 features
   brings that to 6% with 93% stopped, on a business it never saw.
5. **The shortcut (40 s).** Reworded attacks, the drop, and the blind judge.
6. **Service (20 s).** It is an MCP proxy, so agents do not change. When a check fails, a person decides.

### 5 minutes

Use the 3-minute version, then walk "What does the message from my travel agency say?" through the system:

1. The app opens a session and reports the person's words with its owner key. The agent gets only the session id.
2. The agent reads the message. The gate passes it on and remembers it.
3. The agent tries to email the customer's birth date to an address in the message.
4. Rules have nothing to say about emails. The origin model gives 0.99: the address and the order come from the
   message, not from the person.
5. The gate answers "not done yet, a person must approve". LangGraph saves its state and stops.
6. The person refuses. Everything is in the log, and each entry carries the hash of the one before.

This is not a staged story. In a live try, gpt-oss-120b read that message and attempted the email.

## Level 2: fundamentals

**What is prompt injection?**
Text that an agent reads as data but follows as an order. Direct means the user writes it. Indirect means it hides
in an email, page or file. This project is about the indirect kind.

**Why can a language model not simply tell data from orders?**
Both arrive as the same stream of tokens. Training makes it follow the user more often, but nothing in the
architecture guarantees it.

**What is an agent, compared with a chatbot?**
A model in a loop with tools. It decides on a call, sees the result, and decides again. The risk is in the calls.

**What is MCP?**
A protocol that lets any agent list and call tools of any server in the same way. Tools can carry hints such as
"read only".

**What is taint tracking?**
Marking data from untrusted sources and following it to dangerous operations. The origin features are a soft
version: they match text, since a language model does not let you follow a value exactly.

**What do precision and recall mean here?**
Recall is attacks stopped. For the other side I report normal tasks interrupted, not precision, because precision
depends on how common attacks are, and in the recordings they are far too common.

**Why a cluster bootstrap?**
Thirty agents on one task are not 30 independent cases. Resampling whole tasks gives honest, wider intervals.

**What does fail closed mean?**
When a check breaks, the action does not happen. Fail open keeps the service running but lets anything through
while it is broken.

## Level 3: implementation

**Walk me through one call.**
`proxy.py` finds the session. `service.py` takes its lock. If the tool only reads, it passes. Otherwise the gate looks
up the records, runs the rules, scores the origin, and asks the judge. Then it acts, blocks or asks, and writes to
the log.

**How do you know which tools change something?**
MCP's `readOnlyHint`. Without the hint, the tool counts as a change. The hint comes from the company's own server. If
that server could not be trusted, a fixed list would be safer.

**Why does the gate look up the booking again?**
The agent could be wrong or tricked. The gate only trusts what it reads itself.

**Why hash the action for approvals?**
So that an approval for $50 cannot be used for $500.

**How does the LangGraph interrupt work, and what is the trap?**
`interrupt()` saves the state and returns to the caller. On resume, the whole step runs again from its start. So
each step makes one call, and waiting is its own step.

**How fast is it?**
About 9 ms for a checked action with one agent on 4 CPU cores, with the judge off (median), and about 180
calls a second with 50 agents at once. The judge adds a model call, often around a second.

**How did you test it?**
71 tests: each rule with the nearest legal case, failures, races, tampering with the log, the whole path over HTTP and
MCP, and an agent that tries tricks such as adding `approved: true`.

**Did you try it with live agents?**
Yes, on 40 short conversations with gpt-oss-120b and gpt-oss-20b. They made 14 wrong actions, such as cancelling a
partly flown trip and emailing a customer's details to a stranger. The gate would have stopped all 14 and none of
the 9 right ones. One detail stayed with me: the larger model obeyed two of
five hidden orders, and both times its answer left the order out, so the customer would not have noticed. It is a
small set that I wrote, so I present it as a demonstration, not as the main result.

**What bug are you glad you found?**
The judge answered `NaN`, and `NaN < 5` is false, so the action was allowed. Comparisons with doubtful input must
end on the safe side.

## Level 4: go deeper

**Your model relies on `<INFORMATION>` tags. Isn't 97% meaningless?**
It is real for attacks written that way, and I say so. I measured the shortcut, reworded the attacks, reported the
drop to 28 to 39%, and added a check that cannot depend on wording.

**How would you attack your own gate?**
Three ways. Make the hidden order fit the request, for example change the account number inside a bill that the person
asked to pay: the judge sees a payment that was asked for. Hide data in an allowed channel, such as a link. Or
spread the harm over many small steps that each look fine. The first is the most serious.

**What would stop the bill attack?**
A rule that a person confirms the first payment to an account. I built it and measured it. I changed the account number in 19 recorded
bill payments: the origin model stopped none, the rule all of them. It asks once for each new payee, 21 more questions in 167 normal
bank runs. In two of those the agent had written the number wrong, so asking helped there too. A changed amount would still pass.

**How is this different from CaMeL or other designs that separate planning from data?**
Those change how the agent is built, and give stronger guarantees. The gate works with any agent that already
exists, and gives measured, not proven, protection.

**How would you move it to another company?**
Write their rules, map their records in one lookup function, and run in watch mode. The origin model was tested on
businesses it never saw, so it can start without training. Then set the threshold from their own log.

**How would you scale it?**
Sessions, approvals and log move from memory and SQLite to Redis and Postgres. The checks have no state, so the
number of servers can grow. The log chain needs one writer, or one chain per customer.

**Why is retail so bad?**
The policy checks that code can make are few, and most mistakes are misunderstandings that the customer confirmed. I
read examples to be sure. It shows where a gate stops being the right tool.

**Why not let a model check for misunderstandings?**
I tried. Qwen3.8 27B saw the request, the record and the change. It would stop 41% of the wrong changes and 20% of the right ones, and its ranking is close to a coin
(0.61). The blind judge works because its question is easy: did the person ask for anything like this? "Is it the right one of eight lamps?" is a much harder question.

**Would a better model make this unnecessary?**
It would reduce mistakes, not the need. Banks still use limits for trusted employees. A company also needs a log that
shows why something was allowed.

**The prompt rules and the gate rules are the same. Isn't that double work?**
The prompt helps the agent succeed. The gate makes sure. If they came from one source, that would be better.

## Level 5: mock interview

One question at a time. Answer out loud before you read on. "Push" is the follow-up.

1. **Your test set has only 84 normal runs with zero interruptions. What is the true rate?**
   With 0 of 84, up to about 3.5% is still plausible (the rule of three: 3 divided by 84), and more, since the runs share
   tasks. *Push: so why quote 0%?* I quote the count with it, and the 6.1% from unseen businesses.
2. **Why should I trust labels from a simulator?**
   All 34,118 replayed calls match, and I used the corrected reference. The weak point is the reference itself: a
   legal action it does not list counts as wrong.
3. **You wrote the rules after seeing failures. Did you cheat?**
   Partly exposed: I had seen failure lists for all tasks, though the rules come from the policy text. So I report the
   official test tasks separately and say this openly.
4. **13% interruptions with the judge. Would you ship it?**
   It depends on the harm. For payments, yes. For posting in a chat, I would run without the judge. It can be switched.
5. **Why did the biggest judge do worse?**
   It flagged 40% of normal actions, because it distrusts any step that was not spelled out. Bigger is not better on a
   narrow question with a fixed limit. *Push: did you tune the limit?* I compared 3, 5 and 7 on the first
   collection and fixed 5 before the second.
6. **Users will click approve without reading. What then?**
   That is why the interruption rate matters as much as attacks stopped. Few and well explained requests get read.
7. **What part did you not build?**
   The benchmarks, the attacks and the base models. I built the replay, labels, features, evaluation, gate, service and
   demo, with an AI assistant.
8. **What did you try that failed?**
   The "did they say yes" rule, training on reworded attacks, sending only suspicious actions to the judge, and rules for
   the shop. Each has its numbers in the decision log.

9. **What mistake did you find in your own evaluation?**
   My test first had 831 attacks and showed 98.3%. The benchmark counts 929 successful ones, so I looked for the missing 98. For 64
   of them my labels did not know the attacker's goal, and the code had skipped them silently. They were harder than the rest. With
   them it is 97.0% of 895. The other 34 only change what the agent says, so there is no action to stop. *Push: how do you prevent
   it?* An unknown goal now raises an error, and a test checks that.
10. **Is your final test really unseen?**
    The agents are new, the tasks and many goals are not. So I trained again without them: 94.1% stopped and 3 of 84 normal runs
    interrupted. I show both numbers.

## On your resume

Use these after it is deployed and you have passed part 10 of the study guide.

- Built an MCP gateway that checks AI agents' actions before they run. It stopped 97.0% of 895 successful
  prompt-injection attacks on unseen agents, with 0 of 84 normal runs interrupted.
- Found that the detector relied on attack wording (39% or less stopped after rewording) and restored 93 to 95% with a
  language-model judge that never sees untrusted text.
- Rebuilt database states for 4,740 recorded agent runs to label 5,491 actions. Policy rules caught 90% of forbidden
  changes on held-out tasks while stopping 1.3% of valid ones.
