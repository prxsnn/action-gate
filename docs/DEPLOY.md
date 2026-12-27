# Put it online for free

The gate, the demo airline and the agent fit Render's free plan: 512 MB of memory, no card. It sleeps after 15 quiet
minutes, and the next visitor waits while it wakes up.

1. Put this folder in a GitHub repository.
2. Sign in to [Render](https://render.com) with GitHub, choose **New**, then **Blueprint**, and pick the repository. Render
   reads `render.yaml` and builds the Dockerfile.
3. It asks for two keys. Both can be the same free [Groq](https://console.groq.com) key. Type them in Render only.
   - `JUDGE_API_KEY` turns on the second check.
   - `AGENT_API_KEY` turns on the live agent.
4. Open `/health`. It should answer `ok` and name the judge.
5. Open `/`, play "A refund the policy does not allow", then "A hidden order that sounds harmless".

If the build fails, copy the last 20 lines of the log.

Good to know before you share the link:

- Groq's free plan allows about 100 requests a day for each model. When the judge is over its limit, the gate asks a
  person instead of guessing, so even honest emails wait. The page keeps working.
- The free disk is wiped at every restart, so the log starts again.
- All customers are invented, and no email is really sent.
