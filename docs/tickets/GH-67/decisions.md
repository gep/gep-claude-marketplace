# Decisions

## 2026-12-22T22:25:05Z (spec)

- Question: Should idle watching (keep waiting when nothing is ready and nothing runs, instead of ending) be opt-in or the default?
- Answer: Opt-in idle: the source check always runs while runs are active or in review; the flow stays open when idle only with --watch or flow.watchNew: true, otherwise it ends as today.

## 2026-12-22T22:25:05Z (spec)

- Question: Jira: should the driver query on a timed wake-up, or should the waiter call Jira REST with credentials?
- Answer: Timed wake-up: the waiter returns idle-check every source interval while a slot is free and the driver runs the query; no credentials in the plugin.

## 2026-12-22T22:25:05Z (spec)

- Question: File flow: how does a ticket that exists only on origin/<base> reach the pick and the launched session?
- Answer: Read from origin: candidates, the launcher and /ticket read the file from origin/<base> when the main checkout lacks it; the developer's checkout is not changed.

## 2026-12-22T22:39:29Z (plan)

- Question: plan approval
- Answer: auto-approved (config)
