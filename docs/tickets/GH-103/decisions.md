# Decisions

## 2026-12-25T20:06:06Z (spec)

**Question:** How strictly should the local scrub match the project's top-level directory names?

**Answer:** plugin-words-as-path: all names match as whole words, except the plugin's own fixed vocabulary (area and part names), which hits only when written as a path such as docs/

## 2026-12-25T20:06:06Z (spec)

**Question:** gh cannot set the label plugin-feedback without push access; how is an existing feedback issue found?

**Answer:** exact title: match the exact title '[plugin-feedback] <area>: <pattern>' among all issues, labelled or not; a maintainer adds a missing label at triage; no new CI

## 2026-12-25T20:20:38Z (plan)

**Question:** plan approval

**Answer:** auto-approved (config)
